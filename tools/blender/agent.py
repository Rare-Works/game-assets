"""Lets the user's AI agent put art in the scene, while the user allows it. The agent's game-assets server writes a question as a small file
in ~/.game-assets/editors/blender-<number>, and the answer goes back the same way: nothing listens on the network.
It can look at the scene, add art that is already in the game, and move or take out what this tool put there. It runs no code of the agent."""
import collections
import json
import math
import os
import shutil
import time
from pathlib import Path

import bpy
import gpu
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Matrix, Quaternion, Vector

BEAT = 1.5  # seconds between signs of life
MOST = 200  # things in one answer
WIDTH, HEIGHT = 1024, 768
SWITCH = "Let my AI agent work in this scene"
_state = {"box": None, "beat": 0.0, "bring_in": None, "until": 0.0}


class No(Exception):
    """What the agent should read."""


def allowed(_=None):
    return bool(_state["box"])


def allow(_, yes):
    if yes and not allowed():
        box = Path(os.environ.get("GAME_ASSETS_HOME") or Path.home() / ".game-assets") / "editors" / f"blender-{os.getpid()}"
        box.mkdir(parents=True, exist_ok=True)
        _state.update(box=box, beat=0.0)
        bpy.app.timers.register(tick, persistent=True)  # also after another file is opened
    elif not yes:
        leave()


def leave():
    if allowed():
        shutil.rmtree(_state["box"], ignore_errors=True)
    _state["box"] = None


def write(name, what):
    """In one go, so nobody reads half a file."""
    path = _state["box"] / name
    new = path.with_name(name + ".new")
    new.write_text(json.dumps(what, ensure_ascii=False), encoding="utf-8")
    new.replace(path)


def in_short(answer):
    """What happened, for the user: they may be looking at something else in the editor."""
    said = [answer["says"].rstrip(":").replace(", not saved yet", "").partition(". ")[0]]
    for row in answer["things"][:3]:
        said.append(f"{row['name']} at {', '.join(f'{v:.4g}' for v in row['at'])}" + (f", size {' x '.join(f'{v:.3g}' for v in row['size'])} m" if "size" in row else ""))
    if len(answer["things"]) > 3:
        said.append(f"and {len(answer['things']) - 3} more")
    return "Your agent: " + "; ".join(said)


def tell_user(text=None):
    """In the bar at the bottom of the window, whatever tab the user is in or goes to."""
    for workspace in bpy.data.workspaces:
        workspace.status_text_set(text)


def untell():
    if _state["until"] > time.monotonic():  # something newer came
        return _state["until"] - time.monotonic()
    tell_user()
    return None


def tick():
    if not allowed():
        return None
    try:
        if time.monotonic() >= _state["beat"]:
            _state["beat"] = time.monotonic() + BEAT
            write("open.json", {"project": "", "editor": "blender"})  # a scene in Blender belongs to no game
        asked = min(_state["box"].glob("*.ask"), default=None)  # the oldest first
        if asked:
            taken = asked.with_suffix(".taken")
            asked.replace(taken)
            question = json.loads(taken.read_text(encoding="utf-8"))
            taken.unlink()
            window = bpy.context.window_manager.windows[0]
            with bpy.context.temp_override(window=window, scene=window.scene, view_layer=window.view_layer):
                try:
                    answer = {"look": look, "add": add, "change": change}[question["do"]](window.scene, question)
                except No as e:
                    answer = {"error": str(e)}
                except Exception as e:
                    answer = {"error": f"The panel in Blender stopped at this: {e}"}
            write(asked.with_suffix(".answer").name, answer)
            if question.get("do") != "look" and "says" in answer:
                tell_user(in_short(answer))
                _state["until"] = time.monotonic() + 15
                if not bpy.app.timers.is_registered(untell):
                    bpy.app.timers.register(untell, first_interval=15)
    except OSError:  # the server had the file open just now; the next round gets it
        pass
    return 0.2


# Looking

def ours(thing):
    return "game_assets_id" in thing


