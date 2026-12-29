@tool
extends VBoxContainer
## Searches free art and puts it in the game. It runs the game-assets command line (uvx game-assets) beside the editor,
## so licenses are checked and credits are written the same way everywhere.

const NEEDS := "0.48.0"  # the first version that searches by color
const COMMAND := "game_assets/command"  # an editor setting: the path of the game-assets program. Not there: uvx game-assets
const KINDS := {"Models": "model", "Surfaces": "texture", "Skies": "hdri", "Sprites": "sprite", "Tilesets": "tileset", "Backgrounds": "background", "UI": "ui",
	"Effects": "effect", "Sounds": "audio", "Voices": "voice", "Fonts": "font", "Animations": "animation", "Everything": ""}
const COLORS := ["Any color", "Red", "Orange", "Yellow", "Green", "Turquoise", "Blue", "Purple", "Pink", "Brown", "Beige", "Gold", "White", "Gray", "Black"]
const PAGE := 12
const LOD := preload("lod.gd")

var undo: EditorUndoRedoManager
var kind := OptionButton.new()
var words := LineEdit.new()
var color := OptionButton.new()
var credit := CheckBox.new()
var search := Button.new()
var says := Label.new()
var found := ItemList.new()
var more := Button.new()
var like := HBoxContainer.new()  # says what others should go with, while one is picked for that
var like_says := Label.new()
var goes := Button.new()
var about := Label.new()
var slot := LineEdit.new()
var in_scene := CheckBox.new()
var place := Button.new()
var ask := ConfirmationDialog.new()
var agent: Node = preload("agent.gd").new()
var page := 1
var liked := {}  # the piece that others should go with
var asked: Array = []  # what the shown results were searched with
var _thread: Thread
var _program := 0  # the running game-assets, so that closing Godot can stop it. Not while it places: that has to finish its files
var _closing := false
var _bringing := false  # Godot still imports what was placed last
var _reimporting := false


func _ready() -> void:
	for label in KINDS:
		kind.add_item(label)
	kind.tooltip_text = "What to look for"
	words.placeholder_text = "Like barrel or a stone bridge over a river"
	words.text_submitted.connect(func(_text: String) -> void: look(1))
	for name: String in COLORS:
		color.add_item(name)
	color.tooltip_text = "Sorts the best matches by how much of this color they show"
	credit.text = "Also art that asks for credit"
	credit.tooltip_text = "CC-BY and OGA-BY: free, but your game has to name the maker"
	search.text = "Search"
	search.pressed.connect(look.bind(1))
	says.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	about.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	found.size_flags_vertical = SIZE_EXPAND_FILL
	found.icon_mode = ItemList.ICON_MODE_TOP
	found.max_columns = 0
	found.same_column_width = true
	found.fixed_column_width = int(110 * EditorInterface.get_editor_scale())
	found.fixed_icon_size = Vector2i.ONE * int(96 * EditorInterface.get_editor_scale())
	found.max_text_lines = 2
	found.item_selected.connect(choose)
	found.item_activated.connect(func(_n: int) -> void: put())
	more.text = "More"
	more.pressed.connect(func() -> void: look(page + 1))
	slot.placeholder_text = "Its name in your game, like tree-oak"
	slot.text_changed.connect(func(_text: String) -> void: refresh())
	like_says.size_flags_horizontal = SIZE_EXPAND_FILL
	like_says.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	like_says.mouse_filter = Control.MOUSE_FILTER_STOP  # for the tooltip: a long title is cut off
	like.add_child(like_says)
	var unlike := Button.new()
	unlike.text = "X"
	unlike.tooltip_text = "Search all art again"
	unlike.pressed.connect(func() -> void:
		if not search.disabled:  # it still searches or places
			goes_with({})
			look(1))
	like.add_child(unlike)
	goes.text = "Goes with it"
	goes.tooltip_text = "Show what goes with this one: its pack first, then the same maker and look"
	goes.pressed.connect(more_like_it)
	in_scene.text = "Also put it in the open scene"
	in_scene.button_pressed = true
	place.text = "Put in game"
	place.pressed.connect(put)
	ask.dialog_autowrap = true
	ask.min_size = Vector2i(420, 0) * int(ceil(EditorInterface.get_editor_scale()))
	var lod := Button.new()
	lod.text = "Set up LODs for selection"
	lod.pressed.connect(set_up_lods)
	agent.dock = self
	for control: Node in [kind, words, color, credit, like, search, says, found, more, about, goes, slot, in_scene, place, lod, agent.allow, ask, agent]:
		add_child(control)
	var system := EditorInterface.get_resource_filesystem()
	if system.has_signal("resources_reimporting"):  # Godot 4.3
		system.connect("resources_reimporting", func(_files: PackedStringArray) -> void: _reimporting = true)
	system.resources_reimported.connect(func(_files: PackedStringArray) -> void: _reimporting = false)
	custom_minimum_size.x = 230 * EditorInterface.get_editor_scale()
	refresh()


