"""Runs inside Blender: turns each fbx or obj model in a job list into one glb, with its textures and animations inside."""
import json
import re
import sys
import traceback

import bpy


def dress(material, maps):
    """Joins pictures to a material that came without any. maps: {"color": path, ...}"""
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    surface = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not surface:
        return
    surface.inputs["Emission Strength"].default_value = 0  # some exporters write a white glow that would hide the picture
    for name, path in maps.items():
        picture = nodes.new("ShaderNodeTexImage")
        picture.image = bpy.data.images.load(path)
        if name != "color":
            picture.image.colorspace_settings.name = "Non-Color"
        if name == "normal":
            bend = nodes.new("ShaderNodeNormalMap")
            links.new(picture.outputs["Color"], bend.inputs["Color"])
            links.new(bend.outputs["Normal"], surface.inputs["Normal"])
        else:
            links.new(picture.outputs["Color"], surface.inputs[{"color": "Base Color", "roughness": "Roughness", "metalness": "Metallic"}[name]])


def convert(model, out, sets):
    """sets: {name: {"color": path, ...}}, pictures named after the material they belong to."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if model.lower().endswith(".fbx"):
        bpy.ops.wm.fbx_import(filepath=model)
    else:
        bpy.ops.wm.obj_import(filepath=model)
    if not any(o.type == "MESH" for o in bpy.context.scene.objects) and not bpy.data.actions:
        raise RuntimeError("Error: no mesh and no animation in the file")
    bare = [m for m in bpy.data.materials if not (m.node_tree and any(n.type == "TEX_IMAGE" for n in m.node_tree.nodes))]
    if not bpy.data.materials and len(sets) == 1:  # one set of pictures and a mesh with no material at all
        bare = [bpy.data.materials.new(next(iter(sets)))]
        for o in bpy.context.scene.objects:
            if o.type == "MESH":
                o.data.materials.append(bare[0])
    for material in bare:
        name = material.name.lower()
        maps = sets.get(name) or sets.get(re.sub(r"[._]\d+$", "", name)) or (next(iter(sets.values())) if len(sets) == 1 and len(bare) == 1 else None)
        if maps:
            dress(material, maps)
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_yup=True)


with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as f:
    JOBS = json.load(f)
for job in JOBS:
    try:
        convert(job["model"], job["out"], job["sets"])
    except Exception:
        traceback.print_exc()
