@tool
extends Node
## Lets the user's AI agent put art in the open scene, while the user allows it. The agent's game-assets server writes a question as a small file
## in ~/.game-assets/editors/godot-<number>, and the answer goes back the same way: nothing listens on the network.
## It can look at the scene, add art that is already in the game, and move or take out what this tool put there. It runs no code of the agent.

const BEAT := 1.5  # seconds between signs of life
const MOST := 200  # things in one answer
const PICTURE := Vector2i(1024, 768)
const MODELS := ["glb", "gltf", "fbx", "obj", "dae", "blend"]

var dock: Control
var allow := CheckBox.new()  # off each time Godot starts
var _box := ""
var _beat := 0.0
var _busy := false
var _turn := 0  # goes up when the user switches it off or on, so work from before stops


func _init() -> void:
	allow.text = "Let my AI agent work in this scene"
	allow.tooltip_text = "Your agent can then see what is in the open scene, add art from your game to it, and move or take out that art.\nUndo takes back each step. Off again when Godot starts anew."
	allow.toggled.connect(_allowed)


func _exit_tree() -> void:
	_leave()


func _allowed(yes: bool) -> void:
	if not yes:
		_leave()
		return
	var home := OS.get_environment("GAME_ASSETS_HOME")
	if not home:
		home = OS.get_environment("USERPROFILE" if OS.get_name() == "Windows" else "HOME").path_join(".game-assets")
	_box = home.path_join("editors/godot-%d" % OS.get_process_id())
	if DirAccess.make_dir_recursive_absolute(_box) != OK:
		_box = ""
		allow.set_pressed_no_signal(false)
		dock.says.text = "%s can't be written to." % home
		return
	_beat = 0
	_turn += 1
	_busy = false  # a question that got lost, as when the panel is updated in the middle of one


func _leave() -> void:
	_turn += 1
	if _box:
		for file in DirAccess.get_files_at(_box):
			DirAccess.remove_absolute(_box.path_join(file))
		DirAccess.remove_absolute(_box)
	_box = ""


func _process(delta: float) -> void:
	if not _box:
		return
	_beat -= delta
	if _beat <= 0:
		_beat = BEAT
		_write("open.json", {"project": ProjectSettings.globalize_path("res://"), "editor": "godot"})
	if _busy or dock.search.disabled:  # the user's own search or placing goes first
		return
	for file in DirAccess.get_files_at(_box):  # by name, so the oldest first
		if file.ends_with(".ask"):
			_take(file.get_basename())
			return


func _take(number: String) -> void:
	var taken := _box.path_join(number + ".taken")
	if DirAccess.rename_absolute(_box.path_join(number + ".ask"), taken) != OK:  # the server took it back
		return
	var question: Variant = JSON.parse_string(FileAccess.get_file_as_string(taken))
	DirAccess.remove_absolute(taken)
	_busy = true
	var turn := _turn
	var answer: Dictionary = await _answer(question) if question is Dictionary else {"error": "The panel in Godot can't read this question. Is it up to date?"}
	if turn == _turn:
		_busy = false
		_write(number + ".answer", answer)
		if "says" in answer:
			_tell_user(answer)


## Says what happened in the corner of Godot, whatever the user has open there.
func _tell_user(answer: Dictionary) -> void:
	var said := PackedStringArray([answer.says.trim_suffix(":").replace(", not saved yet", "").get_slice(". ", 0)])
	for row: Dictionary in answer.things.slice(0, 3):
		said.append("%s at %s" % [row.name, _numbers(row.at, ", ")] + (", size %s" % _numbers(row.size, " x ") if "size" in row else ""))
	if answer.things.size() > 3:
		said.append("and %d more" % (answer.things.size() - 3))
	var text := "Your agent: " + "; ".join(said)
	if EditorInterface.has_method("get_editor_toaster"):  # by name: a call Godot doesn't know stops the whole add-on from loading
		EditorInterface.call("get_editor_toaster").push_toast(text)
	else:  # before Godot 4.4
		print(text)
		dock.says.text = text


static func _numbers(all: Array, between: String) -> String:
	return between.join(all.map(func(n: float) -> String: return str(snappedf(n, 0.01)).trim_suffix(".0")))


## In one go, so nobody reads half a file.
func _write(file: String, what: Dictionary) -> void:
	var path := _box.path_join(file)
	var out := FileAccess.open(path + ".new", FileAccess.WRITE)
	if out:
		out.store_string(JSON.stringify(what))
		out.close()
		DirAccess.rename_absolute(path + ".new", path)


