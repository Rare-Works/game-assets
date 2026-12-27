"""Run inside Blender. Keep the original framing for every export, separately for each pose and angle."""
import json
import math
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Vector


def poses(scene, animated):
    if not animated:
        yield "Still"
        return
    tracks = {}
    for obj in scene.objects:
        if obj.animation_data:
            for track in obj.animation_data.nla_tracks:
                if track.strips:
                    tracks.setdefault(track.name, []).append((obj, track.strips[0]))
    if not tracks:
        raise ValueError("No animation tracks imported")
    names = sorted(tracks, key=lambda n: (len(n), n))
    idle = next((name for name in names if "idle" in name.lower()), names[0])
    move = next((name for name in names if name != idle and any(word in name.lower() for word in ("run", "walk"))),
                next((name for name in names if name != idle), idle))
    for name, fraction in ((idle, .45), (move, .8)):
        for obj in scene.objects:
            if obj.animation_data:
                obj.animation_data.action = None
            if obj.pose:
                for bone in obj.pose.bones:
                    bone.matrix_basis.identity()
        for obj, strip in tracks[name]:
            obj.animation_data.action = strip.action
            if hasattr(strip, "action_slot"):
                obj.animation_data.action_slot = strip.action_slot
        start = min(strip.action.frame_range[0] for _, strip in tracks[name])
        end = max(strip.action.frame_range[1] for _, strip in tracks[name])
        frame = start + (end - start) * fraction
        scene.frame_set(math.floor(frame), subframe=frame % 1)
        yield f"{name} {fraction:.0%}"


def framing(scene, rotation):
    graph = bpy.context.evaluated_depsgraph_get()
    meshes = (obj.evaluated_get(graph) for obj in scene.objects if obj.type == "MESH" and obj.visible_get())
    corners = [rotation.inverted() @ (obj.matrix_world @ Vector(c)) for obj in meshes for c in obj.bound_box]
    low, high = (Vector(f(c[i] for c in corners) for i in range(3)) for f in (min, max))
    return rotation @ ((high + low) / 2), max((high - low)[:2]) * 1.1, (high - low).length


def flat_light():
    """Compare base colour under flat light. Keep the shader for cutouts and translucent parts."""
    for material in bpy.data.materials:
        tree = material.node_tree
        if not tree:
            continue
        for node in list(tree.nodes):
            if node.type != "BSDF_PRINCIPLED":
                continue
            alpha = node.inputs["Alpha"]
            if alpha.is_linked or alpha.default_value < 1:
                continue
            color = node.inputs["Base Color"]
            emission = tree.nodes.new("ShaderNodeEmission")
            if color.is_linked:
                tree.links.new(color.links[0].from_socket, emission.inputs[0])
            else:
                emission.inputs[0].default_value = color.default_value
            for link in list(node.outputs[0].links):
                tree.links.new(emission.outputs[0], link.to_socket)


def render(job, frames):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=job["model"])
    scene = bpy.context.scene
    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.type = "ORTHO"
    flat_light()
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 1
    scene.world = bpy.data.worlds.new("World")
    scene.world.color = (1, 1, 1)
    if scene.world.node_tree:
        scene.world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    scene.render.resolution_x = scene.render.resolution_y = 512
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    labels = []
    for pose in poses(scene, job["animated"]):
        bpy.context.view_layer.update()
        for angle in (-60, 125, 210):
            side, up = math.radians(angle), math.radians(12)
            axis = Vector((math.cos(up) * math.cos(side), math.cos(up) * math.sin(side), math.sin(up)))
            rotation = (-axis).to_track_quat("-Z", "Y")
            label = f"{pose} / {angle}°"
            if label not in frames:
                frames[label] = framing(scene, rotation)
            center, size, depth = frames[label]
            camera.data.ortho_scale = size
            camera.location = center + axis * depth * 2
            camera.data.clip_start, camera.data.clip_end = depth * .01, depth * 4
            camera.rotation_euler = rotation.to_euler()
            scene.render.filepath = f"{job['out']}-{len(labels)}.png"
            bpy.ops.render.render(write_still=True)
            labels.append(label)
    Path(job["out"]).write_text(json.dumps(labels), encoding="utf-8")


with open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8") as f:
    jobs = json.load(f)
frames = {}
for job in jobs:
    try:
        render(job, frames)
    except Exception:
        traceback.print_exc()
