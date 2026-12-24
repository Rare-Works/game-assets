"""API keys. An environment variable wins. Otherwise: the key that `game-assets key <site>` saved in the system's own password store
(Windows Credential Manager, macOS Keychain, or the Secret Service on Linux). Keys are never written to a file or shown."""
import getpass
import os
import re
import shutil
import subprocess
import sys

import keyring
import keyring.errors

SITES = {"poly-pizza": ("POLY_PIZZA_API", "https://poly.pizza/settings/api"), "smithsonian": ("SMITHSONIAN_API", "https://api.data.gov/signup/"),
         "sketchfab": ("SKETCHFAB_API", "https://sketchfab.com/settings/password"), "itch": ("ITCH_API", "https://itch.io/user/settings/api-keys")}
SERVICE = "game-assets"


def get(name):
    """The key, or '' when none is set."""
    if value := os.environ.get(name, "").strip():
        return value
    try:
        key = keyring.get_password(SERVICE, name) or ""
        return key if key.isprintable() else ""  # up to 0.57 a paste that didn't arrive was saved as a control character
    except keyring.errors.KeyringError:  # no password store on this system, or it is locked
        return ""


def _clipboard():
    """What was copied last, or '' when it can't be read."""
    ways = {"win32": [["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"]], "darwin": [["pbpaste"]]}
    for way in ways.get(sys.platform, [["wl-paste", "-n"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "-b"]]):
        if shutil.which(way[0]):
            try:
                if copied := subprocess.run(way, capture_output=True, text=True, errors="replace", timeout=15).stdout.strip():
                    return copied  # nothing: wl-paste can be installed on a desktop where only xclip works
            except (OSError, subprocess.TimeoutExpired):
                pass
    return ""


def _from_clipboard():
    key = _clipboard()
    if not re.fullmatch(r"[\w.\-]{16,300}", key, re.ASCII):  # anything else copied, like a sentence or a link, is no key
        raise SystemExit("Nothing was saved: what you copied last doesn't look like a key. Copy only the key, then run this again with --clipboard at the end.")
    return key


def ask_and_save(site, clipboard=False):
    """Runs in the user's own terminal, so the key never passes through the agent."""
    name, page = SITES[site]
    print(f"Get a free key at {page}")
    if clipboard:
        key = _from_clipboard()
    else:
        key = getpass.getpass("Paste it here (it stays hidden), or press Enter to remove the saved key: ").strip()
        if key and not re.fullmatch(r"[!-~]+", key):  # some terminals hand over Ctrl+V itself, a control character, in place of what was copied
            print("The paste didn't arrive in this terminal, so this takes the key from your clipboard.")
            key = _from_clipboard()
    try:
        if key:
            keyring.set_password(SERVICE, name, key)
            print(f"Saved in this computer's password store ({len(key)} characters).")
        elif keyring.get_password(SERVICE, name):
            keyring.delete_password(SERVICE, name)
            print("Removed.")
        else:
            print("Nothing was saved.")
    except keyring.errors.KeyringError as e:
        raise SystemExit(f"This system's password store can't be used ({e}). Set the environment variable {name} instead.") from None
