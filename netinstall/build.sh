#!/usr/bin/bash
# Build the Firox network installer into OUT (default: output/netinstall):
#   netinstall/build.sh [OUT]
# Uses podman, or docker if there's no podman. Extra options for the build
# command can be given in NETINSTALL_BUILD_ARGS, and a build behind a
# TLS-intercepting proxy can name its CA file in NETINSTALL_CA (dnf uses it
# while building; it isn't kept).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$(realpath -m "${1:-${HERE}/../output/netinstall}")"
VERSION="$(git -C "${HERE}" describe --always --dirty 2>/dev/null || echo dev)"
VERSION="$(date -u +%Y%m%d)-${VERSION}"

if command -v podman >/dev/null; then engine=podman; else engine=docker; fi
args=(--target out --output "type=local,dest=${OUT}" --build-arg "FIROX_NETINSTALL_VERSION=${VERSION}"
      --build-context "firox=${HERE}/../system_files")
[ -n "${NETINSTALL_CA:-}" ] && args+=(--secret "id=ca,src=${NETINSTALL_CA}")
# shellcheck disable=SC2206
args+=(${NETINSTALL_BUILD_ARGS:-})

mkdir -p "${OUT}"
echo "Building the Firox network installer ${VERSION} with ${engine} into ${OUT}"
if [ "${engine}" = podman ]; then
    # podman writes the last stage's files with --output too
    podman build "${args[@]}" -f "${HERE}/Containerfile" "${HERE}"
else
    DOCKER_BUILDKIT=1 docker build "${args[@]}" -f "${HERE}/Containerfile" "${HERE}"
fi
echo
ls -la "${OUT}"
