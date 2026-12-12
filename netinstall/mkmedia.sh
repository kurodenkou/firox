#!/usr/bin/bash
# Make the installer's boot files from its system (run in the Containerfile's
# "media" stage):
#   mkmedia.sh ROOTFS OUT VERSION
# writes to OUT:
#   firox-netinstall.iso      the installer: boots in VMs and from a DVD, and,
#                             written to a USB stick, from that (UEFI, with
#                             Secure Boot: Fedora's signed shim and GRUB; and
#                             BIOS, with GRUB)
#   vmlinuz, initrd.img       the kernel and the whole installer system (for
#                             network booting: iPXE, PXE, netboot.xyz)
#   SHA256SUMS
#
# The ISO is a "hybrid": an ISO 9660 file system (labelled FIROX_NETINST)
# with the kernel and initrd, plus a small FAT partition appended to it
# (labelled FIROXINST) with shim, GRUB, the boot menu and the settings file.
# The firmware boots from the FAT partition: as the El Torito boot image from
# a DVD or in a VM, as the EFI system partition (in the ISO's GPT) from a USB
# stick. On a stick that partition is writable, so the settings file and the
# boot menu can be edited on any computer, and the installer saves its log
# there.
#
# BIOS computers boot GRUB's BIOS build from the ISO file system instead
# (boot/grub2): as a second El Torito boot image from a DVD, through the
# boot code in the ISO's MBR from a USB stick. Its grub.cfg loads the same
# boot menu from the FAT partition.
set -euo pipefail
ROOTFS="$1"; OUT="$2"; VERSION="${3:-dev}"
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "${OUT}"
STAGE="$(mktemp -d)"
ISO="${STAGE}/iso"; ESP="${STAGE}/esp"
mkdir -p "${ESP}/EFI/BOOT" "${ESP}/EFI/fedora" "${ISO}/images"

# --- boot files out of the system (they aren't needed inside it) ---
mv "${ROOTFS}/vmlinuz" "${OUT}/vmlinuz"
efi="${ROOTFS}/boot/efi/EFI"
cp "${efi}/BOOT/BOOTX64.EFI" "${ESP}/EFI/BOOT/BOOTX64.EFI"     # shim
cp "${efi}/fedora/grubx64.efi" "${ESP}/EFI/BOOT/grubx64.efi"
cp "${efi}/fedora/mmx64.efi" "${ESP}/EFI/BOOT/mmx64.efi"        # MOK manager
# The boot menu is EFI/BOOT/grub.cfg in the FAT partition, where it can be
# edited. GRUB reads grub.cfg next to itself when it can (from a USB stick);
# from a DVD or a VM's CD drive it looks in EFI/fedora (or EFI/BOOT) of the
# ISO's own file system instead, so those just load the menu from the FAT
# partition.
cp "${HERE}/grub.cfg" "${ESP}/EFI/BOOT/grub.cfg"
mkdir -p "${ISO}/EFI/fedora" "${ISO}/EFI/BOOT" "${ISO}/boot/grub2/i386-pc"
for f in "${ESP}/EFI/fedora/grub.cfg" "${ISO}/EFI/fedora/grub.cfg" "${ISO}/EFI/BOOT/grub.cfg" \
         "${ISO}/boot/grub2/grub.cfg"; do
    cat > "${f}" <<'GRUB'
insmod part_gpt
insmod fat
search --no-floppy --set=root --label FIROXINST
configfile /EFI/BOOT/grub.cfg
GRUB
done
# GRUB for BIOS: its modules, and the El Torito image that loads them (from
# a USB stick, the MBR's boot code loads that image too).
pc=/usr/lib/grub/i386-pc
cp "${pc}"/*.mod "${pc}"/*.lst "${ISO}/boot/grub2/i386-pc/"
grub2-mkimage -O i386-pc-eltorito -d "${pc}" -p /boot/grub2 \
    -o "${ISO}/boot/grub2/i386-pc/eltorito.img" iso9660 biosdisk part_gpt part_msdos fat
rm -rf "${ROOTFS}/boot/efi" "${ROOTFS}/usr/lib/efi" "${ROOTFS}/boot/"*
echo "${VERSION}" > "${ROOTFS}/etc/firox-netinstall-version"

# --- the initramfs: the whole system ---
( cd "${ROOTFS}" && find . -mindepth 1 -path ./proc -prune -o -path ./sys -prune -o -print0 \
    | LC_ALL=C sort -z | cpio --null -o -H newc --quiet ) \
    | zstd -q -19 -T0 > "${OUT}/initrd.img"
cp "${OUT}/vmlinuz" "${OUT}/initrd.img" "${ISO}/images/"

# The settings file and a README on both: the FAT partition's copy is the
# one that can be edited (on a USB stick); the ISO's is read when there's no
# FAT partition to read (a DVD, a VM's CD drive, Ventoy).
cat > "${STAGE}/README.txt" <<README
Firox Linux network installer ${VERSION}

Start the computer from this stick or disc (often F12, F11, Esc or F8 at
power on opens the boot menu). The installer downloads Firox (about 3 GB),
so the computer needs the internet: a network cable, or Wi-Fi.

firox-install.toml holds the settings for the automatic install, and Wi-Fi
for both. EFI/BOOT/grub.cfg is the boot menu: its timeout and default entry
can be changed there. On a USB stick both are in its small FIROXINST drive,
which can be edited on any computer, and the installer saves its log there
(firox-install.log).

https://firoxlinux.com
README
for d in "${ESP}" "${ISO}"; do
    cp "${HERE}/firox-install.toml" "${STAGE}/README.txt" "${d}/"
done

# --- the FAT partition: its files, with a few MB to spare for logs ---
kb=$(( $(du -sk --apparent-size "${ESP}" | cut -f1) + 8192 ))
[ "${kb}" -ge 16384 ] || kb=16384
mkfs.vfat -C -n FIROXINST "${STAGE}/esp.img" "${kb}" >/dev/null
export MTOOLS_SKIP_CHECK=1
mcopy -s -i "${STAGE}/esp.img" "${ESP}"/* ::/

# --- the ISO ---
rm -f "${OUT}/firox-netinstall.iso"
xorriso -as mkisofs -quiet -o "${OUT}/firox-netinstall.iso" \
    -V FIROX_NETINST -iso-level 3 -r -J -joliet-long \
    -append_partition 2 C12A7328-F81F-11D2-BA4B-00A0C93EC93B "${STAGE}/esp.img" \
    -appended_part_as_gpt \
    --grub2-mbr "${pc}/boot_hybrid.img" --mbr-force-bootable \
    -c boot/boot.cat \
    -b boot/grub2/i386-pc/eltorito.img -no-emul-boot -boot-load-size 4 \
        -boot-info-table --grub2-boot-info \
    -eltorito-alt-boot \
    -e --interval:appended_partition_2:all:: -no-emul-boot \
    "${ISO}"
rm -rf "${STAGE}"

( cd "${OUT}" && sha256sum firox-netinstall.iso vmlinuz initrd.img > SHA256SUMS )
ls -la "${OUT}"
