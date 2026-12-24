"""Game Assets for Blender: a panel in the 3D view's sidebar that searches free art and brings it into the scene.
It runs the game-assets command line (uvx game-assets) in the background, so licenses are checked the same way everywhere."""
import json
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

import bpy
import bpy.utils.previews
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty

from . import agent

KINDS = [("model", "Models", "Objects, buildings, characters"), ("texture", "Surfaces", "Wood, stone, metal: a material on the selected object"), ("hdri", "Skies", "Light and background for the world")]
COLORS = [("ANY", "Any color", ""), *((name, name, "Sorts the best matches by how much of this color they show") for name in ("Red", "Orange", "Yellow", "Green", "Turquoise", "Blue", "Purple", "Pink", "Brown", "Beige", "Gold", "White", "Gray", "Black"))]
MAPS = {"color": "Base Color", "roughness": "Roughness", "metalness": "Metallic", "opacity": "Alpha"}
NEEDS = "0.48.0"  # the first version that searches by color
_pictures = None
_job = {"thread": None, "timer": None, "say": ""}


def tool(prefs):
    """The command that starts game-assets, or None when uv is not installed."""
    if prefs.command.strip():
        return [prefs.command.strip()]
    uvx = shutil.which("uvx") or next((str(p) for p in (Path.home() / ".local/bin/uvx.exe", Path.home() / ".local/bin/uvx") if p.exists()), None)
    return [uvx, "--from", f"game-assets>={NEEDS}", "game-assets"] if uvx else None


