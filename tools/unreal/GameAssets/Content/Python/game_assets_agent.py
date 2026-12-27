"""Lets the user's AI agent put art in the open level, while the user allows it. The agent's game-assets server writes a question as a small file
in ~/.game-assets/editors/unreal-<number>, and the answer goes back the same way: nothing listens on the network.
It can look at the level, add art that is already in the game, and move or take out what this tool put there. It runs no code of the agent."""
import collections
import hashlib
import json
import math
import os
import re
import shutil
import struct
import tempfile
import time
from pathlib import Path

import unreal

import game_assets_held

BEAT = 1.5  # seconds between signs of life
MOST = 200  # things in one answer
WIDTH, HEIGHT = 1024, 768
SWITCH = "Let my AI agent work in this scene"
OURS, SLOT = "game_assets", "game_assets_slot:"  # tags on what this tool added
SKY, OLD_SKY = "game_assets_sky", "game_assets_old_sky"  # the ball with the sky on it, and what was the sky before
LIGHT = "game_assets_light:"  # on a sky light that was there: how it was
SHAPES = 16, 16, 200_000  # solid pieces a still model is made of, corners of each, how closely they follow it
GOES_ON = re.compile(r"(?<![a-z])(ambien(t|ce)|music|loop|wind|rain|hum|drone|campfire|river|waterfall)(?![a-z]|[-_ ]([a-z]+[-_ ])*(win|won|lose|lost|over|victory|up)(?![a-z]))")  # sounds that don't end
IMPORTS = {"model": 2, "animation": 2, "audio": 2, "voice": 2}  # one up when this file brings a kind in differently: what is there is then imported again
FAR = 100_000  # cm. What is bigger is a sky or a landscape: no use to frame a picture around it
UNSEEN = ("WorldDataLayers", "WorldPartitionMiniMap", "WorldPartitionHLOD", "LandscapeStreamingProxy", "Brush", "DefaultPhysicsVolume", "WorldSettings", "LevelBounds", "RecastNavMesh", "AbstractNavData")
_state = {"box": None, "beat": 0.0, "next": 0.0, "busy": False, "tick": None, "stop": None, "entry": None, "tell": [], "tell_at": 0.0}


class No(Exception):
    """What the agent should read."""


# The switch

def allowed():
    return bool(_state["box"])


def allow(yes):
    if yes and not allowed():
        box = Path(os.environ.get("GAME_ASSETS_HOME") or Path.home() / ".game-assets") / "editors" / f"unreal-{os.getpid()}"
        box.mkdir(parents=True, exist_ok=True)
        _state.update(box=box, beat=0.0, next=0.0, tick=unreal.register_slate_post_tick_callback(tick))
        _state["stop"] = _state["stop"] or unreal.register_python_shutdown_callback(leave)
    elif not yes:
        leave()


def leave():
    if allowed():
        unreal.unregister_slate_post_tick_callback(_state["tick"])
        shutil.rmtree(_state["box"], ignore_errors=True)
    _state["box"] = None


@unreal.uclass()
class GameAssetsSwitch(unreal.ToolMenuEntryScript):
    @unreal.ufunction(override=True)
    def execute(self, context):
        allow(not allowed())

    @unreal.ufunction(override=True)
    def get_check_state(self, context):
        return unreal.CheckBoxState.CHECKED if allowed() else unreal.CheckBoxState.UNCHECKED


def menu():
    """Tools > Game Assets."""
    menus = unreal.ToolMenus.get()
    tools = menus.extend_menu("LevelEditor.MainMenu.Tools")
    tools.add_section("GameAssets", "Game Assets")
    entry = _state["entry"] = GameAssetsSwitch()
    entry.init_entry("GameAssets", "LevelEditor.MainMenu.Tools", "GameAssets", "GameAssetsAgent", SWITCH,
                     "Your agent can then see the names of the things in the open level and a picture of it, and add art that is in your game. It is off each time Unreal starts.")
    data = entry.get_editor_property("data")
    more = data.get_editor_property("advanced")
    more.set_editor_property("user_interface_action_type", unreal.UserInterfaceActionType.TOGGLE_BUTTON)
    data.set_editor_property("advanced", more)
    entry.set_editor_property("data", data)
    entry.register_menu_entry()
    menus.refresh_all_widgets()


# Questions and answers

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
        said.append(f"{row['name']} at {', '.join(f'{v:.4g}' for v in row['at'])}" + (f", size {' x '.join(f'{v:.3g}' for v in row['size'])} cm" if "size" in row else ""))
    if len(answer["things"]) > 3:
        said.append(f"and {len(answer['things']) - 3} more")
    return "by your agent: " + "; ".join(said)