func _exit_tree() -> void:
	if _thread:  # Godot must not lose a running thread
		_closing = true
		while _thread.is_alive():
			if _program:
				_stop(_program)
			OS.delay_msec(50)
		_thread.wait_to_finish()
		_thread = null


## uvx starts the tool as a program of its own, and that one has to end too.
static func _stop(program: int) -> void:
	if OS.get_name() == "Windows":
		OS.execute("taskkill", ["/pid", str(program), "/t", "/f"])
	else:
		OS.execute("kill", [str(program)])  # uvx passes this on


func refresh() -> void:
	var busy := _thread != null or _bringing
	search.disabled = busy
	more.disabled = busy
	place.disabled = busy or found.get_selected_items().is_empty() or slot.text.strip_edges().is_empty()
	more.visible = found.item_count == PAGE
	like.visible = not liked.is_empty()
	for control: Control in [about, slot, in_scene, place]:
		control.visible = found.item_count > 0
	var chosen := found.get_selected_items()
	goes.disabled = busy or chosen.is_empty()
	goes.visible = found.item_count > 0 and not (chosen and found.get_item_metadata(chosen[0]).is_pack)
	place.text = "Open the pack" if chosen and found.get_item_metadata(chosen[0]).is_pack else "Put in game"


## The command that starts game-assets, or nothing when uv is not installed.
func tool_command() -> PackedStringArray:
	var settings := EditorInterface.get_editor_settings()
	if settings.has_setting(COMMAND) and str(settings.get_setting(COMMAND)).strip_edges():
		return [str(settings.get_setting(COMMAND)).strip_edges()]
	var windows := OS.get_name() == "Windows"
	var home := OS.get_environment("USERPROFILE" if windows else "HOME")
	var folders := OS.get_environment("PATH").split(";" if windows else ":", false)
	folders.append_array([home.path_join(".local/bin"), home.path_join(".cargo/bin"), "/opt/homebrew/bin", "/usr/local/bin"])  # an editor started from a menu often has a short PATH
	for folder in folders:
		var uvx := folder.path_join("uvx.exe" if windows else "uvx")
		if FileAccess.file_exists(uvx):
			return [uvx, "--from", "game-assets>=" + NEEDS, "game-assets"]
	return []


## Runs the tool. -> {"text": what it printed} or {"error": why it stopped}. Called beside the editor, so it touches no nodes.
func run(command: PackedStringArray, args: PackedStringArray) -> Dictionary:
	if _closing:
		return {"error": ""}
	var rest := command.slice(1)
	rest.append_array(args)
	var text := ""
	var wrong := ""
	var code := 0
	if OS.has_method("execute_with_pipe"):  # Godot 4.3
		var pipes: Dictionary = OS.call("execute_with_pipe", command[0], rest)
		if pipes.is_empty():
			return {"error": "game-assets could not be started."}
		_program = 0 if args[0] == "place" else pipes.pid
		var errors := Thread.new()  # read side by side: a program stops when nobody empties one of them
		errors.start(_all_of.bind(pipes.stderr))
		text = _all_of(pipes.stdio)
		wrong = errors.wait_to_finish()
		while OS.is_process_running(pipes.pid):
			OS.delay_msec(10)
		code = OS.call("get_process_exit_code", pipes.pid)
		_program = 0
	else:
		var output := []
		code = OS.execute(command[0], rest, output, true)
		text = str(output[0]).strip_edges() if output else ""
	if code == 0:
		return {"text": text}
	wrong = wrong if wrong else text
	return {"error": wrong.get_slice("\n", wrong.get_slice_count("\n") - 1).left(300) if wrong else "game-assets could not be started."}


static func _all_of(pipe: FileAccess) -> String:
	var bytes := PackedByteArray()
	while true:
		var part := pipe.get_buffer(4096)
		if part.is_empty():
			return bytes.get_string_from_utf8().strip_edges()
		bytes.append_array(part)
	return ""


