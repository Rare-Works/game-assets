"""The user's own Blender, when there is one: it renders previews and turns fbx and obj models into glb."""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import CACHE, AssetError, net

SECONDS = 170


def blender():
    paths = [os.environ.get("GAME_ASSETS_BLENDER"), shutil.which("blender"),
             *sorted(Path("C:/Program Files/Blender Foundation").glob("Blender */blender.exe"), reverse=True),
             "/Applications/Blender.app/Contents/MacOS/Blender"]
    return next((str(p) for p in paths if p and Path(p).exists()), None)


def run(exe, script, jobs, folder):
    """Runs one of our scripts in Blender on a list of jobs. Returns why it failed, for the jobs that made no file."""
    job_file = Path(folder) / "jobs.json"
    job_file.write_text(json.dumps(jobs), encoding="utf-8")
    try:
        # No stdin: the MCP server's own stdin carries the protocol.
        done = subprocess.run([exe, "-b", "--factory-startup", "--python", str(Path(__file__).parent / script), "--", str(job_file)], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=SECONDS)
    except subprocess.TimeoutExpired:
        return "Blender ran out of time"
    errors = [line for line in (done.stdout + done.stderr).splitlines() if "Error" in line]
    return errors[-1][:200] if errors else "Blender made no file"


def to_glb(files, sets=None):
    """files: a model.fbx or model.obj with what belongs to it, {name: bytes}. -> the bytes of one glb, kept in the cache.
    sets: {material: {"color": file name, "normal": ..., "roughness": ..., "metalness": ...}} for a model that doesn't name its pictures itself."""
    sets = {name.lower(): maps for name, maps in (sets or {}).items()}
    key = hashlib.sha256(json.dumps(sets, sort_keys=True).encode())
    for name in sorted(files):
        key.update(f"{name}\0{len(files[name])}\0".encode() + files[name])
    made = CACHE / "converted" / f"{key.hexdigest()}.glb"
    if not made.exists():
        exe = blender()
        if not exe:
            raise AssetError("Turning it into glb needs Blender (free, blender.org), and none was found on this computer.")
        made.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            for name, data in files.items():
                if Path(name).name != name:  # names come from the pack
                    raise AssetError(f"Refused a file name that leads out of its folder: {name}")
                net.write_atomic(folder / name, data)
            out = folder / "converted.glb"
            why = run(exe, "blender_convert.py", [{"model": str(folder / next(n for n in files if n.startswith("model."))), "out": str(out),
                                                      "sets": {name: {m: str(folder / f) for m, f in maps.items()} for name, maps in sets.items()}}], folder)
            if not out.exists():
                raise AssetError(f"Blender could not turn it into glb: {why}.")
            net.write_atomic(made, out.read_bytes())
    net.used(made)
    return made.read_bytes()
