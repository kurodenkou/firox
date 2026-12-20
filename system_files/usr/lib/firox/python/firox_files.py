"""File selections shared by Explorer and the desktop (GTK 3)."""
import fcntl
import hashlib
import json
import os
import tempfile
import subprocess
import urllib.parse

from gi.repository import Gdk, Gio, Gtk

GNOME = "x-special/gnome-copied-files"
URI_LIST = "text/uri-list"
KDE_CUT = "application/x-kde-cutselection"
TEXT = "text/plain;charset=utf-8"
_owner = None


def move_stamp(path):
    """Identify the moved item and changes to descendants, without following symlinks."""
    digest = hashlib.sha256()

    def visit(item, rel):
        st = os.lstat(item)
        digest.update(repr((rel, st.st_dev, st.st_ino, st.st_mode, st.st_size,
                            st.st_mtime_ns, st.st_ctime_ns)).encode("utf-8", "backslashreplace"))
        if os.path.isdir(item) and not os.path.islink(item):
            for name in sorted(os.listdir(item)):
                visit(os.path.join(item, name), os.path.join(rel, name))
    visit(path, "")
    return digest.digest()


def undo_conflict(original, moved, stamp):
    if os.path.lexists(original):
        return f"The original location is occupied: {original}"
    if not os.path.isdir(os.path.dirname(original)):
        return f"The original folder is unavailable: {os.path.dirname(original)}"
    try:
        if move_stamp(moved) == stamp:
            return ""
    except OSError as err:
        return str(err)
    return f"The moved item has changed: {moved}"


def activity_dir():
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "firox-transfers")


def register_activity(steps, title):
    """Hold a per-job lock so a crashed client's record is never reported as busy."""
    try:
        folder = activity_dir()
        os.makedirs(folder, mode=0o700, exist_ok=True)
        file = tempfile.NamedTemporaryFile(mode="w", dir=folder, prefix="job-")
        fcntl.flock(file, fcntl.LOCK_EX)
        paths = {os.path.abspath(path) for step in steps for path in step[2:4] if path}
        json.dump([title, sorted(paths)], file)
        file.flush()
        return file
    except OSError:
        return None