def call(command, *args):
    """Runs the tool and gives back what it printed."""
    quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if hasattr(subprocess, "CREATE_NO_WINDOW") else {}
    done = subprocess.run([*command, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, **quiet)
    if done.returncode:
        raise RuntimeError((done.stderr.strip() or done.stdout.strip() or "game-assets stopped").splitlines()[-1][:300])
    return done.stdout


def prefs_of(context):
    return context.preferences.addons[__package__].preferences


def start(work, finish, say):
    """work() runs beside Blender; finish(result) runs in Blender itself, where the scene may be changed."""
    if _job["thread"]:
        return False
    box = {}

    def run():
        try:
            box["result"] = work()
        except Exception as e:  # shown in the panel
            box["error"] = str(e)
    _job.update(thread=threading.Thread(target=run, daemon=True), say=say)
    _job["thread"].start()

    def look():
        if _job["thread"].is_alive():
            return 0.2
        _job.update(thread=None, timer=None, say=box.get("error", ""))
        if "result" in box:
            try:
                finish(box["result"])
            except Exception as e:
                _job["say"] = str(e)
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
        return None
    _job["timer"] = look
    bpy.app.timers.register(look)
    return True


def maker(asset):
    """Who made it and the site it comes from. Poly Haven's rules, for one, ask to show that."""
    return f"{asset['author']} on {asset['site']}" if asset.get("site") else asset["author"]


def slot_of(asset_id):
    """A name the tool accepts, the same one each time for the same asset."""
    return re.sub(r"[^a-z0-9]+", "-", asset_id.lower()).strip("-")[-60:].strip("-")


def material_from(name, files):
    """A material that joins the maps of a surface. One picture alone is its color."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    surface = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    pictures = [f for f in sorted(files) if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".exr")]
    for path in pictures:
        stem = "color" if len(pictures) == 1 else path.stem
        if stem not in MAPS and stem != "normal":
            continue
        picture = nodes.new("ShaderNodeTexImage")
        picture.image = bpy.data.images.load(str(path), check_existing=True)
        if stem != "color":
            picture.image.colorspace_settings.name = "Non-Color"
        if stem == "normal":
            bend = nodes.new("ShaderNodeNormalMap")
            links.new(picture.outputs["Color"], bend.inputs["Color"])
            links.new(bend.outputs["Normal"], surface.inputs["Normal"])
        else:
            links.new(picture.outputs["Color"], surface.inputs[MAPS[stem]])
    return material


def target_of(context):
    """Where the user wanted it when they clicked. Names, because an undo during the download makes old objects invalid."""
    return {"scene": context.scene.name, "at": context.scene.cursor.location.copy(), "objects": [o.name for o in context.selected_objects if o.type == "MESH"]}


def bring_in(target, asset, files):
    """Puts placed files into the scene. target: from target_of(); asset: the search result; files: absolute paths."""
    scene = bpy.data.scenes.get(target["scene"])
    if not scene:
        raise RuntimeError("The scene it was meant for is gone. The files are in your folder.")
    marks = {"game_assets_id": asset["id"], "game_assets_author": asset["author"], "game_assets_license": asset["license"], "game_assets_page": asset["page"]}
    model = next((f for f in files if f.suffix.lower() in (".glb", ".gltf")), None)
    if model:
        before = set(bpy.data.objects)
        with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0], collection=scene.collection):
            bpy.ops.import_scene.gltf(filepath=str(model))
        made = [o for o in bpy.data.objects if o not in before]
        for top in (o for o in made if o.parent not in made):
            top.name = asset["title"]
            top.location = top.location + target["at"]
    elif asset["kind"] == "hdri":
        sky = next(f for f in files if f.suffix.lower() in (".hdr", ".exr"))
        world = bpy.data.worlds.new(asset["title"])
        world.use_nodes = True
        light = world.node_tree.nodes.new("ShaderNodeTexEnvironment")
        light.image = bpy.data.images.load(str(sky), check_existing=True)
        ground = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
        world.node_tree.links.new(light.outputs["Color"], ground.inputs["Color"])
        scene.world = world
        made = [world]
    else:
        made = [material_from(asset["title"], files)]
        for o in filter(None, map(bpy.data.objects.get, target["objects"])):
            o.data.materials.clear()
            o.data.materials.append(made[0])
    for thing in made:
        for key, value in marks.items():
            thing[key] = value
    return made


def cannot_start(context):
    """Why nothing can be fetched now, or ''."""
    if not bpy.app.online_access:
        return "Turn on Allow Online Access in Preferences, System"
    return "" if tool(prefs_of(context)) else "Install uv first: docs.astral.sh/uv"


class Found(bpy.types.PropertyGroup):
    row: StringProperty()


class GAMEASSETS_OT_search(bpy.types.Operator):
    bl_idname = "gameassets.search"
    bl_label = "Search"
    bl_description = "Search free art for these words"
    page: IntProperty(default=1)

    def execute(self, context):
        scene, command = context.scene, tool(prefs_of(context))
        if why := cannot_start(context):
            self.report({"ERROR"}, why)
            return {"CANCELLED"}
        args = [scene.game_assets_words, "--kind", scene.game_assets_kind, "--limit", "12", "--page", str(self.page), "--json", *(["--credit"] if scene.game_assets_credit else []),
                *(["--like", scene.game_assets_like] if scene.game_assets_like else []), *(["--color", scene.game_assets_color] if scene.game_assets_color != "ANY" else [])]

        def work():
            answer = json.loads(call(command, "search", *args))
            rows = answer["assets"]
            if not rows and answer["problems"]:
                raise RuntimeError(answer["problems"][0])
            folder = Path(tempfile.gettempdir()) / "game-assets-blender"
            shown = json.loads(call(command, "preview", *[r["id"] for r in rows], "--each", str(folder))) if rows else {}
            return rows, shown

        def finish(result):
            rows, shown = result
            scene.game_assets_found.clear()
            for row in rows:
                scene.game_assets_found.add().row = json.dumps(row)
                path = shown.get(row["id"], {}).get("picture")
                if path and row["id"] not in _pictures:
                    _pictures.load(row["id"], path, "IMAGE")
            scene.game_assets_page = self_page
            _job["say"] = "" if rows else "Nothing found. Try one plain word."
        self_page = self.page
        start(work, finish, "Searching...")
        return {"FINISHED"}


class GAMEASSETS_OT_like(bpy.types.Operator):
    bl_idname = "gameassets.like"
    bl_label = "Goes with it"
    number: IntProperty(default=-1)

    @classmethod
    def description(cls, context, properties):
        return "Search all art again" if properties.number < 0 else "Show what goes with this one: its pack first, then the same maker and look"

    def execute(self, context):
        scene = context.scene
        a = json.loads(scene.game_assets_found[self.number].row) if self.number >= 0 else {"id": "", "title": ""}
        scene.game_assets_like, scene.game_assets_like_title = a["id"], a["title"]
        if self.number >= 0:
            scene.game_assets_color = "ANY"
            scene.game_assets_words = ""  # no words: more of the same. The user can then type what else should go with it
        return bpy.ops.gameassets.search(page=1)


class GAMEASSETS_OT_bring(bpy.types.Operator):
    bl_idname = "gameassets.bring"
    bl_label = "Bring in"
    bl_options = {"REGISTER", "UNDO"}
    number: IntProperty()

    @classmethod
    def description(cls, context, properties):
        a = json.loads(context.scene.game_assets_found[properties.number].row)
        return f"{a['title']} by {maker(a)}, {a['license']}. {a['detail']}"

    def execute(self, context):
        if why := cannot_start(context):
            self.report({"ERROR"}, why)
            return {"CANCELLED"}
        target = target_of(context)
        asset, prefs = json.loads(context.scene.game_assets_found[self.number].row), prefs_of(context)
        command, folder, slot = tool(prefs), Path(bpy.path.abspath(prefs.folder)).resolve(), slot_of(asset["id"])

        def work():
            folder.mkdir(parents=True, exist_ok=True)
            args = ["--project", str(folder), "--engine", "other", "--replace", *(["--credit"] if asset["asks_credit"] else []), *(["--format", "glb"] if asset["kind"] in ("model", "animation") else [])]
            call(command, "place", asset["id"], slot, *args)
            return [folder / f for f in json.loads((folder / "game-assets.json").read_text(encoding="utf-8"))["assets"][slot]["files"]]
        start(work, lambda files: bring_in(target, asset, files), f"Getting {asset['title']}...")
        return {"FINISHED"}


class GAMEASSETS_PT_panel(bpy.types.Panel):
    bl_label = "Game Assets"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Game Assets"

    def draw(self, context):
        layout, scene = self.layout, context.scene
        layout.prop(scene, "game_assets_kind", expand=True)
        layout.prop(scene, "game_assets_words", text="", icon="VIEWZOOM")
        layout.prop(scene, "game_assets_color", text="")
        layout.prop(scene, "game_assets_credit")
        if scene.game_assets_like:
            row = layout.row()
            row.label(text=f"Goes with {scene.game_assets_like_title}")
            row.operator("gameassets.like", text="", icon="X").number = -1
        row = layout.row()
        row.enabled = not _job["thread"]
        row.operator("gameassets.search").page = 1
        if _job["say"]:
            layout.label(text=_job["say"])
        grid = layout.grid_flow(row_major=True, columns=2, even_columns=True)
        grid.enabled = not _job["thread"]
        for n, item in enumerate(scene.game_assets_found):
            a = json.loads(item.row)
            box = grid.box()
            if a["id"] in _pictures:
                box.template_icon(icon_value=_pictures[a["id"]].icon_id, scale=5)
            box.operator("gameassets.bring", text=a["title"]).number = n
            box.operator("gameassets.like").number = n
            box.label(text=maker(a))
            box.label(text=a["license"])
        if len(scene.game_assets_found) == 12:
            layout.operator("gameassets.search", text="More").page = scene.game_assets_page + 1
        layout.prop(context.window_manager, "game_assets_agent")


class GameAssetsPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    folder: StringProperty(name="Folder for the art", subtype="DIR_PATH", default=str(Path.home() / "Blender Game Assets"))
    command: StringProperty(name="Command", description="Path of the game-assets program. Empty: uvx game-assets")

    def draw(self, context):
        self.layout.prop(self, "folder")
        self.layout.prop(self, "command")
        self.layout.label(text="Credit lines for art that asks for one are in ASSET_CREDITS.md in that folder.")


CLASSES = (Found, GAMEASSETS_OT_search, GAMEASSETS_OT_like, GAMEASSETS_OT_bring, GAMEASSETS_PT_panel, GameAssetsPreferences)


def register():
    global _pictures
    _pictures = bpy.utils.previews.new()
    for c in CLASSES:
        bpy.utils.register_class(c)
    agent._state["bring_in"] = bring_in
    bpy.types.WindowManager.game_assets_agent = BoolProperty(name=agent.SWITCH, get=agent.allowed, set=agent.allow, description="Your agent can then see what is in the scene, add art from your game to it, "
                                                             "and move or take out that art. Undo takes back each step. Off again when Blender starts anew")
    bpy.types.Scene.game_assets_words = StringProperty(name="Words", description="Like barrel, or a stone bridge over a river")
    bpy.types.Scene.game_assets_kind = EnumProperty(name="Kind", items=KINDS)
    bpy.types.Scene.game_assets_color = EnumProperty(name="Color", items=COLORS)
    bpy.types.Scene.game_assets_credit = BoolProperty(name="Also art that asks for credit", description="CC-BY and OGA-BY: free, but the maker must be named")
    bpy.types.Scene.game_assets_like = StringProperty()
    bpy.types.Scene.game_assets_like_title = StringProperty()
    bpy.types.Scene.game_assets_page = IntProperty(default=1)
    bpy.types.Scene.game_assets_found = CollectionProperty(type=Found)


def unregister():
    agent.leave()
    del bpy.types.WindowManager.game_assets_agent
    if _job["timer"] and bpy.app.timers.is_registered(_job["timer"]):  # a download that is still running must not touch the scene anymore
        bpy.app.timers.unregister(_job["timer"])
    _job.update(thread=None, timer=None, say="")
    for name in ("words", "kind", "color", "credit", "like", "like_title", "page", "found"):
        delattr(bpy.types.Scene, f"game_assets_{name}")
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    bpy.utils.previews.remove(_pictures)
