# Firox network installer

A small installer ISO (about 370 MB, instead of the several GB of the
Anaconda ISO) that downloads Firox (about 3 GB) while it installs. It's a tiny Fedora
system that runs entirely from memory, gets online, and puts the published
image on the disk with `bootc install to-disk`, then hands over to Firox's
first-time setup as the Anaconda ISO does.

## Using it

`firox-netinstall.iso` boots in a virtual machine, from a DVD, or written to
a USB stick (Fedora Media Writer, balenaEtcher, Rufus, or `dd`). It should
also boot from a Ventoy stick, but that hasn't been tried yet. It boots on
UEFI computers, with Secure Boot on or off, and on older BIOS computers (and
VMs set to BIOS, which is often the default). Firox installs and runs on
both. On BIOS, loading the installer takes a little longer: GRUB reads it
through the BIOS. The boot menu:

| Entry | What it does |
|---|---|
| Install Firox (asks questions) | The default, after 30 seconds. Wi-Fi if there's no cable, which edition (standard or NVIDIA, with the right one suggested), which disk, and a confirmation before erasing it |
| Install Firox automatically (no questions) | Does what `firox-install.toml` on the stick says. It only erases a disk it's sure of (with `disk = "auto"`: the only internal disk), counts down first (any key cancels), and stops and asks when anything is unclear |
| Boot from the hard disk | Leaves the installer |

Written to a USB stick, the ISO has a small FAT drive (labelled FIROXINST)
besides its read-only ISO file system, so on any computer you can edit:

- `firox-install.toml`: the automatic install's settings (edition, disk,
  countdown, what to do when done) and Wi-Fi for both paths. Every setting
  is explained in the file.
- `EFI/BOOT/grub.cfg`: the boot menu's countdown (`timeout`) and default
  entry (`default`).

After an install the log is saved there as `firox-install.log`. From a DVD, a
VM's CD drive or Ventoy, the installer reads the ISO's own read-only copy of
`firox-install.toml` (the defaults, unless you edit it before building), and
`firox.config=URL` can point the automatic install at another one. During an
install, Ctrl+Alt+F2 has a shell, and the log is `/run/firox-install.log`.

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

writes `firox-netinstall.iso`, `vmlinuz`, `initrd.img` and `SHA256SUMS` to
`output/netinstall`, with podman (or docker). It doesn't need a Firox image
built first: the installer always installs the published one.

| File | What it is |
|---|---|
| `Containerfile` | The installer system (Fedora, its kernel trimmed to what an installer needs, NetworkManager, bootc) and the stage that makes the boot files |
| `rootfs/` | Files added to the installer system: the installer and its service |
| `rootfs/usr/libexec/firox-netinstall/installer` | The installer itself (Python, with whiptail for its screens) |
| `grub.cfg` | The boot menu |
| `firox-install.toml` | The settings file put in the ISO |
| `mkmedia.sh` | Makes `vmlinuz`, `initrd.img` and the ISO from the installer system |
| `build.sh` | Runs the build |

How the ISO is laid out: an ISO 9660 file system (labelled FIROX_NETINST)
with the kernel and initrd, and a small FAT partition appended to it (labelled
FIROXINST, in the ISO's GPT) with shim, GRUB, the boot menu and the settings
file. The firmware boots from the FAT partition: as the El Torito boot image
from a DVD or a VM's CD drive, as the EFI system partition from a USB stick.
From a CD, GRUB looks for its menu in the ISO's file system, where a small
`grub.cfg` loads the one in the FAT partition. BIOS computers boot GRUB's BIOS
build from the ISO file system (`boot/grub2`) instead: as a second El Torito
boot image from a DVD, through the boot code in the ISO's MBR from a USB
stick. It loads the same boot menu from the FAT partition.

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

### Disposable install acceptance test

Build the installer from this checkout with `netinstall/build.sh`. On an x86-64
host with QEMU, guestfish, Tesseract (English), and a matching OVMF code and
variables pair, run:

```sh
python3 netinstall/test-install.py output/netinstall \
  --uefi-code /path/to/OVMF_CODE.fd --uefi-vars /path/to/OVMF_VARS.fd
```

The test attaches a new sparse 64 GiB virtual disk, downloads the standard
Firox image over the guest network, and runs the automatic installer. It checks
the installed log offline and boots the disk to verify the welcome window and
Get started button. Allow 8 GiB of guest RAM and room for the installed image.
The temporary disk and private firmware variables are removed on exit.