## The one line of JSON in an answer; uvx may have printed that it installed something.
static func parsed(answer: Dictionary) -> Dictionary:
	if answer.has("error"):
		return answer
	for line: String in answer.text.split("\n"):
		if line.begins_with("{"):
			var data: Variant = JSON.parse_string(line)
			if data is Dictionary:
				return data
	return {"error": "game-assets gave an answer this plugin can't read. Is it up to date?"}


## work.call() runs beside the editor and gives a Dictionary; finish.call(result) runs in the editor.
func start(work: Callable, finish: Callable, say: String) -> void:
	if _thread or _bringing:
		return
	says.text = say
	_thread = Thread.new()
	refresh_after(_thread.start(func() -> Dictionary:
		var result: Dictionary = work.call()
		_done.call_deferred(finish)
		return result))


func refresh_after(error: Error) -> void:
	if error != OK:
		_thread = null
		says.text = "Godot could not start a thread."
	refresh()


func _done(finish: Callable) -> void:
	if not _thread:
		return
	var result: Dictionary = _thread.wait_to_finish()
	_thread = null
	says.text = result.get("error", "")
	if not result.has("error"):
		finish.call(result)
	refresh()


## Others should go with this one from now on. {}: with nothing.
func goes_with(a: Dictionary) -> void:
	liked = a
	like_says.text = "Goes with %s" % a.title if a else ""
	like_says.tooltip_text = like_says.text
	refresh()


func more_like_it() -> void:
	var chosen := found.get_selected_items()
	if goes.disabled or chosen.is_empty():
		return
	var a: Dictionary = found.get_item_metadata(chosen[0])
	goes_with(a)
	words.text = ""  # no words: more of the same. The user can then type what else should go with it
	color.select(0)
	kind.select(maxi(KINDS.values().find(a.kind), 0))
	look(1)


## pack: the id of a pack to open, instead of the words.
func look(wanted: int, pack := "") -> void:
	var command := tool_command()
	if command.is_empty():
		says.text = "Install uv first: docs.astral.sh/uv. Then start Godot again."
		return
	if pack or wanted == 1:
		var only: String = KINDS.values()[kind.selected]
		asked = ["--pack", pack] if pack else ["--kind", only] if only else []
		asked += ["--like", liked.id] if liked and not pack else []
		asked += ["--color", COLORS[color.selected]] if color.selected > 0 and not pack else []
		asked += ["--limit", str(PAGE), "--json", "--project", ProjectSettings.globalize_path("res://")] + (["--credit"] if credit.button_pressed else [])
		asked += ["--", words.text if words.text.strip_edges() and not pack else " "]  # Windows drops an argument that is empty
	var args := PackedStringArray(["search", "--page", str(wanted)] + asked)
	start(func() -> Dictionary:
		var answer := parsed(run(command, args))
		if answer.has("error"):
			return answer
		if answer.assets.is_empty():
			return {"rows": [], "shown": {}, "note": "" if answer.problems.is_empty() else "\n" + str(answer.problems[0]).left(200)}
		var ids := PackedStringArray(answer.assets.map(func(a: Dictionary) -> String: return a.id))
		var shown := parsed(run(command, PackedStringArray(["preview", "--each", OS.get_cache_dir().path_join("game-assets-godot"), "--"]) + ids))
		return {"rows": answer.assets, "shown": {} if shown.has("error") else shown},
		func(result: Dictionary) -> void:
			page = wanted
			show_found(result.rows, result.shown)
			if result.rows.is_empty():
				says.text = ("Nothing found. Try one plain word." if page == 1 else "That was all.") + result.note, "Searching...")


func show_found(rows: Array, shown: Dictionary) -> void:
	found.clear()
	for a: Dictionary in rows:
		var picture: Texture2D = null
		var path: String = shown.get(a.id, {}).get("picture", "")
		if path:
			var image := Image.load_from_file(path)
			if image:
				picture = ImageTexture.create_from_image(image)
		var n := found.add_item(a.title, picture)
		found.set_item_metadata(n, a)
		found.set_item_tooltip(n, "%s by %s, %s\n%s" % [a.title, maker(a), a.license, a.detail])
	about.text = ""
	slot.text = ""


## Who made it and the site it comes from. Poly Haven's rules, for one, ask to show that.
func maker(a: Dictionary) -> String:
	return "%s on %s" % [a.author, a.site] if a.get("site") else str(a.author)