@unreal.uclass()
class GameAssetsNotice(unreal.EditorUtilityTask):
    """A message in the corner of Unreal, over whatever is open there. Python has no other way to one than a task that is done at once."""
    @unreal.ufunction(override=True)
    def get_task_title_override(self):
        return _state["notice"]  # Unreal writes "Task" before it

    @unreal.ufunction(override=True)
    def receive_begin_execution(self):
        self.finish_executing_task(True)


def tell_user(text):
    unreal.log(f"Game Assets: {text}")  # the message goes away, this stays in the Output Log
    _state["notice"] = text
    unreal.get_editor_subsystem(unreal.EditorUtilitySubsystem).register_and_execute_task(unreal.new_object(GameAssetsNotice))


def tick(_):
    if _state["busy"]:  # an import draws its progress, which brings us here again
        return
    if _state["tell"] and time.monotonic() >= _state["tell_at"]:
        tell_user(_state["tell"].pop(0))
    if not allowed() or time.monotonic() < _state["next"]:
        return
    _state["busy"] = True
    try:
        if time.monotonic() >= _state["beat"]:
            _state["beat"] = time.monotonic() + BEAT
            write("open.json", {"project": unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()), "editor": "unreal"})
        asked = min(_state["box"].glob("*.ask"), default=None)  # the oldest first
        if asked:
            taken = asked.with_suffix(".taken")
            asked.replace(taken)
            question = json.loads(taken.read_text(encoding="utf-8"))
            taken.unlink()
            try:
                if unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).is_in_play_in_editor():
                    raise No("The game is running in Unreal. Ask the user to stop it first: what changes now is lost when it stops.")
                answer = {"look": look, "add": add, "change": change}[question["do"]](question)
            except No as e:
                answer = {"error": str(e)}
            except Exception as e:
                unreal.log_error(f"Game Assets: {e!r}")
                answer = {"error": f"The panel in Unreal stopped at this: {e}"}
            write(asked.with_suffix(".answer").name, answer)
            if question.get("do") != "look" and "says" in answer:
                _state["tell"].append(in_short(answer))
            _state["tell_at"] = time.monotonic() + 0.5  # not at once: Unreal takes the time of a long import off the messages
    except OSError:  # the server had the file open just now; the next round gets it
        pass
    finally:
        _state.update(busy=False, next=time.monotonic() + 0.2)


# Looking

def actors():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def world():
    return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def ours(thing):
    return thing.actor_has_tag(OURS)


def things():
    return [a for a in actors().get_all_level_actors() if type(a).__name__ not in UNSEEN]