def things(scene):
    """Everything worth naming. A model is one thing, whatever it is made of."""
    return [o for o in scene.objects if not (ours(o) and o.parent and ours(o.parent))]


def whole(thing):
    """The lowest and highest corner of the space it takes up, or None."""
    parts = [thing, *thing.children_recursive] if ours(thing) else [thing]
    corners = [o.matrix_world @ Vector(c) for o in parts if o.type in {"MESH", "CURVE", "SURFACE", "META", "FONT"} for c in o.bound_box]
    return (Vector(map(min, zip(*corners))), Vector(map(max, zip(*corners)))) if corners else None


def stands(thing):
    """Where it is: the middle of its bottom."""
    box = whole(thing)
    return Vector(((box[0].x + box[1].x) / 2, (box[0].y + box[1].y) / 2, box[0].z)) if box else thing.matrix_world.translation.copy()


def own(thing):
    """The turn and size a model comes with from its maker's program. What the agent says goes on top of it."""
    kept = thing.get("game_assets_own")
    return (Quaternion(kept[:4]), Vector(kept[4:])) if kept else (Quaternion(), Vector((1, 1, 1)))


def rows(found):
    out = []
    for o in found:
        turn, size = own(o)
        at, turned, scale = o.matrix_basis.decompose()
        row = {"name": o.name, "what": "model" if ours(o) else o.type.capitalize(), "at": list(stands(o)), "turn": [math.degrees(a) for a in (turned @ turn.inverted()).to_euler()], "scale": scale.x / size.x if size.x else 1}
        if box := whole(o):
            row["size"] = list(box[1] - box[0])
        if o.get("game_assets_slot"):
            row["slot"] = o["game_assets_slot"]
        out.append(row)
    return out


def named(scene, name):
    found = [o for o in scene.objects if o.name == name]
    if not found:
        raise No(f"There is no {name} in the scene. scene_look lists the names.")
    if len(found) > 1:  # one of them comes from another file
        raise No(f"Two things in the scene are called {name}. Ask the user to give one another name. Nothing was changed.")
    return found[0]


def only_here(things_):
    """An object can be in several scenes, or belong to another file. The user sees only this scene."""
    for o in things_:
        if len(o.users_scene) > 1 or o.library:
            raise No(f"{o.name} is also in another scene or file, which would change with it. Ask the user. Nothing was changed.")


def look(scene, question):
    bpy.context.view_layer.update()
    found = things(scene)
    wanted = [o for o in found if not question["find"] or any(word in o.name.lower() for word in question["find"])]
    answer = {"scene": bpy.data.filepath or "not saved yet", "space": "3D, in metres, z is up, a model's front is usually -y.", "count": len(wanted), "things": rows(wanted[:MOST])}
    answer["slots"] = collections.Counter(o["game_assets_slot"] for o in wanted if o.get("game_assets_slot"))  # also of what no longer fits in things
    if question["picture"]:
        around = named(scene, question["around"]) if question["around"] else None
        path = _state["box"] / f"picture-{time.time_ns()}.png"
        if shoot(scene, [around] if around else found, path, 2.5 if around else 1):
            answer["picture"] = str(path)
    return answer


