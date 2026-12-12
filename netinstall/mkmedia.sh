#!/usr/bin/bash
# Make the installer's boot files from its system (run in the Containerfile's
# "media" stage):
#   mkmedia.sh ROOTFS OUT VERSION
# writes to OUT:
#   vmlinuz, initrd.img       the kernel and the whole installer system (for
#                             network booting: iPXE, PXE, netboot.xyz)
#   firox-netinstall.img      a USB image: GPT, one FAT partition labelled
#                             FIROXINST with shim + GRUB (Secure Boot works),
#                             the boot menu, the kernel and initrd, and the
#                             settings file
#   SHA256SUMS
set -euo pipefail
ROOTFS="$1"; OUT="$2"; VERSION="${3:-dev}"
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "${OUT}"
STAGE="$(mktemp -d)"

# --- boot files out of the system (they aren't needed inside it) ---
mv "${ROOTFS}/vmlinuz" "${OUT}/vmlinuz"
efi="${ROOTFS}/boot/efi/EFI"
mkdir -p "${STAGE}/EFI/BOOT" "${STAGE}/EFI/fedora" "${STAGE}/images"
cp "${efi}/BOOT/BOOTX64.EFI" "${STAGE}/EFI/BOOT/BOOTX64.EFI"     # shim
cp "${efi}/fedora/grubx64.efi" "${STAGE}/EFI/BOOT/grubx64.efi"
cp "${efi}/fedora/mmx64.efi" "${STAGE}/EFI/BOOT/mmx64.efi"        # MOK manager
# GRUB reads grub.cfg next to itself; Fedora's GRUB may also look in
# EFI/fedora, so it's in both (the copy there only points to the first).
cp "${HERE}/grub.cfg" "${STAGE}/EFI/BOOT/grub.cfg"
printf 'search --no-floppy --set=root --label FIROXINST\nconfigfile /EFI/BOOT/grub.cfg\n' > "${STAGE}/EFI/fedora/grub.cfg"
rm -rf "${ROOTFS}/boot/efi" "${ROOTFS}/usr/lib/efi" "${ROOTFS}/boot/"*
echo "${VERSION}" > "${ROOTFS}/etc/firox-netinstall-version"

# --- the initramfs: the whole system ---
( cd "${ROOTFS}" && find . -mindepth 1 -path ./proc -prune -o -path ./sys -prune -o -print0 \
    | LC_ALL=C sort -z | cpio --null -o -H newc --quiet ) \
    | zstd -q -19 -T0 > "${OUT}/initrd.img"
cp "${OUT}/vmlinuz" "${OUT}/initrd.img" "${STAGE}/images/"
cp "${HERE}/firox-install.toml" "${STAGE}/firox-install.toml"
cat > "${STAGE}/README.txt" <<EOF
Firox Linux network installer ${VERSION}

Start the computer from this stick (often F12, F11, Esc or F8 at power on
opens the boot menu). The installer downloads Firox (about 3.5 GB), so the
computer needs the internet: a network cable, or Wi-Fi.

firox-install.toml (next to this file) holds the settings for the automatic
install, and Wi-Fi for both. EFI/BOOT/grub.cfg is the boot menu: its
timeout and default entry can be changed there.

After an install, its log is saved here as firox-install.log.

https://firoxlinux.com
EOF

# --- the USB image ---
# (room for the files, FAT32's own tables, and a few MB to spare for logs)
mb=$(( ( $(du -sm --apparent-size "${STAGE}" | cut -f1) * 103 / 100 ) + 16 ))
[ "${mb}" -ge 64 ] || mb=64
IMG="${OUT}/firox-netinstall.img"
rm -f "${IMG}"
truncate -s "${mb}M" "${IMG}"
sfdisk --quiet "${IMG}" <<'EOF'
label: gpt
start=2048, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="FIROXINST"
EOF
line="$(sfdisk --dump "${IMG}" | grep '^[^ ]*1 :')"
pstart="$(sed -E 's/.*start= *([0-9]+).*/\1/' <<<"${line}")"
psize="$(sed -E 's/.*size= *([0-9]+).*/\1/' <<<"${line}")"
mkfs.vfat -F 32 -n FIROXINST --offset "${pstart}" "${IMG}" $(( psize / 2 )) >/dev/null
export MTOOLS_SKIP_CHECK=1
mcopy -s -i "${IMG}@@$(( pstart * 512 ))" "${STAGE}"/* ::/
rm -rf "${STAGE}"

( cd "${OUT}" && sha256sum firox-netinstall.img vmlinuz initrd.img > SHA256SUMS )
ls -la "${OUT}"
