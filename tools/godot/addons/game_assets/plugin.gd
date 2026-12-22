@tool
extends EditorPlugin

var dock: Control


func _enter_tree() -> void:
	dock = preload("dock.gd").new()
	dock.name = "Game Assets"
	dock.undo = get_undo_redo()
	add_control_to_dock(DOCK_SLOT_RIGHT_UL, dock)


func _exit_tree() -> void:
	remove_control_from_docks(dock)
	dock.queue_free()