func _answer(question: Dictionary) -> Dictionary:
	var root := EditorInterface.get_edited_scene_root()
	if not root:
		return {"error": "No scene is open in Godot. Ask the user to open or make one."}
	match question.get("do", ""):
		"look":
			return await _look(question, root)
		"add":
			return await _add(question, root)
		"change":
			return _change(question, root)
	return {"error": "The panel in Godot doesn't know how to do that. Is it up to date?"}


# Looking

func _look(question: Dictionary, root: Node) -> Dictionary:
	var all := _things(root)
	var wanted: Array = question.find
	var named := all.filter(func(n: Node) -> bool:
		return wanted.is_empty() or wanted.any(func(word: String) -> bool: return word in str(root.get_path_to(n)).to_lower()))
	var deep := _deep(root)
	var slots := _slots()
	var copies := {}  # of each slot, also of what no longer fits in things
	for node: Node in named:
		var slot := _slot(node, slots)
		if slot:
			copies[slot] = copies.get(slot, 0) + 1
	var answer := {"slots": copies, "scene": root.scene_file_path if root.scene_file_path else "not saved yet", "count": named.size(), "things": named.slice(0, MOST).map(_row.bind(root, slots)),
		"space": "3D, in metres, y is up, a model's front is usually +z." if deep else "2D, in pixels, y goes down."}
	if question.picture:
		var around: Node = null
		if question.around:
			around = root.get_node_or_null(NodePath(question.around))
			if not around:
				return {"error": "There is no %s in the scene. scene_look without around lists the names." % question.around}
		var path := _box.path_join("picture-%d.png" % Time.get_ticks_usec())
		if await (_shoot if deep else _shoot_flat).call(all, around, path):
			answer.picture = path
	return answer


## Everything worth naming. A model is one thing, whatever it is made of.
func _things(node: Node, found: Array[Node] = [], top := true) -> Array[Node]:
	if not top and (node is Node3D or node is CanvasItem or node is AudioStreamPlayer or node is WorldEnvironment) or top and _whole(node) != null:
		found.append(node)
	if top or not _is_model(node):
		for child in node.get_children():
			if child.owner:  # not what a tool made while it runs
				_things(child, found, false)
	return found


static func _is_model(node: Node) -> bool:
	return node.scene_file_path.get_extension().to_lower() in MODELS


static func _deep(root: Node) -> bool:
	return root is Node3D or not root is CanvasItem and (not root.find_children("*", "Node3D").is_empty() or root.find_children("*", "CanvasItem").is_empty())


func _row(node: Node, root: Node, slots: Dictionary) -> Dictionary:
	var row := {"name": str(root.get_path_to(node)), "what": "model" if _is_model(node) else node.get_class(), "at": [0, 0, 0]}
	var slot := _slot(node, slots)
	if slot:
		row.slot = slot
	var whole: Variant = _whole(node)
	if node is Node3D:
		var here: Vector3 = node.global_position
		if whole != null:
			here = whole.get_center() if node is Sprite3D else _foot(whole)
			row.size = _list(whole.size)
		row.at = _list(here)
		row.turn = _list(node.rotation_degrees)
		row.scale = node.scale.x
	elif node is CanvasItem:
		row.at = _list(whole.get_center() if whole != null else node.global_position)
		if whole != null:
			row.size = _list(whole.size)
		row.turn = [rad_to_deg(node.rotation)]
		row.scale = node.scale.x
	return row


static func _list(v: Variant) -> Array:
	return [v.x, v.y, v.z] if v is Vector3 else [v.x, v.y]


## The middle of the bottom: the point it stands on.
static func _foot(box: AABB) -> Vector3:
	return box.get_center() - Vector3(0, box.size.y / 2, 0)


## The space a thing takes up in the scene: an AABB, a Rect2 or null.
static func _whole(node: Node) -> Variant:
	if node is Node3D:
		return _around(node, node.global_transform, _is_model(node))
	if node is Control:
		return node.get_global_rect()
	if node is Node2D and node.has_method("get_rect"):  # Sprite2D
		return node.global_transform * node.call("get_rect")
	if node.get_class() in ["TileMapLayer", "TileMap"] and node.tile_set:
		var cells: Rect2i = node.get_used_rect()
		return node.global_transform * Rect2(cells.position * node.tile_set.tile_size, cells.size * node.tile_set.tile_size)
	return null


## at: where the node is or will be. inside: with everything under it.
static func _around(node: Node, at: Transform3D, inside: bool) -> Variant:
	var box: Variant = at * node.get_aabb() if node is GeometryInstance3D else null
	if inside:
		for child in node.get_children():
			var part: Variant = _around(child, at * child.transform if child is Node3D else at, true)
			if part != null:
				box = part if box == null else box.merge(part)
	return box