def whole(thing):
    """The lowest and highest corner of the space it takes up, or None. From the meshes themselves: the bounds Unreal gives a character leave room for its moves."""
    corners = []
    for part in thing.get_components_by_class(unreal.MeshComponent):
        mesh = part.get_editor_property("static_mesh") if isinstance(part, unreal.StaticMeshComponent) else part.get_skeletal_mesh_asset() if isinstance(part, unreal.SkeletalMeshComponent) else None
        if mesh:
            box, there = mesh.get_bounds(), part.get_world_transform()
            corners += [there.transform_location(box.origin + unreal.Vector(box.box_extent.x * x, box.box_extent.y * y, box.box_extent.z * z)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    if not corners:
        return None
    return unreal.Vector(*(min(getattr(c, a) for c in corners) for a in "xyz")), unreal.Vector(*(max(getattr(c, a) for c in corners) for a in "xyz"))


def stands(thing):
    """Where it is: the middle of its bottom."""
    box = whole(thing)
    return unreal.Vector((box[0].x + box[1].x) / 2, (box[0].y + box[1].y) / 2, box[0].z) if box else thing.get_actor_location()


def slot_of(a):
    return next((str(t)[len(SLOT):] for t in a.tags if str(t).startswith(SLOT)), "")


def rows(found):
    out = []
    for a in found:
        turn = a.get_actor_rotation()
        row = {"name": a.get_actor_label(), "what": "model" if ours(a) and isinstance(a, (unreal.StaticMeshActor, unreal.SkeletalMeshActor)) else type(a).__name__,
               "at": list(stands(a).to_tuple()), "turn": [turn.roll, turn.pitch, turn.yaw], "scale": a.get_actor_scale3d().x}
        if box := whole(a):
            row["size"] = list((box[1] - box[0]).to_tuple())
        if slot := slot_of(a):
            row["slot"] = slot
        out.append(row)
    return out


def named(name):
    found = [a for a in things() if a.get_actor_label() == name]
    if not found:
        raise No(f"There is no {name} in the level. scene_look lists the names.")
    if len(found) > 1:  # Unreal allows it
        raise No(f"{len(found)} things in the level are called {name}. Ask the user to give them names of their own. Nothing was changed.")
    return found[0]


def look(question):
    found = things()
    wanted = [a for a in found if not question["find"] or any(word in a.get_actor_label().lower() for word in question["find"])]
    path = world().get_path_name().partition(".")[0]
    answer = {"scene": "not saved yet" if path.startswith("/Temp/") else path, "count": len(wanted), "things": rows(wanted[:MOST]),
              "space": "3D, in centimetres, z is up, a model's front is usually +y. A turn is roll, pitch, yaw."}
    answer["slots"] = collections.Counter(filter(None, map(slot_of, wanted)))  # also of what no longer fits in things
    if question["picture"]:
        around = named(question["around"]) if question["around"] else None
        picture = f"picture-{time.time_ns()}.png"
        if shoot([around] if around else found, picture, 2.5 if around else 1):
            answer["picture"] = str(_state["box"] / picture)
    return answer


def sunlight():
    """The way the sun shines."""
    sun = next((a for a in actors().get_all_level_actors() if isinstance(a, unreal.DirectionalLight)), None)
    return sun.get_actor_forward_vector() if sun else unreal.Vector(0, -1, 0)


def shoot(shown, name, room):
    """A picture from the sunny side, a little above. The user's view and selection stay as they are."""
    boxes = [box for a in shown if not a.is_hidden_ed() and (box := whole(a)) and max((box[1] - box[0]).to_tuple()) < FAR]
    if not boxes:  # an empty level: where the player starts
        start = next((a.get_actor_location() for a in shown if isinstance(a, unreal.PlayerStart)), unreal.Vector(0, 0, 0))
        boxes = [(start - unreal.Vector(300, 300, 100), start + unreal.Vector(300, 300, 100))]
    low, high = (unreal.Vector(*(pick(getattr(b[n], a) for b in boxes) for a in "xyz")) for n, pick in enumerate((min, max)))
    middle, far = (low + high) * 0.5, max((high - low).length() / 2, 10) * room
    light = sunlight()
    side = math.atan2(-light.y, -light.x) + math.radians(30) if math.hypot(light.x, light.y) > 0.01 else math.radians(60)  # a bit beside the sun, so there are shadows to see
    way = unreal.Vector(math.cos(side), math.sin(side), 0.5).normal()
    eye = middle + way * (far / math.sin(math.radians(22.5)))
    picked, tool = actors().get_selected_level_actors(), unreal.RenderingLibrary
    canvas = tool.create_render_target2d(world(), WIDTH, HEIGHT, unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB)
    with unreal.ScopedEditorTransaction("Game Assets: picture") as unseen:
        camera = actors().spawn_actor_from_class(unreal.SceneCapture2D, eye, unreal.MathLibrary.find_look_at_rotation(eye, middle), transient=True)
        try:
            lens = camera.capture_component2d
            for key, value in (("texture_target", canvas), ("capture_source", unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR), ("capture_every_frame", False), ("capture_on_movement", False),
                               ("fov_angle", 2 * math.degrees(math.atan(math.tan(math.radians(22.5)) * WIDTH / HEIGHT)))):
                lens.set_editor_property(key, value)
            for _ in range(4):  # the eye gets used to the light
                lens.capture_scene()
            tool.export_render_target(world(), canvas, str(_state["box"]), name)
        finally:
            actors().destroy_actor(camera)
            tool.release_render_target2d(canvas)
            actors().set_selected_level_actors(picked)
        unseen.cancel()  # or the user has to press undo for a camera that is long gone
    return (_state["box"] / name).exists()


# Art as Unreal's own assets

def home(art):
    """The folder in the content browser for a slot, beside its files."""
    content = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())).resolve()
    first = (Path(art["root"]) / art["files"][0]).resolve()
    name = art["slot"].rpartition("/")[2]
    folder = first.parent if first.parent.name == name else first.parent / name
    return "/Game/" + (folder.relative_to(content).as_posix() if folder.is_relative_to(content) else f"GameAssets/{art['slot']}")


def nature(file):
    """Whether a model has bones, and whether it is animated."""
    data = file.read_bytes()
    if file.suffix.lower() not in (".glb", ".gltf"):
        return b"Deformer" in data, b"AnimationCurve" in data  # what an fbx calls them
    try:
        scene = json.loads(data[20:20 + struct.unpack("<I", data[12:16])[0]] if data[:4] == b"glTF" else data)
        return bool(scene.get("skins")), bool(scene.get("animations"))
    except (ValueError, AttributeError, struct.error):
        raise No(f"{file.name} is broken. asset_restore fetches it again. Nothing was added.") from None


