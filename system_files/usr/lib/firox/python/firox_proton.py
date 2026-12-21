"""Per-program Proton preferences and independent copies of Wine prefixes."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def root():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "firox/proton"


def app_key(program, prefix):
    return hashlib.sha256(os.fsencode(os.path.abspath(program)) + b"\0" +
                          os.fsencode(os.path.realpath(prefix))).hexdigest()


def read(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}


def write(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        try:
            json.dump(data, tmp)
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


@contextmanager
def lock():
    root().mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root() / "profiles.lock").open("a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def reference(program, prefix):
    return root() / "apps" / (app_key(program, prefix) + ".json")


def options(prefix):
    path = Path(prefix).resolve()
    if path.parent.parent == root() / "drives" and path.name == "prefix":
        return read(path.parent / "options.json")
    return {}


def current(program, prefix):
    return read(reference(program, prefix)).get("prefix", str(prefix))


def mapped(program, source, dest):
    path = Path(program).absolute()
    try:
        return str(Path(dest) / path.relative_to(Path(source).absolute()))
    except ValueError:
        return str(path)


def protected():
    drives = {Path(ref["prefix"]) for path in (root() / "apps").glob("*.json")
              if (ref := read(path)).get("prefix")}
    for path in (root() / "drives").glob("*/pending.json"):
        try:
            os.kill(read(path)["pid"], 0)
        except (ProcessLookupError, FileNotFoundError, KeyError):
            continue
        drives.add(path.parent / "prefix")
    active = set()
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    for path in (state / "firox").glob("windows-host*.json"):
        host = read(path)
        if host.get("proton") and host.get("pid"):
            try:
                os.kill(host["pid"], 0)
            except ProcessLookupError:
                continue
            active.add(os.path.realpath(host["proton"]))
    return active | {os.path.realpath(build) for drive in drives if (build := options(drive).get("build"))}


def copy_drive(source, settings):
    source = Path(source).resolve()
    drives = root() / "drives"
    if drives.resolve().is_relative_to(source):
        raise ValueError("The source drive contains the profile storage folder.")
    drives.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lock():
        build = settings.get("build")
        if build and not (Path(build) / "proton").is_file():
            raise ValueError("The selected Proton build is no longer installed.")
        folder = Path(tempfile.mkdtemp(prefix="app-", dir=drives))
        try:
            settings = dict(settings)
            if build:
                settings["build"] = os.path.realpath(build)
            write(folder / "options.json", settings)
            write(folder / "pending.json", {"pid": os.getpid()})
        except BaseException:
            shutil.rmtree(folder)
            raise
    target = folder / "prefix"
    try:
        target.mkdir()
        if source.exists():
            subprocess.run(["cp", "-a", "--reflink=auto", "--", str(source) + "/.", str(target)], check=True)
            # Wine drive mappings and pfx sometimes use absolute self-links.
            for directory, dirs, files in os.walk(target):
                for name in dirs + files:
                    link = Path(directory, name)
                    if link.is_symlink():
                        value = Path(os.readlink(link))
                        original = source / link.relative_to(target)
                        old_target = Path(os.path.normpath(original.parent / value))
                        new_target = target / old_target.relative_to(source) if old_target.is_relative_to(source) else old_target
                        if Path(os.path.normpath(link.parent / value)) != new_target:
                            link.unlink()
                            link.symlink_to(new_target)
        return target
    except BaseException:
        shutil.rmtree(folder)
        raise


def save(program, source, expected, new):
    with lock():
        if current(program, source) != str(expected):
            raise ValueError("Another window changed this app. Reopen its settings.")
        write(reference(program, source), {"prefix": str(new), "source": str(source), "program": str(program)})
        (Path(new).parent / "pending.json").unlink(missing_ok=True)


def apply_env(env, prefix):
    env["WINEPREFIX"] = str(prefix)
    settings = options(prefix)
    if settings.get("build"):
        if not (Path(settings["build"]) / "proton").is_file():
            raise ValueError("The pinned Proton build is missing. Choose an installed build in Compatibility settings.")
        env["PROTONPATH"] = settings["build"]
    if settings.get("display"):
        env["PROTON_ENABLE_WAYLAND"] = "1" if settings["display"] == "Wayland" else "0"
    if settings.get("renderer"):
        env["PROTON_USE_WINED3D"] = "1" if settings["renderer"] == "WineD3D" else "0"
    return env


def vulkan_report(runtime):
    lines = []
    for arch, bits in (("x86_64", 64), ("i386", 32)):
        helpers = sorted(Path(runtime).glob(f"steamrt*/pressure-vessel/libexec/steam-runtime-tools-0/{arch}-linux-gnu-check-vulkan"), reverse=True)
        command = []
        if helpers:
            helper = helpers[0]
            runner = helper.parents[3] / "run"
            command = [str(runner), "--", str(helper)] if runner.is_file() else [str(helper)]
        if not command and bits == 64 and shutil.which("vulkaninfo"):
            command = ["vulkaninfo", "--summary"]
        if not command:
            lines.append(f"{bits}-bit Vulkan: unverified (probe unavailable)")
            continue
        try:
            result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=20)
            if helpers:
                devices = []
                for line in result.stdout.splitlines():
                    try:
                        info = json.loads(line).get("device-info")
                    except (ValueError, AttributeError):
                        continue
                    if info:
                        devices.append(" · ".join(str(info.get(k, "?")) for k in ("device-name", "driver-name", "driver-info")))
                detail = "\n".join(devices)
            else:
                detail = "\n".join(line.strip() for line in result.stdout.splitlines()
                                   if any(k in line for k in ("deviceName", "driverName", "driverInfo")))
            if not detail:
                detail = "probe unsuccessful: " + (result.stderr.strip()[-450:] or f"exit {result.returncode}")
        except (OSError, subprocess.TimeoutExpired) as err:
            detail = f"unverified ({err})"
        lines.append(f"{bits}-bit Vulkan: {detail}")
    return "\n".join(lines)
