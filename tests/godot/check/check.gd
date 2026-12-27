@tool
extends EditorPlugin
## Does the add-on load in this Godot, turn the view to new art and say what it is? Prints CHECKED when all of it works.


func _enter_tree() -> void:
	_check.call_deferred()


func _check() -> void:
	for frame in 60:  # the editor is still opening
		await get_tree().process_frame
	var agent := _find(EditorInterface.get_base_control(), func(n: Node) -> bool: return n.has_method("_show_user"))
	var good := agent != null
	for round in 2 if good else 0:
		good = await _seen(agent, Node3D.new(), func(n: Node3D) -> void: n.position = Vector3(500, 0, 500), func(n: Node3D) -> float:
			return EditorInterface.get_editor_viewport_3d(0).get_camera_3d().global_position.distance_to(n.position)) and good
		good = await _seen(agent, Node2D.new(), func(n: Node2D) -> void: n.position = Vector2(90000, 90000), func(n: Node2D) -> float:
			var view := EditorInterface.get_editor_viewport_2d()
			return (view.global_canvas_transform * n.position).distance_to(Vector2(view.size) / 2)) and good
		_other_keys(EditorInterface.get_base_control())  # and once more for a user who changed them
	if good:
		agent._tell_user({"says": "Added to the scene, not saved yet:", "things": [{"name": "Barrel", "at": [1, 0, 2.5], "size": [1, 1, 1]}]})
		good = await _counts(agent) and good
	print("CHECKED" if good else "FAILED")
	get_tree().quit(0 if good else 1)


func _other_keys(node: Node) -> void:
	if node is PopupMenu:
		for item: int in node.item_count:
			var shortcut: Shortcut = node.get_item_shortcut(item)
			if shortcut and shortcut.get_as_text() in ["F", "Shift+F"]:
				var key := InputEventKey.new()
				key.keycode = KEY_F9
				shortcut.events = [key]
	for child in node.get_children(true):
		_other_keys(child)


## Puts a thing far away in a new scene. Does the view go there?
func _seen(agent: Node, thing: Node, away: Callable, distance: Callable) -> bool:
	thing.name = "Thing"
	var root: Node = thing.duplicate()
	root.name = "Scene"
	var scene := PackedScene.new()
	scene.pack(root)
	var path := "res://%s-%d.tscn" % [thing.get_class(), Time.get_ticks_msec()]
	ResourceSaver.save(scene, path)
	root.free()
	EditorInterface.open_scene_from_path(path)
	EditorInterface.set_main_screen_editor("3D" if thing is Node3D else "2D")
	for frame in 30:
		await get_tree().process_frame
	away.call(thing)
	EditorInterface.get_edited_scene_root().add_child(thing)
	thing.owner = EditorInterface.get_edited_scene_root()
	var before: float = distance.call(thing)
	var nodes: Array[Node] = [thing]
	await agent._show_user(nodes)
	for frame in 120:  # the view glides there
		await get_tree().process_frame
	var after: float = distance.call(thing)
	print("%s: %.1f away, then %.1f" % [thing.get_class(), before, after])
	return after < before / 10


func _find(node: Node, fits: Callable) -> Node:
	if fits.call(node):
		return node
	for child in node.get_children(true):
		var found := _find(child, fits)
		if found:
			return found
	return null


## Is every copy of a slot counted, also in a scene too long to list?
func _counts(agent: Node) -> bool:
	FileAccess.open("res://game-assets.json", FileAccess.WRITE).store_string('{"assets": {"barrel": {"files": {"barrel.tscn": ""}}}}')
	var root := Node3D.new()
	add_child(root)
	for n in 250:
		var barrel := Node3D.new()
		root.add_child(barrel)
		barrel.owner = root
		barrel.scene_file_path = "res://barrel.tscn"
	var said: Dictionary = await agent._look({"find": [], "around": "", "picture": false}, root)
	root.queue_free()
	DirAccess.remove_absolute("res://game-assets.json")
	return said.slots == {"barrel": 250} and said.things.size() == 200