## Which slot each file of the game's art belongs to.
func _slots() -> Dictionary:
	var slots := {}
	var assets: Dictionary = dock.listed().get("assets", {})
	for slot: String in assets:
		for file: String in assets[slot].files:
			slots["res://" + file] = slot
	return slots


static func _slot(node: Node, slots: Dictionary) -> String:
	if node.scene_file_path in slots:
		return slots[node.scene_file_path]
	for property: String in ["texture", "stream"]:
		if property in node and node.get(property) is Resource and node.get(property).resource_path in slots:
			return slots[node.get(property).resource_path]
	return ""


## A picture from the front, a little above, with a camera of its own: the user's view stays as it is.
func _shoot(all: Array[Node], around: Node, path: String) -> bool:
	var box: Variant = null
	for node: Node in [around] if around else all:
		var part: Variant = _whole(node)
		if part is AABB:
			box = part if box == null else box.merge(part)
	if box == null and around is Node3D:
		box = AABB(around.global_position - Vector3.ONE, Vector3.ONE * 2)
	if box == null:
		return false
	var world: World3D = null
	for node in all:
		if node is Node3D:
			world = node.get_world_3d()
			break
	var far: float = maxf(box.size.length() / 2, 0.1) * (2.5 if around else 1.0)
	var camera := Camera3D.new()
	camera.fov = 45
	camera.cull_mask = (1 << 20) - 1  # not the editor's own lines and handles
	camera.near = far / 100
	camera.far = far * 100
	camera.look_at_from_position(box.get_center() + Vector3(0.5, 0.6, 1).normalized() * far / sin(deg_to_rad(22.5)), box.get_center())
	var view := SubViewport.new()
	view.world_3d = world
	view.add_child(camera)
	return await _save(view, path)


func _shoot_flat(all: Array[Node], around: Node, path: String) -> bool:
	var box: Variant = null
	for node: Node in [around] if around else all:
		var part: Variant = _whole(node)
		if part is Rect2 and part.has_area():
			box = part if box == null else box.merge(part)
	if box == null:
		return false
	box = box.grow(box.size.length() * (0.75 if around else 0.03))
	var view := SubViewport.new()
	for node in all:
		if node is CanvasItem:
			view.world_2d = node.get_world_2d()
			break
	var zoom := minf(PICTURE.x / box.size.x, PICTURE.y / box.size.y)
	return await _save(view, path, Transform2D(0, Vector2.ONE * zoom, 0, Vector2(PICTURE) / 2 - box.get_center() * zoom))


func _save(view: SubViewport, path: String, canvas := Transform2D()) -> bool:
	view.size = PICTURE
	view.canvas_item_default_texture_filter = ProjectSettings.get_setting("rendering/textures/canvas_textures/default_texture_filter", 1)  # pixel art stays sharp where the game keeps it so
	view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	add_child(view)
	view.canvas_transform = canvas  # Godot only takes it from a viewport that is in the tree
	for frame in 3:
		await get_tree().process_frame
	RenderingServer.force_draw(false)  # Godot does not draw by itself while its window is minimized
	var image := view.get_texture().get_image()
	view.queue_free()
	return image != null and image.save_png(path) == OK


# Changing