def shoot(scene, shown, path, room):
    """A picture from the front, a little above. The user's view stays as it is; only its shading is used."""
    boxes = [box for o in shown if not o.hide_get() and (box := whole(o))]
    area = next((a for a in bpy.context.window.screen.areas if a.type == "VIEW_3D"), None)
    if not boxes or not area:
        return False
    low, high = Vector(map(min, zip(*(b[0] for b in boxes)))), Vector(map(max, zip(*(b[1] for b in boxes))))
    middle, far = (low + high) / 2, max((high - low).length / 2, 0.1) * room
    way = Vector((0.5, -1, 0.6)).normalized()
    camera = Matrix.Translation(middle + way * far / math.sin(math.radians(22.5))) @ way.to_track_quat("Z", "Y").to_matrix().to_4x4()
    near, end, tall = far / 100, far * 100, 1 / math.tan(math.radians(22.5))
    lens = Matrix(((tall * HEIGHT / WIDTH, 0, 0, 0), (0, tall, 0, 0), (0, 0, (end + near) / (near - end), 2 * end * near / (near - end)), (0, 0, -1, 0)))
    space, region = area.spaces.active, next(r for r in area.regions if r.type == "WINDOW")
    lines = space.overlay.show_overlays
    canvas = gpu.types.GPUOffScreen(WIDTH, HEIGHT)
    try:
        space.overlay.show_overlays = False
        canvas.draw_view3d(scene, bpy.context.view_layer, space, region, camera.inverted(), lens, do_color_management=True)
        with canvas.bind():
            dots = gpu.state.active_framebuffer_get().read_color(0, 0, WIDTH, HEIGHT, 4, 0, "FLOAT")
        dots.dimensions = WIDTH * HEIGHT * 4
    finally:
        space.overlay.show_overlays = lines
        canvas.free()
    image = bpy.data.images.new("Game Assets picture", WIDTH, HEIGHT)
    try:
        image.pixels.foreach_set(dots)
        image.file_format = "PNG"
        image.filepath_raw = str(path)
        image.save()
    finally:
        bpy.data.images.remove(image)
    return True


# Changing

def step(name):
    """What was done since the last one is one step for undo."""
    bpy.ops.ed.undo_push(message=f"Game Assets: {name}")


def place(thing, spot):
    """Makes it stand at the spot. What the spot leaves out stays as it is."""
    there = Vector(spot["at"]) if spot["at"] else stands(thing)
    own_turn, own_size = own(thing)
    at, turn, size = thing.matrix_basis.decompose()
    if spot["turn"]:
        turn = Euler(map(math.radians, spot["turn"])).to_quaternion() @ own_turn
    if spot["scale"]:
        size = own_size * spot["scale"]
    thing.matrix_basis = Matrix.LocRotScale(at, turn, size)
    bpy.context.view_layer.update()
    world = thing.matrix_world.copy()
    world.translation += there - stands(thing)
    thing.matrix_world = world
    bpy.context.view_layer.update()


def check(spot):
    if spot["at"] and len(spot["at"]) != 3:
        raise No("Blender's scene is 3D: give at as [x, y, z]. Nothing was changed.")
    if spot["turn"] and len(spot["turn"]) != 3:
        raise No("Blender's scene is 3D: give turn as [x, y, z] degrees. Nothing was changed.")


def copy(scene, top):
    """Another one of a model, with the same meshes and materials."""
    new = {o: o.copy() for o in [top, *top.children_recursive]}
    for old, o in new.items():
        scene.collection.objects.link(o)
        if old.parent in new:
            o.parent = new[old.parent]
            o.matrix_parent_inverse = old.matrix_parent_inverse.copy()
        for change_ in o.modifiers:
            if getattr(change_, "object", None) in new:
                change_.object = new[change_.object]
    return new[top]


def show_user(scene, shown):
    """Turns the user's views of this scene to these things, unless they are well in them already."""
    boxes = [whole(o) or (o.matrix_world.translation,) * 2 for o in shown]
    low, high = (Vector([pick(b[n][a] for b in boxes) for a in range(3)]) for n, pick in enumerate((min, max)))
    middle, far = (low + high) / 2, max((high - low).length / 2, 0.1)
    open_ = {window.screen: window.scene for window in bpy.context.window_manager.windows}
    for screen in {screen for workspace in bpy.data.workspaces for screen in workspace.screens}:  # also the tabs the user isn't in now
        for area in screen.areas if open_.get(screen, scene) == scene else ():
            if area.type != "VIEW_3D":
                continue
            view = area.spaces.active.region_3d
            region = next(r for r in area.regions if r.type == "WINDOW")
            if view.view_perspective == "CAMERA":  # the user looks through the scene's camera
                continue
            spots = [location_3d_to_region_2d(region, view, Vector((x, y, z))) for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)]
            spot = location_3d_to_region_2d(region, view, middle)
            if screen in open_ and view.view_distance < far * 40 and spot and 0.2 < spot.x / region.width < 0.8 and 0.2 < spot.y / region.height < 0.8 and all(s and 0 < s.x < region.width and 0 < s.y < region.height for s in spots):
                continue
            view.view_location, view.view_distance = middle, far * 4