def assets(folder, *kinds):
    library = unreal.EditorAssetLibrary
    found = [library.load_asset(p) for p in library.list_assets(folder)] if library.does_directory_exist(folder) else []
    return [a for kind in kinds for a in found if isinstance(a, kind)]


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def records():
    """What was imported by this tool: {folder: what it was made from, the asset that is used, and the files as they were saved}. In the game's folder, so it goes with the game."""
    path = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())) / "game-assets-unreal.json"
    return path, json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def on_disk(package):
    return Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())) / (package.removeprefix("/Game/") + ".uasset")


def packages(folder):
    library = unreal.EditorAssetLibrary
    return {p.partition(".")[0] for p in library.list_assets(folder)} if library.does_directory_exist(folder) else set()


def untouched(folder, made):
    """Refuses when something in the folder isn't this tool's, or was changed since."""
    unsaved = {p.get_name() for p in unreal.EditorLoadingAndSavingUtils.get_dirty_content_packages()}
    for package in sorted(packages(folder)):
        if package not in made:
            raise No(f"{package} was not made by this tool, and the art would go in its folder. Ask the user to move it, or place the art in a slot of another name. Nothing was changed.")
        if package in unsaved or on_disk(package).exists() and digest(on_disk(package)) != made[package]:
            raise No(f"{package} was changed in Unreal since this tool made it, and new art would replace it. Ask the user to move or delete it. Nothing was changed.")


def bring_in(art, files, get):
    """The slot's asset. It is imported once, and again when its files are others or this tool brings them in better."""
    folder, library = home(art), unreal.EditorAssetLibrary
    print_ = hashlib.sha256("".join(map(digest, sorted(files))).encode()).hexdigest()
    path, known = records()
    old = known.get(folder)
    main = library.load_asset(old["main"]) if old and library.does_asset_exist(old["main"]) else None
    how = IMPORTS.get(art["kind"], 1)
    same = main and old["from"] == print_
    if same and old.get("how", 1) == how:
        return main
    try:
        untouched(folder, old["files"] if old else {})
    except No:
        if same:
            return main  # the user worked on it: that is worth more than a better import
        raise
    before = packages(folder)
    try:
        new = get(folder)
        if not new:
            raise No(f"Unreal could not read {art['slot']}. Its Output Log says why. Nothing was added.")
    except Exception:
        for package in packages(folder) - before:  # half an import helps nobody
            library.delete_asset(package)
        raise
    library.save_directory(folder, only_if_is_dirty=True, recursive=True)
    known[folder] = {"from": print_, "how": how, "main": new.get_path_name().partition(".")[0], "files": {p: digest(on_disk(p)) for p in sorted(packages(folder)) if on_disk(p).exists()}}
    path.write_text(json.dumps(known, indent=2) + "\n", encoding="utf-8")
    return new


def plain(file, folder, name):
    task = unreal.AssetImportTask()
    for key, value in (("filename", str(file)), ("destination_path", folder), ("destination_name", name), ("automated", True), ("replace_existing", True), ("save", False)):
        task.set_editor_property(key, value)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    path = next(iter(task.get_editor_property("imported_object_paths")), "")
    return unreal.EditorAssetLibrary.load_asset(path) if path else None


def model(art, files):
    file = next((f for end in (".glb", ".gltf", ".fbx", ".obj") for f in files if f.suffix.lower() == end), None)
    if not file:
        raise No(f"{art['slot']} is no model that Unreal reads. Place it again with format=glb and replace=true.")

    bones, animated = nature(file)

    base = art["slot"].rpartition("/")[2]

    def inside(folder):
        """New art for a still model takes the place of the old. One that moves gets a folder of its own: over another one, Unreal would keep the old bones, or make a statue of it."""
        if not (bones or animated):
            return folder
        return next(f for f in (f"{folder}/moving-{i}" for i in range(1, 10_000)) if not packages(f))

    def get(folder):
        """As one thing: what a character holds is part of it."""
        scratch = Path(tempfile.mkdtemp(prefix="game-assets-"))
        for other in files:  # an obj or gltf names the files beside it
            if other != file:
                (scratch / other.relative_to(file.parent)).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(other, scratch / other.relative_to(file.parent))
        source = scratch / (base + file.suffix.lower())  # Unreal names its asset after the file
        source.write_bytes(game_assets_held.held(file.read_bytes()))
        pipe = unreal.InterchangeGenericAssetsPipeline()
        if file.suffix.lower() in (".glb", ".gltf") and animated and not bones:  # not for one with bones: it would mix up its limbs
            pipe.get_editor_property("common_meshes_properties").set_editor_property("force_all_mesh_as_type", unreal.InterchangeForceMeshType.IFMT_SKELETAL_MESH)
        mesh = pipe.get_editor_property("mesh_pipeline")
        if hasattr(unreal, "InterchangeCombineStaticMeshesBehavior"):
            mesh.set_editor_property("combine_static_meshes_behavior", unreal.InterchangeCombineStaticMeshesBehavior.ALL)
        else:  # before 5.9
            mesh.set_editor_property("combine_static_meshes", True)
        how = unreal.ImportAssetParameters()
        for key, value in (("is_automated", True), ("replace_existing", True), ("override_pipelines", [unreal.SoftObjectPath(pipe.get_path_name())])):
            how.set_editor_property(key, value)
        try:
            made = unreal.InterchangeManager.get_interchange_manager_scripted().import_asset(inside(folder), unreal.InterchangeManager.create_source_data(str(source)), how) or []
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        mesh = next((a for kind in (unreal.SkeletalMesh, unreal.StaticMesh) for a in made if isinstance(a, kind)), None)
        if mesh and mesh.get_name() != base:  # a character is called after one of its parts, like Knight_ArmLeft
            path = f"{mesh.get_path_name().rpartition('/')[0]}/{base}"
            if not unreal.EditorAssetLibrary.does_asset_exist(path):
                unreal.EditorAssetLibrary.rename_loaded_asset(mesh, path)
        if isinstance(mesh, unreal.StaticMesh):  # as one solid shape, a door frame would be a wall
            unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem).set_convex_decomposition_collisions(mesh, *SHAPES)
        return mesh
    return bring_in(art, files, get)