func choose(n: int) -> void:
	var a: Dictionary = found.get_item_metadata(n)
	about.text = "%s by %s, %s%s" % [a.title, maker(a), a.license, ", made with AI" if a.ai_made else ""]
	if a.is_pack:
		about.text += "\nA whole pack: open it to pick from it."
	slot.text = slot_of(a.title)
	refresh()


## A name the tool accepts.
static func slot_of(title: String) -> String:
	var other := RegEx.create_from_string("[^a-z0-9]+")
	var name := title.to_lower()
	if name.get_extension().length() in [3, 4] and not " " in name.get_extension():
		name = name.get_basename()
	return other.sub(name, "-", true).left(40).trim_prefix("-").trim_suffix("-")


## What the game's list says now.
static func listed() -> Dictionary:
	var text := FileAccess.get_file_as_string("res://game-assets.json")
	var data: Variant = JSON.parse_string(text) if text else null
	return data if data is Dictionary else {}


func put(agreed: Array = []) -> void:
	if place.disabled and agreed.is_empty():
		return
	var a: Dictionary = found.get_item_metadata(found.get_selected_items()[0])
	var name := slot.text.strip_edges()
	var game := listed()
	var used: Dictionary = game.get("assets", {}).get(name, {})
	if a.is_pack:
		look(1, a.id)
	elif used and not "swap" in agreed:
		question("%s is already %s by %s. If you swap it, it is kept on this computer, and asset_restore can put it back." % [name, used.title, used.author], "Swap it", agreed + ["swap"])
	elif a.asks_credit and not game.get("style", {}).get("credit", false) and not "credit" in agreed:
		question("%s asks for credit (%s). Your game then has to show the line in ASSET_CREDITS.md. This allows such art in this game from now on." % [a.author, a.license], "I will credit them", agreed + ["credit"])
	else:
		_put(a, name, game, agreed)


func question(text: String, yes: String, agreed: Array) -> void:
	ask.dialog_text = text
	ask.ok_button_text = yes
	for old: Dictionary in ask.confirmed.get_connections():
		if old.callable.get_object() == self:
			ask.confirmed.disconnect(old.callable)
	ask.confirmed.connect(put.bind(agreed), CONNECT_ONE_SHOT)
	ask.popup_centered()


func _put(a: Dictionary, name: String, game: Dictionary, agreed: Array) -> void:
	var command := tool_command()
	var args := PackedStringArray(["place", "--project", ProjectSettings.globalize_path("res://")])
	if not game.get("style", {}).get("engine", ""):
		args.append_array(["--engine", "godot"])
	if "swap" in agreed:
		args.append("--replace")
	if "credit" in agreed:
		args.append("--credit")
	if "glb" in a.formats:
		args.append_array(["--format", "glb"])
	args.append_array(["--", a.id, name])
	var root := EditorInterface.get_edited_scene_root() if in_scene.button_pressed else null
	var meshes := EditorInterface.get_selection().get_selected_nodes().filter(func(n: Node) -> bool: return n is GeometryInstance3D)
	start(run.bind(command, args), func(_result: Dictionary) -> void:
		_bringing = true
		await _bring_in(a, name, root, meshes, "swap" in agreed)
		_bringing = false
		refresh(), "Getting %s..." % a.title)


func _bring_in(a: Dictionary, name: String, root: Variant, meshes: Array, swapped: bool) -> void:
	var files: Array = listed().assets[name].files.keys().map(func(f: String) -> String: return "res://" + f)
	says.text = "Godot is importing it..."
	var main := main_file(a.kind, files)
	if not await imported(main):
		says.text = "%s is in your game. Godot is still importing it." % name
		return
	var where := "%s is in your game: %s" % [name, (main if main else files[0]).trim_prefix("res://")]
	if not main or not ResourceLoader.exists(main):
		says.text = where
		return
	EditorInterface.get_file_system_dock().navigate_to_path(main)
	if not is_instance_valid(root) or root != EditorInterface.get_edited_scene_root():  # none was open, or the user went to another one
		says.text = where
		return
	if swapped and _swap(a, name, main, root):
		says.text = where + "\nThe one in your scene is the new one now."
		return
	says.text = where + "\n" + into_scene(a, name, main, root, meshes.filter(func(m: Variant) -> bool: return is_instance_valid(m)))


## Waits until Godot has read new files. main: the one that is needed. -> is it done?
func imported(main: String) -> bool:
	var system := EditorInterface.get_resource_filesystem()
	var end := Time.get_ticks_msec() + 120_000
	while Time.get_ticks_msec() < end and _importing(system):  # a scan that started before the files were there
		await get_tree().create_timer(0.1).timeout
	system.scan_sources()  # after scan() Godot 4.8 imports a model's own textures twice at once
	await get_tree().create_timer(0.1).timeout
	while Time.get_ticks_msec() < end and (_importing(system) or main and not ResourceLoader.exists(main)):
		await get_tree().create_timer(0.1).timeout
	return not _importing(system)