def add(scene, question):
    if bpy.context.mode != "OBJECT":
        raise No("The user is editing something in Blender. Ask them to go back to Object Mode first.")
    art, spots = question["art"], question["spots"]
    files = [Path(art["root"]) / f for f in art["files"]]
    if art["kind"] in ("model", "animation"):
        if not any(f.suffix.lower() in (".glb", ".gltf") for f in files):
            raise No(f"{art['slot']} is no glb file, so it can't come into Blender this way. Place it again with format=glb and replace=true.")
        if not spots:
            raise No("Say in spots where it goes.")
    elif art["kind"] not in ("texture", "hdri"):
        raise No(f"Art of the kind {art['kind']} doesn't go in a scene in Blender.")
    for spot in spots:
        check(spot)
    meshes = [named(scene, name) for name in question["on"]] if art["kind"] == "texture" else []
    if art["kind"] == "texture" and not meshes:
        raise No("Say in on which things get this surface.")
    if bare := next((o for o in meshes if o.type != "MESH"), None):
        raise No(f"{bare.name} is not a mesh, so it can't get a surface. Nothing was changed.")
    only_here(meshes)
    for o in meshes:
        if o.data.users > 1 or o.data.library:  # copies share their mesh, and only this one was meant
            o.data = o.data.copy()
    made = _state["bring_in"]({"scene": scene.name, "at": Vector(), "objects": question["on"]}, art | {"title": art["slot"].rpartition("/")[2]}, files)
    if art["kind"] == "texture":
        step(f"{art['slot']} on {len(meshes)}")
        show_user(scene, meshes)
        return {"says": f"The surface {art['slot']} is on:", "things": rows(meshes)}
    if art["kind"] == "hdri":
        step(art["slot"])
        return {"says": f"{art['slot']} is the sky of the scene. It shows in Blender's rendered view.", "things": []}
    tops = [o for o in made if o.parent not in made]
    top = tops[0]
    if len(tops) > 1:  # one thing to move
        top = bpy.data.objects.new(art["slot"].rpartition("/")[2], None)
        scene.collection.objects.link(top)
        for o in tops:
            o.parent = top
        for key in ("id", "author", "license", "page"):
            top[f"game_assets_{key}"] = art[key]
    turn, size = top.matrix_basis.decompose()[1:]
    top["game_assets_own"], top["game_assets_slot"] = [*turn, *size], art["slot"]
    all_ = [top, *(copy(scene, top) for _ in spots[1:])]
    bpy.context.view_layer.update()
    for thing, spot in zip(all_, spots):
        place(thing, spot)
    step(f"add {art['slot']}")
    show_user(scene, all_)
    return {"says": "Added to the scene, not saved yet:", "things": rows(all_)}


def change(scene, question):
    thing = named(scene, question["thing"])
    if not ours(thing):
        raise No(f"{thing.name} wasn't added with this tool, so it is the user's to change.")
    only_here([thing, *thing.children_recursive])
    if bpy.context.mode != "OBJECT":
        raise No("The user is editing something in Blender. Ask them to go back to Object Mode first.")
    if question["remove"]:
        if not all(map(ours, thing.children_recursive)):
            raise No(f"{thing.name} holds other things of the user, so it stays.")
        name = thing.name
        for o in [*thing.children_recursive, thing]:
            bpy.data.objects.remove(o)
        step(f"take out {name}")
        return {"says": f"{name} is out of the scene. Its files are still in the game.", "things": []}
    check(question)
    place(thing, question)
    step(f"move {thing.name}")
    show_user(scene, [thing])
    return {"says": "Changed, not saved yet:", "things": rows([thing])}