def drive_activities(roots):
    def touches(paths):
        return any(os.path.commonpath([root, os.path.realpath(path)]) == root
                   for root in roots for path in paths if path)

    found = []
    import glob
    for path in glob.glob(os.path.join(activity_dir(), "job-*")):
        try:
            with open(path) as file:
                try:
                    fcntl.flock(file, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    title, paths = json.load(file)
                    if touches(paths):
                        found.append(title)
        except (OSError, ValueError):
            continue
    state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    try:
        with open(os.path.join(state, "firox", "backup.json")) as file:
            backup = json.load(file)
        if backup.get("running") and touches([backup.get("destination")]):
            os.kill(backup["pid"], 0)
            found.append("Backup to " + backup["destination"])
    except (OSError, ValueError, KeyError):
        pass
    return found


def formats(uris, cut):
    lines = "\n".join(uris)
    text = "\n".join(urllib.parse.unquote(urllib.parse.urlsplit(u).path)
                     if u.startswith("file:///") else u for u in uris).encode()
    return {
        GNOME: (("cut\n" if cut else "copy\n") + lines).encode(),
        URI_LIST: ("\r\n".join(uris) + "\r\n").encode(),
        KDE_CUT: b"1" if cut else b"0",
        TEXT: text, "text/plain": text, "UTF8_STRING": text,
    }


def parse_files(raw, mime):
    if not raw:
        return None, []
    try:
        lines = raw.rstrip(b"\0").decode().splitlines()
    except UnicodeError:
        return None, []
    action = "copy"
    if mime == GNOME:
        if not lines or lines[0] not in ("copy", "cut"):
            return None, []
        action = lines.pop(0)
    uris = [s.strip() for s in lines if s.strip() and not s.startswith("#")]
    if not uris or any("://" not in u or "\0" in u or not valid_uri(u) for u in uris):
        return None, []
    return action, uris


def valid_uri(uri):
    try:
        return bool(urllib.parse.urlsplit(uri).scheme)
    except ValueError:
        return False


def clipboard_set(uris, cut):
    # PyGObject doesn't expose gtk_clipboard_set_with_data. One selection
    # owner serves every format, including requests from this same process.
    global _owner
    payloads = formats(uris, cut)
    widget = Gtk.Invisible()
    widget.realize()

    def provide(_widget, data, _info, _time):
        data.set(data.get_target(), 8, payloads[data.get_target().name()])

    widget.connect("selection-get", provide)
    if not Gtk.selection_owner_set(widget, Gdk.SELECTION_CLIPBOARD, Gdk.CURRENT_TIME):
        widget.destroy()
        return False
    Gtk.selection_add_targets(widget, Gdk.SELECTION_CLIPBOARD,
                              [Gtk.TargetEntry.new(t, 0, 0) for t in payloads])
    if _owner is not None:
        _owner.destroy()
    _owner = widget
    return True


def clipboard_get():
    clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    ok, targets = clip.wait_for_targets()
    if not ok:
        return None, []
    atoms = {t.name(): t for t in targets}

    def read(mime):
        data = clip.wait_for_contents(atoms[mime])
        return data.get_data() if data is not None else None

    for mime in (GNOME, URI_LIST):
        if mime in atoms:
            action, uris = parse_files(read(mime), mime)
            if uris:
                if mime == URI_LIST and KDE_CUT in atoms and read(KDE_CUT) == b"1":
                    action = "cut"
                return action, uris
    return None, []


def drag_targets(source=False):
    types = [URI_LIST, GNOME]
    if source:
        types.extend([TEXT, "text/plain", "UTF8_STRING"])
    return [Gtk.TargetEntry.new(t, 0, 0) for t in types]


def drag_data(data, uris):
    mime = data.get_target().name()
    data.set(data.get_target(), 8, formats(uris, False)[mime])


def dropped_files(data):
    return parse_files(data.get_data(), data.get_target().name())[1]


def enable_drops(widget):
    # DestDefaults.DROP would finish the drag as soon as bytes arrive,
    # including asking the source to delete files we already moved.
    widget.drag_dest_set(Gtk.DestDefaults.MOTION | Gtk.DestDefaults.HIGHLIGHT,
                         drag_targets(), Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
    widget.connect("drag-drop", request_files)


def request_files(widget, ctx, _x, _y, time):
    target = widget.drag_dest_find_target(ctx, None)
    if not target or ctx.get_selected_action() not in (Gdk.DragAction.COPY, Gdk.DragAction.MOVE):
        return False
    widget.drag_get_data(ctx, target, time)
    return True


def clear_cut(uris):
    # A different clipboard selection may have arrived during the move.
    if clipboard_get() != ("cut", uris):
        return False
    try:
        return subprocess.run(["wl-copy", "--clear"], timeout=3, check=False).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def unique_path(folder, name, reserved=()):
    """Avoid collisions both on disk and within one transfer batch."""
    path = os.path.join(folder, name)
    stem, ext = os.path.splitext(name)
    if os.path.isdir(path):
        stem, ext = name, ""
    n = 2
    while path in reserved or os.path.lexists(path):
        path = os.path.join(folder, f"{stem} ({n}){ext}")
        n += 1
    return path


def transfer_steps(uris, dest, move):
    """Plan the whole batch before starting any work."""
    if not dest or not os.path.isdir(dest):
        raise ValueError("This destination isn't a folder on disk.")
    real_dest = os.path.realpath(dest)
    steps = []
    reserved = set()
    for uri in dict.fromkeys(uris):
        source = Gio.File.new_for_uri(uri)
        src = source.get_path()
        name = source.get_basename()
        if not name or name in (".", "..") or "/" in name:
            raise ValueError(f"Invalid file name in {uri}")
        if src is not None:
            if move and os.path.dirname(os.path.abspath(src)) == os.path.abspath(dest):
                continue
            real_src = os.path.realpath(src)
            if not os.path.islink(src) and os.path.commonpath([real_src, real_dest]) == real_src:
                raise ValueError(f"Can't put a folder inside itself: {src}")
        target = unique_path(dest, name, reserved)
        reserved.add(target)
        if src is not None:
            command = ["mv"] if move else ["cp", "-a"]
            argv = command + ["-T", "--update=none-fail", "--", src, target]
        else:
            argv = ["gio", "move" if move else "copy", "--", uri, target]
        steps.append((f"{'Moving' if move else 'Copying'} {os.path.basename(target)}", argv, src, target))
    return steps