## Gives every node that shows this slot the new art. -> was there one?
func _swap(a: Dictionary, name: String, main: String, root: Node) -> bool:
	var there := false
	var changes: Array[Array] = []  # node, its property, the new art
	for node: Node in [root] + root.find_children("*", "", true, false):
		if node.scene_file_path == main:  # Godot has changed it already
			there = true
		for property: String in ["texture", "stream"]:
			if not property in node or not node.get(property) is Resource:
				continue
			if node.get(property).resource_path != main and node.get_meta("game_assets", {}).get("slot", "") != name:
				continue
			var art := load(main)
			if art is Texture2D if property == "texture" else art is AudioStream:
				changes.append([node, property, art])
	if changes.is_empty():
		return there
	undo.create_action("Game Assets: swap %s" % name, UndoRedo.MERGE_DISABLE, root)  # one step, however many nodes show it
	for change in changes:
		var node: Node = change[0]
		undo.add_do_property(node, change[1], change[2])
		undo.add_undo_property(node, change[1], node.get(change[1]))
		undo.add_do_method(node, "set_meta", "game_assets", _about(a, name, node.get_meta("game_assets", {}).get("added", false)))
		undo.add_undo_method(node, "set_meta", "game_assets", node.get_meta("game_assets", {}))
	undo.commit_action()
	return true


static func _about(a: Dictionary, name: String, added: bool) -> Dictionary:
	var about := {"slot": name, "id": a.id, "author": a.author, "license": a.license, "page": a.page}
	if added:
		about["added"] = true
	return about


## Godot goes on drawing while it imports, so this dock runs in the middle of it. Loading something then can crash the editor.
func _importing(system: EditorFileSystem) -> bool:
	return system.is_scanning() or _reimporting or (system.has_method("is_importing") and system.call("is_importing"))


## The file the game loads: a model's scene, a surface's material, a picture or a sound.
static func main_file(kind_: String, files: Array) -> String:
	var wanted := {"model": ["glb", "gltf", "fbx", "obj"], "animation": ["glb", "gltf", "fbx"], "texture": ["tres", "png", "jpg", "webp"], "hdri": ["hdr", "exr"],
		"audio": ["ogg", "wav", "mp3"], "voice": ["ogg", "wav", "mp3"], "font": ["ttf", "otf", "woff2"]}
	for ending: String in wanted.get(kind_, ["png", "webp", "jpg", "svg"]):
		for file: String in files:
			if file.get_extension().to_lower() == ending:
				return file
	return ""


## Puts it in the scene, as one step the user can undo. -> what happened
func into_scene(a: Dictionary, name: String, main: String, root: Node, meshes: Array) -> String:
	var art := load(main)
	if a.kind == "texture":
		if meshes.is_empty():
			return "Select a mesh first to get a surface on it."
		if not surface(name, art, meshes, root):
			return ""
		return "It is on the selected mesh." if meshes.size() == 1 else "It is on the %d selected meshes." % meshes.size()
	if a.kind == "hdri" and art is Texture2D:
		return sky(a, name, art, root)
	var node := node_for(a.kind, art, root is Node3D)
	if not node:
		return ""
	add([node], a, name, root)
	return "It is in the scene as %s." % node.name + _odd_size(node)


## What shows this art in a scene, or null when it does not go in one. heard: a sound comes from one place.
static func node_for(kind_: String, art: Resource, deep: bool, heard := false) -> Node:
	var node: Node = null
	if art is PackedScene:
		return art.instantiate(PackedScene.GEN_EDIT_STATE_INSTANCE)
	if art is AudioStream:
		node = AudioStreamPlayer.new() if not heard else AudioStreamPlayer3D.new() if deep else AudioStreamPlayer2D.new()
		node.stream = art
	elif kind_ in ["sprite", "background"] and art is Texture2D:
		node = Sprite3D.new() if deep else Sprite2D.new()
		node.texture = art
	return node


