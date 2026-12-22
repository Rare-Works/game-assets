"""API keys. An environment variable wins. Otherwise: the key that `game-assets key <site>` saved in the system's own password store
(Windows Credential Manager, macOS Keychain, or the Secret Service on Linux). Keys are never written to a file or shown."""
import getpass
import os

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
        return keyring.get_password(SERVICE, name) or ""
    except keyring.errors.KeyringError:  # no password store on this system, or it is locked
        return ""


def ask_and_save(site):
    """Runs in the user's own terminal, so the key never passes through the agent."""
    name, page = SITES[site]
    print(f"Get a free key at {page}")
    key = getpass.getpass("Paste it here (it stays hidden), or press Enter to remove the saved key: ").strip()
    try:
        if key:
            keyring.set_password(SERVICE, name, key)
            print("Saved in this computer's password store.")
        elif keyring.get_password(SERVICE, name):
            keyring.delete_password(SERVICE, name)
            print("Removed.")
        else:
            print("Nothing was saved.")
    except keyring.errors.KeyringError as e:
        raise SystemExit(f"This system's password store can't be used ({e}). Set the environment variable {name} instead.") from None
