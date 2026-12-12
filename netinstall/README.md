# Firox network installer

A small installer (a USB image of about 390 MB, instead of an ISO of
several GB) that downloads Firox (about 3 GB) while it installs. It's a tiny Fedora
system that runs entirely from memory, gets online, and puts the published
image on the disk with `bootc install to-disk`, then hands over to Firox's
first-time setup as the Anaconda ISO does.

## Using it

Write `firox-netinstall.img` to a USB stick (Fedora Media Writer, balenaEtcher,
Rufus in DD mode, or `dd`), and start the computer from it. It needs UEFI
(any computer from the last ten years or so) and works with Secure Boot on.
The boot menu:

| Entry | What it does |
|---|---|
| Install Firox (asks questions) | The default, after 30 seconds. Wi-Fi if there's no cable, which edition (standard or NVIDIA, with the right one suggested), which disk, and a confirmation before erasing it |
| Install Firox automatically (no questions) | Does what `firox-install.toml` on the stick says. It only erases a disk it's sure of (with `disk = "auto"`: the only internal disk), counts down first (any key cancels), and stops and asks when anything is unclear |
| Boot from the hard disk | Leaves the installer |

The stick is a plain FAT drive, so on any computer you can edit:

- `firox-install.toml`: the automatic install's settings (edition, disk,
  countdown, what to do when done) and Wi-Fi for both paths. Every setting
  is explained in the file.
- `EFI/BOOT/grub.cfg`: the boot menu's countdown (`timeout`) and default
  entry (`default`).

After an install the log is saved on the stick as `firox-install.log`. During
one, Ctrl+Alt+F2 has a shell, and the log is `/run/firox-install.log`.

### Network booting

`vmlinuz` and `initrd.img` are the whole installer, for iPXE, PXE or
netboot.xyz. The kernel options it understands:

- `firox.mode=interactive` or `firox.mode=auto`
- `firox.config=URL`: download the settings file from URL (there's no stick
  to read it from)
- `firox.image=IMAGE`: install this image, whatever the settings say

For example, with iPXE:

```
kernel https://example.com/firox/vmlinuz firox.mode=auto firox.config=https://example.com/firox/firox-install.toml
initrd https://example.com/firox/initrd.img
boot
```

## Building

```bash
just build-netinstall
```

writes `firox-netinstall.img`, `vmlinuz`, `initrd.img` and `SHA256SUMS` to
`output/netinstall`, with podman (or docker). It doesn't need a Firox image
built first: the installer always installs the published one.

| File | What it is |
|---|---|
| `Containerfile` | The installer system (Fedora, its kernel trimmed to what an installer needs, NetworkManager, bootc) and the stage that makes the boot files |
| `rootfs/` | Files added to the installer system: the installer and its service |
| `rootfs/usr/libexec/firox-netinstall/installer` | The installer itself (Python, with whiptail for its screens) |
| `grub.cfg` | The boot menu |
| `firox-install.toml` | The settings file put on the stick |
| `mkmedia.sh` | Makes `vmlinuz`, `initrd.img` and the USB image from the installer system |
| `build.sh` | Runs the build |

How it boots: the initramfs is the whole installer system, and its `/init` is
systemd, so it starts as a normal system that lives in memory (it needs about
2 GB of RAM). Fedora's signed shim and GRUB load Fedora's signed kernel, so
Secure Boot is fine; the initramfs isn't checked by Secure Boot.

How it installs:

```
bootc install to-disk --wipe --filesystem btrfs \
    --source-imgref docker://IMAGE --target-imgref IMAGE DISK
```

bootc pulls the image straight onto the new disk (not into memory), so the
download's size doesn't depend on the computer's RAM. Afterwards the installer
creates `/var/lib/firox/oobe` in the new system (labelled for SELinux with the
new system's own `setfiles` and policy), so the first start shows first-time
setup, and copies its log to `/var/log/firox-install.log` there.
