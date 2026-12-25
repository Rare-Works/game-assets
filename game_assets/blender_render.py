"""Runs inside Blender: renders each model in a job list to a small picture.
Camera and light setup adapted from jbcom/game-asset-mcp render_preview.py (MIT License, copyright its authors)."""
import json
import math
import sys
import traceback

import bpy
from mathutils import Vector


def render(model, out, behind=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = model.rsplit(".", 1)[-1].lower()
    if ext in ("glb", "gltf"):
        bpy.ops.import_scene.gltf(filepath=model)
    elif ext == "fbx":
        bpy.ops.wm.fbx_import(filepath=model)
    else:
        bpy.ops.wm.obj_import(filepath=model)
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    # The importer's bone shapes are meshes too, but hidden; leave them out of the framing.
    corners = [o.matrix_world @ Vector(c) for o in scene.objects if o.type == "MESH" and o.visible_get() for c in o.bound_box]
    if not corners:
        raise RuntimeError("Error: no mesh in the file")
    low, high = (Vector(f(c[i] for c in corners) for i in range(3)) for f in (min, max))
    center, radius = (low + high) / 2, max((high - low).length / 2, 1e-4)

    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.lens = 50
    camera.data.clip_start, camera.data.clip_end = radius / 100, radius * 100
    # glTF models face -Y in Blender, so look from the front right and above, or from the back left.
    side, up = math.radians(120 if behind else -60), math.radians(25)
    camera.location = center + Vector((math.cos(up) * math.cos(side), math.cos(up) * math.sin(side), math.sin(up))) * radius * 3.1
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()

    turn = -1 if behind else 1  # the light comes along, so its back is no darker than it is
    for energy, direction in ((5, (0.6 * turn, -turn, 1.2)), (2.5, (-turn, -0.6 * turn, 0.5)), (1.5, (0, turn, 0.8))):
        light = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
        light.data.energy = energy
        light.rotation_euler = (-Vector(direction)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(light)
    scene.world = bpy.data.worlds.new("World")
    scene.world.color = (0.25, 0.25, 0.25)

    for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x = scene.render.resolution_y = 256
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)


with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as f:
    JOBS = json.load(f)
for job in JOBS:
    try:
        render(job["model"], job["out"], job.get("behind", False))
    except Exception:
        traceback.print_exc()