## Puts a surface on meshes. -> could it be done?
func surface(name: String, art: Resource, meshes: Array, root: Node) -> bool:
	if art is Texture2D:
		var plain := StandardMaterial3D.new()
		plain.albedo_texture = art
		art = plain
	if not art is Material:
		return false
	undo.create_action("Game Assets: %s" % name, UndoRedo.MERGE_DISABLE, root)
	for mesh: GeometryInstance3D in meshes:
		undo.add_do_property(mesh, "material_override", art)
		undo.add_undo_property(mesh, "material_override", mesh.material_override)
	undo.commit_action()
	return true


## Makers work in all kinds of units. A model far too big or small to see is worth a word.
static func _odd_size(node: Node) -> String:
	var box := AABB()
	for part: VisualInstance3D in ([node] + node.find_children("*", "VisualInstance3D", true, false)).filter(func(n: Node) -> bool: return n is VisualInstance3D):
		var here: AABB = part.global_transform * part.get_aabb()
		box = box.merge(here) if box.size else here
	var longest := box.get_longest_axis_size()
	return "" if longest == 0 or longest > 0.05 and longest < 50 else " It is %s m across there, so you may want to scale it." % String.num(longest, 0 if longest > 1 else 3)


func add(nodes: Array[Node], a: Dictionary, name: String, root: Node) -> void:
	undo.create_action("Game Assets: add %s" % name, UndoRedo.MERGE_DISABLE, root)
	for node in nodes:
		node.name = name.get_file().to_pascal_case()
		node.set_meta("game_assets", _about(a, name, true))  # so the agent knows it from what the user made
		undo.add_do_method(root, "add_child", node, true)
		undo.add_do_property(node, "owner", root)
		undo.add_do_reference(node)
		undo.add_undo_method(root, "remove_child", node)
	undo.commit_action()
	EditorInterface.get_selection().clear()
	for node in nodes:
		EditorInterface.get_selection().add_node(node)


func sky(a: Dictionary, name: String, picture: Texture2D, root: Node) -> String:
	var world: WorldEnvironment = null
	for n in [root] + root.find_children("*", "WorldEnvironment", true, true):
		if n is WorldEnvironment:
			world = n
			break
	var environment: Environment = world.environment.duplicate() if world and world.environment else Environment.new()  # its fog and the rest stay
	environment.background_mode = Environment.BG_SKY
	environment.sky = Sky.new()
	environment.sky.sky_material = PanoramaSkyMaterial.new()
	environment.sky.sky_material.panorama = picture
	if not world:
		world = WorldEnvironment.new()
		world.environment = environment
		add([world], a, name, root)
		return "It is the sky of your scene."
	undo.create_action("Game Assets: %s" % name, UndoRedo.MERGE_DISABLE, root)
	undo.add_do_property(world, "environment", environment)
	undo.add_undo_property(world, "environment", world.environment)
	undo.commit_action()
	return "It is the sky of your scene."


## Only the configuration is saved. Deleting it leaves the GLB instance as it was.
func set_up_lods() -> void:
	if _importing(EditorInterface.get_resource_filesystem()):
		says.text = "Wait for Godot to finish importing the models, then try again."
		return
	var root := EditorInterface.get_edited_scene_root()
	var selected := EditorInterface.get_selection().get_selected_nodes()
	if selected.size() != 1 or not selected[0] is Node3D or selected[0].owner != root:
		says.text = "Select one GLB instance in the open scene."
		return
	var model: Node3D = selected[0]
	var files := LOD.paths(model.scene_file_path, listed().get("assets", {}))
	var plan := LOD.prepare(model, files)
	if "error" in plan:
		says.text = plan.error
		return
	var config: Node
	for child in model.get_children():
		if child.get_script() == LOD:
			config = child
			break
	undo.create_action("Game Assets: configure LODs", UndoRedo.MERGE_DISABLE, root)
	if config:
		undo.add_do_property(config, "levels", files)
		undo.add_undo_property(config, "levels", config.levels)
	else:
		config = LOD.new()
		config.name = "GameAssetsLOD"
		config.levels = files
		undo.add_do_method(model, "add_child", config, true)
		undo.add_do_property(config, "owner", root)
		undo.add_do_reference(config)
		undo.add_undo_method(model, "remove_child", config)
	undo.commit_action()
	EditorInterface.get_selection().clear()
	EditorInterface.get_selection().add_node(config)
	var cuts: PackedFloat32Array = config.thresholds(plan.size)
	if cuts.is_empty():
		says.text = "Adjust Distances to match the levels, or clear the array for automatic switching."
	else:
		says.text = "Switch at %s metres. Adjust Distances in the Inspector or delete this node to remove switching." % agent._numbers(Array(cuts), ", ")
