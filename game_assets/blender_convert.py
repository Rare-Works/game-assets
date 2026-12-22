"""Runs inside Blender: turns each fbx or obj model in a job list into one glb, with its textures and animations inside."""
import json
import sys
import traceback

import bpy


def convert(model, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if model.lower().endswith(".fbx"):
        bpy.ops.wm.fbx_import(filepath=model)
    else:
        bpy.ops.wm.obj_import(filepath=model)
    if not any(o.type == "MESH" for o in bpy.context.scene.objects) and not bpy.data.actions:
        raise RuntimeError("Error: no mesh and no animation in the file")
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True)


with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as f:
    JOBS = json.load(f)
for job in JOBS:
    try:
        convert(job["model"], job["out"])
    except Exception:
        traceback.print_exc()