def new_material(folder, name):
    path = f"{folder}/{name}"
    if material := unreal.EditorAssetLibrary.does_asset_exist(path) and unreal.EditorAssetLibrary.load_asset(path):
        unreal.MaterialEditingLibrary.delete_all_material_expressions(material)
        return material
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())


def surface(art, files):
    def get(folder):
        edit, to = unreal.MaterialEditingLibrary, unreal.MaterialProperty
        uses = {"color": (to.MP_BASE_COLOR, "RGB"), "normal": (to.MP_NORMAL, "RGB"), "roughness": (to.MP_ROUGHNESS, "R"), "metalness": (to.MP_METALLIC, "R"), "ao": (to.MP_AMBIENT_OCCLUSION, "R"),
                "emission": (to.MP_EMISSIVE_COLOR, "RGB"), "opacity": (to.MP_OPACITY_MASK, "R")}
        pictures = {}
        for file in files:
            use = file.stem if file.stem in uses else "color" if len(files) == 1 else ""
            picture = plain(file, folder, f"T_{use}") if use else None
            if isinstance(picture, unreal.Texture2D):
                pictures[use] = picture
        if "color" not in pictures:
            raise No(f"Unreal could not read the pictures of {art['slot']}. Nothing was changed.")
        material = new_material(folder, "M_" + re.sub(r"\W", "_", art["slot"].rpartition("/")[2]))
        for n, (use, picture) in enumerate(pictures.items()):
            kind = unreal.MaterialSamplerType.SAMPLERTYPE_COLOR
            if use == "normal":  # free art comes with green up, Unreal wants it down
                picture.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
                picture.set_editor_property("flip_green_channel", True)
                kind = unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL
            elif use not in ("color", "emission"):
                picture.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
                kind = unreal.MaterialSamplerType.SAMPLERTYPE_MASKS
            picture.set_editor_property("srgb", use in ("color", "emission"))
            node = edit.create_material_expression(material, unreal.MaterialExpressionTextureSample, -400, n * 280)
            node.set_editor_property("texture", picture)
            node.set_editor_property("sampler_type", kind)
            edit.connect_material_property(node, uses[use][1], uses[use][0])
        if "opacity" in pictures:
            material.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        edit.recompile_material(material)
        return material
    return bring_in(art, files, get)


