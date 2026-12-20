#!/usr/bin/python3
"""Boot the installer and verify the installed desktop using a disposable QEMU disk."""
import argparse
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time


def check_log(disk):
    def guestfish(*commands):
        return subprocess.check_output(["guestfish", "--ro", "-a", disk, "run", ":", *commands],
                                       text=True).strip()

    for part in guestfish("list-partitions").splitlines():
        if guestfish("vfs-type", part) != "btrfs":
            continue
        paths = guestfish("mount-ro", part, "/", ":", "glob-expand",
                          "/ostree/deploy/*/var/log/firox-install.log").splitlines()
        for path in paths:
            if path and "bootc install to-disk" in guestfish("mount-ro", part, "/", ":", "cat", path):
                return
    raise AssertionError("Installed root has no populated Firox install log")


def check_welcome(qemu, work):
    monitor = work / "monitor"
    with subprocess.Popen(qemu + ["-qmp", f"unix:{monitor},server=on,wait=off"]) as vm:
        try:
            deadline = time.monotonic() + 300
            while not monitor.exists() and vm.poll() is None and time.monotonic() < deadline:
                time.sleep(0.1)
            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(20)
                sock.connect(str(monitor))
                with sock.makefile("rwb", buffering=0) as stream:
                    def command(name, **args):
                        stream.write(json.dumps({"execute": name, "arguments": args}).encode() + b"\n")
                        while True:
                            reply = json.loads(stream.readline())
                            if "error" in reply:
                                raise RuntimeError(reply["error"])
                            if "return" in reply:
                                return

                    json.loads(stream.readline())  # greeting
                    command("qmp_capabilities")
                    picture = str(work / "desktop.ppm")
                    while vm.poll() is None and time.monotonic() < deadline:
                        command("screendump", filename=picture)
                        words = subprocess.check_output(["tesseract", picture, "stdout"], text=True,
                                                        stderr=subprocess.DEVNULL)
                        text = " ".join(words.lower().split())
                        if "welcome to firox linux" in text and "get started" in text:
                            return
                        time.sleep(3)
            raise AssertionError("Installed disk did not reach the first-time setup window")
        finally:
            vm.terminate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path, help="directory produced by netinstall/build.sh")
    parser.add_argument("--uefi-code", required=True, type=Path)
    parser.add_argument("--uefi-vars", required=True, type=Path)
    args = parser.parse_args()
    for tool in ("qemu-system-x86_64", "qemu-img", "guestfish", "tesseract"):
        if not shutil.which(tool):
            parser.error(f"missing {tool}")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        disk = work / "target.qcow2"
        nvram = work / "vars.fd"
        shutil.copyfile(args.uefi_vars, nvram)
        subprocess.run(["qemu-img", "create", "-f", "qcow2", disk, "64G"], check=True)
        qemu = ["qemu-system-x86_64", "-machine", "q35,accel=kvm:tcg", "-smp", "4", "-m", "8192",
                "-drive", f"if=pflash,format=raw,readonly=on,file={args.uefi_code}",
                "-drive", f"if=pflash,format=raw,file={nvram}",
                "-drive", f"if=virtio,format=qcow2,file={disk}", "-nic", "user,model=virtio-net-pci",
                "-display", "none", "-vga", "virtio", "-serial", f"file:{work / 'serial.log'}"]
        subprocess.run(qemu + ["-no-reboot", "-kernel", args.media / "vmlinuz",
                               "-initrd", args.media / "initrd.img", "-append", "firox.mode=auto"],
                       timeout=3600, check=True)
        check_log(disk)
        check_welcome(qemu, work)
        print("Installed disk booted to first-time setup and contains the installer log.")


if __name__ == "__main__":
    main()