func _add(question: Dictionary, root: Node) -> Dictionary:
	var a: Dictionary = question.art
	var spots: Array = question.spots
	var main: String = dock.main_file(a.kind, a.files.map(func(f: String) -> String: return "res://" + f))
	if not main:
		return {"error": "Art of the kind %s doesn't go in a scene by itself. Use it from the game's code." % a.kind}
	var turn := _turn
	var done: bool = await dock.imported(main)
	if turn != _turn:
		return {"error": "The user switched this off. Nothing was added."}
	if not done or not ResourceLoader.exists(main):
		return {"error": "Godot is still importing %s, or can't read it. Try again in a moment; its Output panel says more." % main}
	if not is_instance_valid(root) or root != EditorInterface.get_edited_scene_root():
		return {"error": "The user went to another scene in the meantime. Nothing was added."}
	var art := load(main)
	if a.kind == "texture":
		var meshes: Array[Node] = []
		for name: String in question.on:
			var mesh := root.get_node_or_null(NodePath(name))
			if not mesh is GeometryInstance3D:
				return {"error": "%s is not a mesh in this scene, so it can't get a surface. Nothing was changed." % name}
			meshes.append(mesh)
		if meshes.is_empty():
			return {"error": "Say in on which things get this surface."}
		if not dock.surface(a.slot, art, meshes, root):
			return {"error": "Godot can't read %s as a surface." % main}
		_show_user(meshes)
		return _said("The surface %s is on:" % a.slot, meshes, root)
	var deep := _deep(root)
	if a.kind == "hdri" and art is Texture2D:
		if not deep:
			return {"error": "A sky doesn't show in a 2D scene. Nothing was added."}
		dock.sky(a, a.slot, art, root)
		return {"says": "%s is the sky of the scene." % a.slot, "things": []}
	if spots.is_empty() and not art is AudioStream:
		return {"error": "Say in spots where it goes."}
	var nodes: Array[Node] = []
	for spot: Dictionary in spots if spots else [{}]:
		var node: Node = dock.node_for(a.kind, art, deep, not spots.is_empty())
		if not node:
			return {"error": "Art of the kind %s doesn't go in a scene by itself. Use it from the game's code." % a.kind}
		nodes.append(node)
		if spot and node is Node3D != deep:
			for made in nodes:
				made.free()
			return {"error": "A 3D model doesn't show in a 2D scene. Nothing was added."}
		if spot:
			var wrong := _wrong(spot, deep)
			if wrong:
				for made in nodes:
					made.free()
				return {"error": wrong}
			var there := _placed(node, spot, root)
			for property: String in there:
				node.set(property, there[property])
	dock.add(nodes, a, a.slot, root)
	_show_user(nodes)
	return _said("Added to the scene, not saved yet:", nodes, root)


static func _wrong(spot: Dictionary, deep: bool) -> String:
	if spot.at and spot.at.size() != (3 if deep else 2):
		return "This scene is %s. Nothing was changed." % ("3D: give at as [x, y, z]" if deep else "2D: give at as [x, y]")
	if spot.turn and spot.turn.size() != (3 if deep else 1):
		return "This scene is %s. Nothing was changed." % ("3D: give turn as [x, y, z] degrees" if deep else "2D: give turn as one number, like [90]")
	return ""


## What to set on a node so that it stands at the spot. What the spot leaves out stays as it is.
static func _placed(node: Node, spot: Dictionary, root: Node) -> Dictionary:
	var parent: Node = node.get_parent() if node.get_parent() else root
	if node is Node2D:
		var above2: Transform2D = parent.global_transform if parent is Node2D else Transform2D()
		var to := {"rotation": deg_to_rad(spot.turn[0]) if spot.turn else node.rotation, "scale": Vector2.ONE * spot.scale if spot.scale else node.scale}
		if spot.at:
			var turned := Transform2D(to.rotation, to.scale, 0, Vector2.ZERO)
			var middle: Vector2 = above2.basis_xform(turned * node.get_rect().get_center()) if node.has_method("get_rect") else Vector2.ZERO
			to.position = above2.affine_inverse() * (Vector2(spot.at[0], spot.at[1]) - middle)
		return to
	var above: Transform3D = parent.global_transform if parent is Node3D else Transform3D()
	var turn: Vector3 = Vector3(spot.turn[0], spot.turn[1], spot.turn[2]) if spot.turn else node.rotation_degrees
	var size: Vector3 = Vector3.ONE * spot.scale if spot.scale else node.scale
	var to := {"rotation_degrees": turn, "scale": size}
	var basis := Basis.from_euler(turn * PI / 180) * Basis.from_scale(size)
	var before := Transform3D(node.basis, node.position)
	var there := Vector3.ZERO
	if spot.at:
		there = Vector3(spot.at[0], spot.at[1], spot.at[2])
	else:  # turned or scaled where it stands
		there = _stands(node, above * before)
	to.position = above.affine_inverse() * (there - _stands(node, Transform3D(above.basis * basis, Vector3.ZERO)))
	return to


static func _stands(node: Node, at: Transform3D) -> Vector3:
	var box: Variant = _around(node, at, _is_model(node))
	return at.origin if box == null else box.get_center() if node is Sprite3D else _foot(box)