def sky(art, files):
    """A material that shows the picture all around, and the picture as light."""
    file = next((f for f in files if f.suffix.lower() == ".hdr"), None)
    if not file:
        raise No(f"Unreal reads a sky only as .hdr, and {art['slot']} is {files[0].suffix}. Place one that comes as .hdr.")

    def get(folder):
        cube = plain(file, folder, "T_sky")
        if not isinstance(cube, unreal.TextureCube):
            raise No(f"Unreal could not read {art['slot']} as a sky. Nothing was changed.")
        edit, material = unreal.MaterialEditingLibrary, new_material(folder, "M_sky")
        material.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
        material.set_editor_property("two_sided", True)
        material.set_editor_property("is_sky", True)
        picture = edit.create_material_expression(material, unreal.MaterialExpressionTextureSampleParameterCube, -300, 0)
        picture.set_editor_property("texture", cube)
        picture.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
        eye = edit.create_material_expression(material, unreal.MaterialExpressionCameraVectorWS, -700, 0)
        back = edit.create_material_expression(material, unreal.MaterialExpressionMultiply, -500, 0)
        back.set_editor_property("const_b", -1)
        edit.connect_material_expressions(eye, "", back, "A")
        edit.connect_material_expressions(back, "", picture, "UVs")
        edit.connect_material_property(picture, "RGB", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        edit.recompile_material(material)
        return material
    return bring_in(art, files, get), assets(home(art), unreal.TextureCube)[0]


def old_skies(level):
    """What shows as a sky now: Unreal's own air and clouds, and balls with a sky on them."""
    def is_sky(mesh):
        return any(m and m.get_base_material() and m.get_base_material().get_editor_property("is_sky") for m in mesh.get_materials())
    return [a for a in level if isinstance(a, (unreal.SkyAtmosphere, unreal.VolumetricCloud)) or any(map(is_sky, a.get_components_by_class(unreal.StaticMeshComponent)))]


# Changing

def step(name):
    """All that is done inside is one step for undo."""
    return unreal.ScopedEditorTransaction(f"Game Assets: {name}")


def place(thing, spot):
    """Makes it stand at the spot. What the spot leaves out stays as it is."""
    there = unreal.Vector(*spot["at"]) if spot["at"] else stands(thing)
    if spot["turn"]:
        thing.set_actor_rotation(unreal.Rotator(roll=spot["turn"][0], pitch=spot["turn"][1], yaw=spot["turn"][2]), True)
    if spot["scale"]:
        thing.set_actor_scale3d(unreal.Vector(spot["scale"], spot["scale"], spot["scale"]))
    thing.set_actor_location(thing.get_actor_location() + there - stands(thing), False, True)


def check(spot):
    if spot["at"] and len(spot["at"]) != 3:
        raise No("Unreal's level is 3D: give at as [x, y, z]. Nothing was changed.")
    if spot["turn"] and len(spot["turn"]) != 3:
        raise No("Unreal's level is 3D: give turn as [x, y, z] degrees. Nothing was changed.")


def put(what, art, taken):
    """A new thing in the level, with a name nobody has."""
    zero = unreal.Vector(0, 0, 0)
    thing = actors().spawn_actor_from_class(what, zero) if isinstance(what, type) else actors().spawn_actor_from_object(what, zero)
    if not thing:
        raise No(f"Unreal could not put {art['slot']} in the level. Is the level locked?")
    base = art["slot"].rpartition("/")[2]
    name = next(n for n in (base, *(f"{base}-{i}" for i in range(2, 100_000))) if n not in taken)
    taken.add(name)
    thing.set_actor_label(name)
    thing.tags = [OURS, SLOT + art["slot"]]
    return thing


def add(question):
    art, spots = question["art"], question["spots"]
    files = [Path(art["root"]) / f for f in art["files"]]
    for spot in spots:
        check(spot)
    taken = {a.get_actor_label() for a in actors().get_all_level_actors()}
    if art["kind"] == "texture":
        return cover(art, files, [named(name) for name in question["on"]])
    if art["kind"] == "hdri":
        return surround(art, files, taken)
    if art["kind"] in ("model", "animation"):
        if not spots:
            raise No("Say in spots where it goes.")
        what = model(art, files)
    elif art["kind"] in ("audio", "voice"):
        file = next((f for end in (".wav", ".ogg", ".flac", ".mp3") for f in files if f.suffix.lower() == end), files[0])

        def get(folder):
            name = art["slot"].rpartition("/")[2]
            sound = plain(file, folder, name)
            if sound and GOES_ON.search(name):
                sound.set_editor_property("looping", True)
            return sound
        what = bring_in(art, files, get)
    else:
        raise No(f"Art of the kind {art['kind']} doesn't go in a level in Unreal by itself. Use it in a material or a widget.")
    made = []
    with step(f"add {art['slot']}"):
        followed = follow(art, what) if isinstance(what, (unreal.StaticMesh, unreal.SkeletalMesh)) else 0
        for spot in spots or [{"at": [0, 0, 0], "turn": [], "scale": 1}]:
            if isinstance(what, unreal.SoundWave):
                thing = put(unreal.AmbientSound, art, taken)
                sound = thing.audio_component
                sound.set_editor_property("sound", what)
                sound.set_editor_property("auto_activate", False)
                sound.set_editor_property("allow_spatialization", bool(spots))
            else:
                thing = put(what, art, taken)
            place(thing, spot)
            made.append(thing)
        actors().set_selected_level_actors(made)
    show_user(made)
    says, folder = "Added to the level, not saved yet", what.get_path_name().rpartition("/")[0]
    if isinstance(what, unreal.SoundWave):
        says += ". The game has to start the sound (Play on its audio component)" + (". It goes on until the game stops it" if what.get_editor_property("looping") else "")
    elif isinstance(what, unreal.SkeletalMesh) and (clips := [a.get_name() for a in assets(folder, unreal.AnimSequence)]):
        says += f". Its animations are in {folder}: {', '.join(clips[:30])}"
    if followed:
        says += f". {followed} that were there show the new art too"
    return {"says": says + ":", "things": rows(made)}


def show_user(shown):
    """Turns the user's view to these things, unless they are well in it already. It isn't a step to undo."""
    boxes = [whole(a) or (a.get_actor_location(),) * 2 for a in shown]
    low, high = (unreal.Vector(*(pick(getattr(b[n], a) for b in boxes) for a in "xyz")) for n, pick in enumerate((min, max)))
    middle, far = (low + high) * 0.5, max((high - low).length() / 2, 50)
    views = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    if not (view := views.get_level_viewport_camera_info()):
        return
    eye, turn = view
    axes = turn.get_forward_vector(), turn.get_right_vector(), turn.get_up_vector()
    corners = [[(unreal.Vector(x, y, z) - eye).dot(v) for v in axes] for x in (low.x, high.x) for y in (low.y, high.y) for z in (low.z, high.z)]
    ahead, aside, up = ((middle - eye).dot(v) for v in axes)
    editor = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    size = views.get_level_viewport_size()
    wide = math.tan(math.radians(editor.get_level_viewport_fov(editor.get_active_viewport_config_key()) or 90) / 2)  # how far aside it sees, one step ahead
    tall = wide * (size.y / size.x if size and size.x and size.y else 9 / 16)
    if ahead * wide < far * 40 and abs(aside) < ahead * wide * 0.6 and abs(up) < ahead * tall * 0.6 and all(ahead > 0 and abs(aside) < ahead * wide * 0.9 and abs(up) < ahead * tall * 0.9 for ahead, aside, up in corners):
        return
    light, yaw = sunlight(), turn.yaw
    if axes[0].x * light.x + axes[0].y * light.y < 0:  # the user looks into the sun, and would see the dark side
        yaw = math.degrees(math.atan2(light.y, light.x)) + 30
    turn = unreal.Rotator(roll=0, pitch=max(-60, min(-15, turn.pitch)), yaw=yaw)  # from above: below the ground there is nothing to see
    views.set_level_viewport_camera_info(middle - turn.get_forward_vector() * (far * 1.7 / min(wide, tall)), turn)
    editor.editor_invalidate_viewports()  # or it is drawn only when the user comes back to it


def cover(art, files, on):
    if not on:
        raise No("Say in on which things get this surface.")
    parts = {a: a.get_components_by_class(unreal.MeshComponent) for a in on}
    if bare := next((a for a, meshes in parts.items() if not meshes), None):
        raise No(f"{bare.get_actor_label()} has no mesh, so it can't get a surface. Nothing was changed.")
    material = surface(art, files)
    with step(f"{art['slot']} on {len(on)}"):
        for a, meshes in parts.items():
            a.modify()
            for mesh in meshes:
                mesh.modify()
                for n in range(mesh.get_num_materials()):
                    mesh.set_material(n, material)
    show_user(on)
    return {"says": f"The surface {art['slot']} is on:", "things": rows(on)}


def covers(thing):
    """The surfaces somebody put on it, instead of its own."""
    part = thing.get_component_by_class(unreal.MeshComponent)
    return list(part.get_editor_property("override_materials"))


def cover_again(thing, old):
    part = thing.get_component_by_class(unreal.MeshComponent)
    if old and old[0] and all(m == old[0] for m in old):  # one surface all over
        old = [old[0]] * part.get_num_materials()
    for n, material in enumerate(old[:part.get_num_materials()]):
        if material:
            part.set_material(n, material)


def follow(art, mesh):
    """What shows this slot in the open level gets its new art, also when a still model became an animated one. -> how many"""
    count = 0
    for a in things():
        if not (ours(a) and a.actor_has_tag(SLOT + art["slot"])):
            continue
        surfaces = covers(a) if isinstance(a, (unreal.StaticMeshActor, unreal.SkeletalMeshActor)) else []
        if isinstance(a, unreal.StaticMeshActor) and isinstance(mesh, unreal.StaticMesh):
            if a.static_mesh_component.get_editor_property("static_mesh") == mesh:
                continue
            a.static_mesh_component.modify()
            a.static_mesh_component.set_static_mesh(mesh)
            cover_again(a, surfaces)
        elif isinstance(a, unreal.SkeletalMeshActor) and isinstance(mesh, unreal.SkeletalMesh):
            if a.skeletal_mesh_component.get_skeletal_mesh_asset() == mesh:
                continue
            a.skeletal_mesh_component.modify()
            a.skeletal_mesh_component.set_skinned_asset_and_update(mesh)
            cover_again(a, surfaces)
        elif isinstance(a, (unreal.StaticMeshActor, unreal.SkeletalMeshActor)):
            new = actors().spawn_actor_from_object(mesh, a.get_actor_location(), a.get_actor_rotation())
            new.set_actor_scale3d(a.get_actor_scale3d())
            new.tags = list(a.tags)
            keep = unreal.AttachmentRule.KEEP_WORLD
            for other in a.get_attached_actors():
                other.attach_to_actor(new, "", keep, keep, keep, False)
            if holder := a.get_attach_parent_actor():
                new.attach_to_actor(holder, a.get_attach_parent_socket_name(), keep, keep, keep, False)
            name = a.get_actor_label()
            actors().destroy_actor(a)
            new.set_actor_label(name)
            cover_again(new, surfaces)
        count += 1
    return count


def show(thing, yes):
    """Hides what was the sky, or brings it back. The mark on it says it was visible."""
    thing.modify()
    for part in [thing.root_component, *thing.get_components_by_class(unreal.MeshComponent)]:
        part.modify()
        part.set_editor_property("visible", yes)
    thing.tags = [t for t in thing.tags if str(t) != OLD_SKY] + ([] if yes else [OLD_SKY])


def old_sky_back():
    for a in actors().get_all_level_actors():
        if a.actor_has_tag(OLD_SKY):
            show(a, True)
        elif isinstance(a, unreal.SkyLight) and ours(a):
            actors().destroy_actor(a)
        elif was := next((str(t) for t in a.tags if str(t).startswith(LIGHT)), ""):
            kind, _, cube = was[len(LIGHT):].partition(":")
            a.modify()
            a.tags = [t for t in a.tags if str(t) != was]
            glow = a.light_component
            glow.modify()
            glow.set_editor_property("source_type", getattr(unreal.SkyLightSourceType, kind))
            glow.set_editor_property("cubemap", unreal.EditorAssetLibrary.load_asset(cube) if cube else None)
            glow.recapture_sky()


def surround(art, files, taken):
    material, cube = sky(art, files)
    ball = unreal.EditorAssetLibrary.load_asset("/Engine/BasicShapes/Sphere")
    level = actors().get_all_level_actors()
    with step(art["slot"]):
        hidden = []
        for a in old_skies(level):  # or it is drawn over the new one
            if a.actor_has_tag(SKY):
                taken.discard(a.get_actor_label())
                actors().destroy_actor(a)
            elif a.root_component.get_editor_property("visible"):
                show(a, False)
                hidden.append(a.get_actor_label())
        dome = put(ball, art, taken)
        name = dome.get_actor_label()
        dome.tags = [*dome.tags, SKY]
        dome.set_actor_scale3d(unreal.Vector(4000, 4000, 4000))  # 2 km to each side
        shape = dome.static_mesh_component
        shape.set_material(0, material)
        shape.set_collision_profile_name("NoCollision")  # only turned off, it is back as soon as the game starts, and throws everyone out of the level
        shape.set_editor_property("cast_shadow", False)
        light = next((a for a in level if isinstance(a, unreal.SkyLight)), None) or put(unreal.SkyLight, art, taken)
        glow = light.light_component
        if not ours(light) and not any(str(t).startswith(LIGHT) for t in light.tags):
            lit = glow.get_editor_property("cubemap")
            light.modify()
            light.tags = [*light.tags, f"{LIGHT}{glow.get_editor_property('source_type').name}:{lit.get_path_name() if lit else ''}"]
        glow.modify()
        glow.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP)
        glow.set_editor_property("cubemap", cube)
        glow.recapture_sky()
    gone = f" The old sky is still there, but not visible: {', '.join(hidden)}." if hidden else ""
    return {"says": f"{art['slot']} is the sky of the level and its light, as {name}, not saved yet.{gone} Take {name} out to get the old one back. The sun and fog stay as they are.", "things": []}


def change(question):
    thing = named(question["thing"])
    name = thing.get_actor_label()
    if not ours(thing):
        raise No(f"{name} wasn't added with this tool, so it is the user's to change.")
    if question["remove"]:
        if not all(map(ours, thing.get_attached_actors())):
            raise No(f"{name} holds other things of the user, so it stays.")
        with step(f"take out {name}"):
            if thing.actor_has_tag(SKY):
                old_sky_back()
            actors().destroy_actor(thing)
        return {"says": f"{name} is out of the level. Its files are still in the game.", "things": []}
    check(question)
    with step(f"move {name}"):
        thing.modify()
        place(thing, question)
    show_user([thing])
    return {"says": "Changed, not saved yet:", "things": rows([thing])}
