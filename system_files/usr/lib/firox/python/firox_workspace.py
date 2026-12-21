"""Desktop preferences, generated labwc bindings and local-folder session restore."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "firox/desktop-session.json"
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "firox/desktop-session.json"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "firox-session-windows"
LIVE = STATE.parent / "session-windows"
BASE = Path("/etc/xdg/labwc/rc.xml")
WINDOW_ID = None
APPS = {"explorer": "org.firox.Explorer", "terminal": "org.firox.Terminal"}


def read(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        try:
            json.dump(value, f)
            f.close()
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


def preferences():
    data = read(CONFIG, {})
    return data if isinstance(data, dict) else {}


def names(config):
    result = config.get("names", [])
    if isinstance(result, list) and 1 <= len(result) <= 4 and all(isinstance(n, str) and n.strip() for n in result):
        return result
    return ["Desktop 1"]


def key_id(chord):
    *mods, key = chord.lower().split("-")
    return tuple(sorted(mods)), key


def bindings(root, count):
    keyboard = root.find("keyboard")
    if count > 1:
        for n in range(1, count + 1):
            for mods, action in (("W-C", "GoToDesktop"), ("W-C-S", "SendToDesktop")):
                node = ET.SubElement(keyboard, "keybind", key=f"{mods}-{n}")
                ET.SubElement(node, "action", name=action, to=str(n))
    return keyboard.findall("keybind")


def configure(root):
    config = preferences()
    desktops = names(config)
    node = root.find("desktops")
    node.set("number", str(len(desktops)))
    group = ET.SubElement(node, "names")
    for name in desktops:
        ET.SubElement(group, "name").text = name
    keys = bindings(root, len(desktops))
    overrides = config.get("shortcuts", {})
    used = {key_id(overrides.get(k.get("key"), k.get("key"))) for k in keys}
    for node in keys:
        old = node.get("key")
        if old in overrides:
            node.set("key", overrides[old])
            if key_id(old) not in used:
                # Suppress any inherited labwc default on the former key.
                blank = ET.SubElement(root.find("keyboard"), "keybind", key=old)
                ET.SubElement(blank, "action", name="None")
    rules = root.find("windowRules")
    if rules is None:
        rules = ET.SubElement(root, "windowRules")
    for item in saved():
        rule = ET.SubElement(rules, "windowRule", identifier=restore_id(item))
        desk = item.get("workspace")
        if desk in desktops:
            ET.SubElement(rule, "action", name="SendToDesktop", to=str(desktops.index(desk) + 1), follow="no")
        if item.get("output"):
            ET.SubElement(rule, "action", name="MoveToOutput", output=item["output"])


def saved():
    data = read(STATE, []) if preferences().get("restore") else []
    if not isinstance(data, list):
        return []
    return [i for i in data if isinstance(i, dict) and i.get("app") in APPS
            and re.fullmatch("[a-f0-9]{32}", str(i.get("id", ""))) and isinstance(i.get("paths"), list)]


def restore_id(item):
    return APPS[item["app"]] + ".w" + item["id"]


def checkpoint():
    items = []
    if preferences().get("restore"):
        for path in sorted(LIVE.glob("*.window")):
            item = read(path, {})
            if item and item.get("paths"):
                item.update(read(path.with_suffix(".placement"), {}))
                items.append(item)
    write(STATE, items)
    write(LIVE / "checkpoint", True)


def begin():
    # A normal Firox logout captures a checkpoint before closing applications.
    # On an unplanned shutdown use the last live records instead.
    if LIVE.is_dir() and not (LIVE / "checkpoint").exists():
        checkpoint()
    for pattern in ("*.window", "*.placement"):
        for path in LIVE.glob(pattern):
            path.unlink(missing_ok=True)
    (LIVE / "checkpoint").unlink(missing_ok=True)
    LIVE.mkdir(parents=True, exist_ok=True, mode=0o700)


def restore():
    for item in saved():
        paths = [p for p in item["paths"] if isinstance(p, str) and os.path.isabs(p) and os.path.isdir(p)]
        if paths:
            subprocess.Popen(["firox-" + item["app"], "--restore-folders", *paths],
                             env=dict(os.environ, FIROX_RESTORE_ID=item["id"]), start_new_session=True)


def app_id(base):
    global WINDOW_ID
    token = os.environ.pop("FIROX_RESTORE_ID", "")
    if not re.fullmatch("[a-f0-9]{32}", token):
        if not preferences().get("restore"):
            return base
        token = uuid.uuid4().hex
    WINDOW_ID = token
    return base + ".w" + token


def window_identity(app_id):
    for app, base in APPS.items():
        if app_id.startswith(base + ".w"):
            token = app_id[len(base) + 2:]
            if re.fullmatch("[a-f0-9]{32}", token):
                return "firox-" + app, token
    return app_id, None


def track(window, app, folders):
    from gi.repository import GLib
    token = WINDOW_ID or uuid.uuid4().hex
    path = LIVE / (token + ".window")
    item = next((i.copy() for i in saved() if i["id"] == token), {})
    item.update(id=token, app=app)
    last = None

    def update(*_):
        nonlocal last
        if not preferences().get("restore"):
            path.unlink(missing_ok=True)
            last = None
            return True
        item["paths"] = [p for p in folders() if p and os.path.isabs(p)]
        if window.is_active():
            # Also cover windows already open when restore was first enabled.
            focus = read(RUNTIME / "focus.json", {})
            if focus.get("title") == window.get_title():
                item.update(workspace=focus.get("workspace"), output=focus.get("output"))
        if item != last:
            write(path, item)
            last = item.copy()
        return True

    update()
    timer = GLib.timeout_add_seconds(1, update)
    def closed(*_):
        GLib.source_remove(timer)
        path.unlink(missing_ok=True)
        path.with_suffix(".placement").unlink(missing_ok=True)
    window.connect("destroy", closed)