## Turns the user's view to these things, unless they are well in it already. Godot has no call for it, so this picks the command in its View menu.
func _show_user(nodes: Array[Node]) -> void:
	var deep := nodes[0] is Node3D
	if not (deep or nodes[0] is CanvasItem):
		return  # a sound or a sky
	var seen := true
	var fits := true  # a coin is not blown up until it fills the 2D view
	for node in nodes:
		var whole: Variant = _whole(node)
		if deep:
			var eye := EditorInterface.get_editor_viewport_3d(0).get_camera_3d()
			var box: AABB = whole if whole is AABB else AABB(node.global_position, Vector3.ZERO)
			var size := maxf(box.size.length(), 0.1)
			var away := eye.global_position.distance_to(box.get_center())
			var spot := eye.unproject_position(box.get_center()) / Vector2(EditorInterface.get_editor_viewport_3d(0).size)
			seen = seen and away < size * 40 and Rect2(0.2, 0.2, 0.6, 0.6).has_point(spot) and range(8).all(func(n: int) -> bool: return eye.is_position_in_frustum(box.get_endpoint(n)))
		else:
			var view := EditorInterface.get_editor_viewport_2d()
			var box: Rect2 = view.global_canvas_transform * (whole if whole is Rect2 else Rect2(node.global_position, Vector2.ZERO))
			seen = seen and Rect2(Vector2.ZERO, view.size).encloses(box) and Rect2(0.2, 0.2, 0.6, 0.6).has_point(box.get_center() / Vector2(view.size))
			fits = fits and box.size.x < view.size.x and box.size.y < view.size.y
	if seen:
		return
	var picked := EditorInterface.get_selection()
	picked.clear()
	for node in nodes:
		picked.add_node(node)
	await get_tree().process_frame  # the view hears of the selection a frame later
	var center := fits and nodes.size() == 1
	var settings: Object = EditorInterface.get_editor_settings()
	var wanted: Variant = ["Focus Selection" if deep else "Center Selection" if center else "Frame Selection", "F" if deep or center else "Shift+F"]  # its name, or its keys where the editor speaks another language
	if settings.has_method("get_shortcut"):  # from Godot 4.6
		wanted = settings.call("get_shortcut", "spatial_editor/focus_aabb" if deep else "canvas_item_editor/center_selection" if center else "canvas_item_editor/frame_selection")
	var place: Node = EditorInterface.get_editor_viewport_3d(0).get_parent().get_parent()
	if not deep:
		place = EditorInterface.get_editor_viewport_2d()
		while place and not place.is_class("CanvasItemEditor"):
			place = place.get_parent()
	if place and wanted:
		_pick(place, wanted)


## Picks the command with this shortcut, or with a name or keys from this list, in a menu somewhere under the node.
static func _pick(node: Node, wanted: Variant) -> bool:
	if node is PopupMenu:
		for item: int in node.item_count:
			var shortcut: Shortcut = node.get_item_shortcut(item)
			if shortcut and (shortcut.resource_name in wanted or shortcut.get_as_text() in wanted if wanted is Array else shortcut == wanted):
				node.id_pressed.emit(node.get_item_id(item))
				return true
	return node.get_children(true).any(func(child: Node) -> bool: return _pick(child, wanted))


func _change(question: Dictionary, root: Node) -> Dictionary:
	var node := root.get_node_or_null(NodePath(question.thing))
	if not node:
		return {"error": "There is no %s in the scene. scene_look lists the names." % question.thing}
	if node == root or node.owner != root or not node.get_meta("game_assets", {}).get("added", false):
		return {"error": "%s wasn't added with this tool, so it is the user's to change." % question.thing}
	if question.remove:
		if not node.find_children("*").filter(func(n: Node) -> bool: return n.owner == root).is_empty():
			return {"error": "%s holds other things of the user, so it stays." % question.thing}
		var undo: EditorUndoRedoManager = dock.undo
		var parent := node.get_parent()
		undo.create_action("Game Assets: take out %s" % node.name, UndoRedo.MERGE_DISABLE, root)
		undo.add_do_method(parent, "remove_child", node)
		undo.add_undo_method(parent, "add_child", node, true)
		undo.add_undo_method(parent, "move_child", node, node.get_index())
		undo.add_undo_property(node, "owner", root)
		undo.add_undo_reference(node)
		undo.commit_action()
		return {"says": "%s is out of the scene. Its files are still in the game." % question.thing, "things": []}
	if not (node is Node3D or node is Node2D):
		return {"error": "%s has no place in the scene, so it can only be taken out." % question.thing}
	var wrong := _wrong(question, node is Node3D)
	if wrong:
		return {"error": wrong}
	var there := _placed(node, question, root)
	dock.undo.create_action("Game Assets: move %s" % node.name, UndoRedo.MERGE_DISABLE, root)
	for property: String in there:
		dock.undo.add_do_property(node, property, there[property])
		dock.undo.add_undo_property(node, property, node.get(property))
	dock.undo.commit_action()
	_show_user([node])
	return _said("Changed, not saved yet:", [node], root)


func _said(says: String, nodes: Array, root: Node) -> Dictionary:
	return {"says": says, "things": nodes.map(_row.bind(root, _slots()))}
