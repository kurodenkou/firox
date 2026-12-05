# Firox Linux recipes (`ujust --choose`, or e.g. `ujust setup-waydroid`)

# Set up Waydroid for Android apps. TYPE is "vanilla" (no Google) or "gapps"
[group('Firox Linux')]
setup-waydroid TYPE="vanilla":
    #!/usr/bin/bash
    set -euo pipefail
    case "{{ TYPE }}" in
        vanilla) SYS=VANILLA ;;
        gapps)   SYS=GAPPS ;;
        *) echo "TYPE must be 'vanilla' or 'gapps'"; exit 1 ;;
    esac
    echo "Downloading the Android image (${SYS}). This is several hundred MB..."
    sudo waydroid init -s "${SYS}" -f \
        -c https://ota.waydro.id/system \
        -v https://ota.waydro.id/vendor
    if command -v firewall-cmd >/dev/null && sudo firewall-cmd --state >/dev/null 2>&1; then
        # Let the Android container reach the network
        sudo firewall-cmd --zone=trusted --add-interface=waydroid0 --permanent
        sudo firewall-cmd --zone=trusted --add-port=53/udp --add-port=67/udp --permanent
        sudo firewall-cmd --reload
    fi
    if [ -e /proc/driver/nvidia/version ]; then
        # Waydroid's GPU acceleration doesn't work with NVIDIA's driver:
        # use software rendering instead
        echo "NVIDIA driver detected: using software rendering for Android."
        printf 'ro.hardware.gralloc=default\nro.hardware.egl=swiftshader\n' \
            | sudo tee -a /var/lib/waydroid/waydroid_base.prop >/dev/null
    fi
    sudo systemctl restart waydroid-container.service
    echo
    echo "Waydroid is ready. Open Start -> Android Apps."
    if [ "${SYS}" = GAPPS ]; then
        echo "To use the Play Store, register this device: ujust waydroid-google-id"
    fi
    read -rp "Press Enter to close" _

# Print the Android ID needed to certify a GAPPS Waydroid install with Google
[group('Firox Linux')]
waydroid-google-id:
    #!/usr/bin/bash
    set -euo pipefail
    echo "Starting Waydroid session (if needed)..."
    waydroid session start >/dev/null 2>&1 & sleep 10
    sudo waydroid shell -- sh -c "sqlite3 /data/data/*/*/gservices.db \"select * from main where name='android_id';\"" \
        | awk -F'|' '{print "Android ID: " $2}'
    echo "Paste the number at https://www.google.com/android/uncertified then restart Waydroid."

# Remove Waydroid's Android image and all its data
[group('Firox Linux')]
reset-waydroid:
    #!/usr/bin/bash
    set -euo pipefail
    read -rp "This deletes all Android apps and data. Continue? [y/N] " ans
    [[ "${ans,,}" == y* ]] || exit 0
    waydroid session stop 2>/dev/null || true
    sudo systemctl stop waydroid-container.service
    sudo rm -rf /var/lib/waydroid ~/.local/share/waydroid
    rm -f ~/.local/share/applications/waydroid.*.desktop
    sudo systemctl start waydroid-container.service
    echo "Waydroid reset. Run 'ujust setup-waydroid' to set it up again."

# Download (or update) the Firefox runtime used by web apps
[group('Firox Linux')]
install-webapp-runtime:
    firefoxpwa runtime install

# Install the Bazaar app store (Flathub), opened from Start > Bazaar
[group('Firox Linux')]
install-app-store:
    #!/usr/bin/bash
    set -euo pipefail
    flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
    flatpak install -y --user flathub io.github.kolunmi.Bazaar
    echo "Installed. Open Start -> Bazaar."
    read -rp "Press Enter to close" _

# Firox Stream (built in, GStreamer) streams this computer's screen and
# sound to another Firox computer, which sends its keyboard and mouse back.
# The Start menu's Firox Stream does the same; this is for a terminal.
# Let other computers stream this one: ujust stream on|off|status|kick|unpair
# Web browsers too (phones, tablets, any computer): ujust stream web-on|web-off
[group('Firox Linux')]
stream ACTION="status":
    #!/usr/bin/bash
    set -euo pipefail
    case "{{ ACTION }}" in
        on|off|status|kick|unpair) firox-stream "{{ ACTION }}" ;;
        web-on) firox-stream web on ;;
        web-off) firox-stream web off ;;
        *) echo "Usage: ujust stream on|off|status|kick|unpair|web-on|web-off"; exit 2 ;;
    esac

# Firox Explorer is now Firox's file manager. This tidies up after the
# preview (`ujust install-explorer` used to add it as an add-on): it removes
# the old "Firox Explorer (preview)" Start menu entry and makes folders open
# in Firox Explorer again if you had chosen otherwise.
# Make Firox Explorer open folders again (and tidy up after the preview add-on)
[group('Firox Linux')]
install-explorer:
    #!/usr/bin/bash
    set -euo pipefail
    apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    if grep -qs 'Firox Explorer (preview)' "$apps/firox-explorer.desktop"; then
        rm -f "$apps/firox-explorer.desktop"
        update-desktop-database "$apps" 2>/dev/null || true
        echo "Removed the old preview Start menu entry."
    fi
    xdg-mime default firox-explorer.desktop inode/directory
    echo "Firox Explorer opens folders. It's in the Start menu as Firox Explorer."

# Throw away your desktop customisations and go back to the Firox Linux defaults
[group('Firox Linux')]
reset-desktop:
    #!/usr/bin/bash
    set -euo pipefail
    for d in labwc waybar mako fuzzel pcmanfm-qt/firox; do
        if [ -e ~/.config/$d ]; then
            mv ~/.config/$d ~/.config/$d.bak-$(date +%s)
            echo "Backed up ~/.config/$d"
        fi
    done
    echo "Done. Log off and back on to apply."

# Copy the default desktop config into ~/.config so you can edit it
[group('Firox Linux')]
customize-desktop:
    #!/usr/bin/bash
    set -euo pipefail
    for d in labwc; do
        if [ -e ~/.config/$d ]; then echo "~/.config/$d already exists, skipping"; continue; fi
        cp -r /etc/xdg/$d ~/.config/$d
        echo "Copied /etc/xdg/$d -> ~/.config/$d"
    done
    echo "Taskbar: add your own CSS rules to ~/.config/firox/panel.css (applied straight away)."
    echo "To use waybar instead, copy /etc/xdg/waybar to ~/.config/waybar and log off and back on."

# Switch the desktop look: "classic" (blue/green) or "modern" (grey, translucent)
[group('Firox Linux')]
theme NAME="":
    #!/usr/bin/bash
    if [ -z "{{ NAME }}" ]; then
        echo "Current theme: $(firox-theme)"
        echo "Available: $(firox-theme list | paste -sd ' ')"
        echo "Usage: ujust theme modern"
    else
        firox-theme set "{{ NAME }}"
    fi

# Light or dark apps, independent of the Classic/Modern look
# (auto = dark with Modern, light with Classic)
[group('Firox Linux')]
dark-mode MODE="":
    #!/usr/bin/bash
    case "{{ MODE }}" in
        "") echo "Apps: $(firox-theme apps)"; echo "Usage: ujust dark-mode on|off|auto" ;;
        on|dark) firox-theme apps dark ;;
        off|light) firox-theme apps light ;;
        auto) firox-theme apps auto ;;
        *) echo "Usage: ujust dark-mode on|off|auto" >&2; exit 2 ;;
    esac

# Monitor power saving and sleep timers (minutes, 0 = never), e.g.
#   ujust power-saving MONITOR_AC=10 SLEEP_BATTERY=20
# Same as Settings > Power Options
[group('Firox Linux')]
power-saving *SETTINGS:
    #!/usr/bin/bash
    if [ -z "{{ SETTINGS }}" ]; then
        firox-power
        echo "Usage: ujust power-saving KEY=MINUTES... (0 = never; ujust power-saving reset)"
    elif [ "{{ SETTINGS }}" = reset ]; then
        firox-power reset && firox-power
    else
        firox-power set {{ SETTINGS }} && firox-power
    fi

# Screen saver after idle: list them, or pick one ("none" = off) and the wait
#   ujust screensaver aquarium 5
# Same as Settings > Screen Saver
[group('Firox Linux')]
screensaver ID="" MINUTES="":
    #!/usr/bin/bash
    if [ -z "{{ ID }}" ]; then
        firox-screensaver
        echo "Available: none $(firox-screensaver list | cut -f1 | paste -sd ' ')"
        echo "Usage: ujust screensaver ID [MINUTES]   (preview: firox-screensaver preview ID)"
    else
        firox-screensaver set "{{ ID }}" {{ MINUTES }}
    fi

# Fix silent/crackling Realtek onboard audio with hello2himel/linux-audio-fix.
# Runs a pinned, checksum-verified copy; extra flags go to the script
# (e.g. --dry-run, --list-chips, --restore, --uninstall).
[group('Firox Linux')]
fix-realtek-audio *ARGS:
    #!/usr/bin/bash
    set -euo pipefail
    # Pinned to the version reviewed for Firox Linux. To update: change both
    # lines after reading the new script.
    COMMIT=4742f0b8153e863c3b800dd53b3fa255e89fed13
    SHA256=a378fb4e73d095a0da5a77305c00daf6934b8b31ff352f0729f28f6b94b1b0d7
    URL="https://raw.githubusercontent.com/hello2himel/linux-audio-fix/${COMMIT}/AudioFix.sh"
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    echo "Downloading AudioFix (github.com/hello2himel/linux-audio-fix @ ${COMMIT:0:7})..."
    curl -fsSL "$URL" -o "$tmp/AudioFix.sh"
    if ! echo "${SHA256}  $tmp/AudioFix.sh" | sha256sum -c --quiet; then
        echo "Checksum mismatch: the downloaded script is not the reviewed version. Not running it." >&2
        exit 1
    fi
    args=({{ ARGS }})
    # On Firox Linux, keep the fix by replaying the chip commands at boot.
    # The script's default "modprobe" mode would force the legacy Intel
    # driver (dsp_driver=1, can break audio on newer laptops) and try to
    # rebuild the initramfs, which doesn't apply to image-based systems.
    case " ${args[*]:-} " in
        *" --persist-mode"*|*" --restore"*|*" --uninstall"*|*" --list-chips"*|*" --list "*|*" --no-persist "*) ;;
        *) args+=(--persist-mode systemd) ;;
    esac
    bash "$tmp/AudioFix.sh" "${args[@]}"
    echo
    echo "Firox Linux: ignore the /tmp path above. To undo later, use:"
    echo "  ujust fix-realtek-audio --restore     (put mixer settings back)"
    echo "  ujust fix-realtek-audio --uninstall   (stop re-applying at boot)"

# Switch to the Firox image with NVIDIA drivers (GTX 16xx / RTX 20xx and newer)
[group('Firox Linux')]
install-nvidia:
    #!/usr/bin/bash
    set -uo pipefail
    gpus="$(lspci -nn 2>/dev/null)"
    if ! grep -Eiq '(VGA compatible|3D|Display) controller.*NVIDIA' <<<"${gpus}"; then
        echo "No NVIDIA graphics card found, nothing to do."
        exit 1
    fi
    # Same check as Universal Blue: GK/GM/GP/GV chips (Kepler..Volta,
    # GTX 10-series and older) aren't supported by the open driver
    nv="$(grep -Ei '(VGA compatible|3D|Display) controller.*NVIDIA' <<<"${gpus}")"
    if ! grep -Pqv 'G(K|M|P|V)\d{3}' <<<"${nv}"; then
        echo "This NVIDIA card is older than the GTX 16 / RTX 20 series:"
        echo "  ${nv}"
        echo "Firox's NVIDIA image uses NVIDIA's open driver, which doesn't support it."
        exit 1
    fi
    if ! status="$(sudo bootc status --format json)"; then
        echo "Couldn't read the system status (bootc status)."
        exit 1
    fi
    # What updates follow (the spec), and what's running now
    current="$(jq -r '.spec.image.image // .status.booted.image.image.image // empty' <<<"${status}")"
    booted="$(jq -r '.status.booted.image.image.image // empty' <<<"${status}")"
    if [ -z "${current}" ]; then
        echo "Couldn't tell which Firox image this computer uses. bootc status says:"
        sudo bootc status
        exit 1
    fi
    case "${current}" in
        *-nvidia-open:*|*-nvidia-open)
            if [ "${booted}" != "${current}" ]; then
                echo "The switch to ${current} is already done: restart to use it."
            else
                echo "Already on the NVIDIA image (${current})."
            fi
            exit 0 ;;
    esac
    repo="${current%:*}"; tag="${current##*:}"
    [ "${repo}" = "${current}" ] && tag=latest
    target="${repo}-nvidia-open:${tag}"
    echo "This switches Firox to ${target},"
    echo "which includes NVIDIA's driver. Your files and settings are kept."
    echo "Android apps (Waydroid) will use software rendering on NVIDIA."
    read -rp "Continue? [y/N] " ans
    [[ "${ans,,}" == y* ]] || exit 0
    if ! sudo bootc switch "${target}"; then
        echo
        echo "The switch failed (see above). Check the internet connection and try again."
        exit 1
    fi
    echo
    if mokutil --sb-state 2>/dev/null | grep -q enabled; then
        echo "Secure Boot is on. Before restarting, run:  ujust enroll-secure-boot-key"
        echo "then pick 'Enroll MOK' in the blue screen at the next boot (password: universalblue)."
    fi
    echo "Restart to start using the NVIDIA driver:  systemctl reboot"

# Switch back from the NVIDIA image to the standard Firox image
[group('Firox Linux')]
remove-nvidia:
    #!/usr/bin/bash
    set -uo pipefail
    status="$(sudo bootc status --format json)" || exit 1
    current="$(jq -r '.spec.image.image // .status.booted.image.image.image // empty' <<<"${status}")"
    case "${current}" in
        *-nvidia-open:*) target="${current/-nvidia-open:/:}" ;;
        *) echo "Not on the NVIDIA image (${current}), nothing to do."; exit 0 ;;
    esac
    read -rp "Switch to ${target}? [y/N] " ans
    [[ "${ans,,}" == y* ]] || exit 0
    sudo bootc switch "${target}" || exit 1
    echo "Restart to finish:  systemctl reboot"

# Darling (darlinghq.org) runs macOS programs on Linux. Firox's Darling
# (github.com/kurodenkou/firox-darling-clean) adds ARM64 support: apps made
# only for Apple Silicon run through BoxArm, a CPU core on a JIT. It's
# experimental: command-line programs work best, and many apps with windows
# don't run yet. It goes in a container of its own (podman, Fedora: the
# release Darling's RPMs are built for), so it can't affect the rest of
# Firox, and adds a "macOS Terminal" to the Start menu. Your macOS files are
# in ~/.darling. (Not Distrobox: on image-based systems it mounts /sysroot
# with options that newer podman refuses.)
#   ujust darling install   install the latest release of Firox's Darling
#                           (its RPMs; about 1.5 GB with what they need)
#   ujust darling build     build it from source instead, to try changes that
#                           aren't released yet. Hours, and about 40 GB
#   ujust darling           open a macOS shell (the same as the Start menu)
#   ujust darling update    update to the latest release (a source build is
#                           updated and rebuilt)
#   ujust darling remove    take it out again (~/.darling is kept)
#   ujust darling status    whether it's installed, and which version
[group('Firox Linux')]
darling ACTION="shell":
    #!/usr/bin/bash
    set -euo pipefail
    BOX=darling
    LABEL=org.firox.darling
    APPS="${HOME}/.local/share/applications"
    ENTRY="${APPS}/firox-darling.desktop"
    # ujust darling install: the latest release, whose Darling-Fedora<N>.tar.gz
    # holds the RPMs, built for Fedora N. The download is checked against the
    # SHA-256 GitHub publishes for it.
    RELEASES=https://api.github.com/repos/kurodenkou/firox-darling-clean/releases/latest
    RPM_LABEL=org.firox.darling.rpm
    FEDORA_LABEL=org.firox.darling.fedora
    # ujust darling build: Firox's Darling built from REPO at REF in a Fedora
    # container like the host
    SOURCE_LABEL=org.firox.darling.source
    REPO=https://github.com/kurodenkou/firox-darling-clean.git
    REF=main
    WORK="${HOME}/.local/share/firox-darling"     # its source and build folders
    LOG="${HOME}/.cache/firox-darling-build.log"

    exists() { podman container exists "${BOX}" 2>/dev/null; }
    label() { podman container inspect -f "{{{{ index .Config.Labels \"$1\" }}" "${BOX}" 2>/dev/null || true; }
    ours() { [ "$(label "${LABEL}")" = 1 ]; }
    from_rpms() { [ "$(label "${RPM_LABEL}")" = 1 ]; }
    from_source() { [ "$(label "${SOURCE_LABEL}")" = 1 ]; }
    need_box() { ours || { echo "Darling isn't installed. To install it: ujust darling install"; exit 1; }; }
    # The container stops when you log off or restart; it starts again as needed
    up() { podman start "${BOX}" >/dev/null; }
    as_root() { up; podman exec --user root "${BOX}" "$@"; }
    as_you() { up; podman exec --user "$(id -u):$(id -g)" --workdir "${HOME}" "${BOX}" "$@"; }
    stop_darling() { podman exec --user "$(id -u)" "${BOX}" darling shutdown >/dev/null 2>&1 || true; }
    installed_version() { as_root rpm -q --qf '%{VERSION}' darling 2>/dev/null || true; }
    check_host() {
        command -v podman >/dev/null || { echo "podman is missing, and Darling is set up with it."; exit 1; }
        if [ "$(uname -m)" != x86_64 ]; then
            echo "Darling needs a 64-bit Intel or AMD processor (this one is $(uname -m))."
            exit 1
        fi
    }

    # The container: you, with your home folder, inside. Darling builds its
    # macOS files in ~/.darling with its own namespaces and overlay mount,
    # which needs --privileged (still only your rights: rootless). SELinux
    # labels are left alone rather than relabelling your home. A Darling
    # container made here is replaced without asking again (whoever called
    # this has said so); one made some other way is only replaced if you say.
    create_box() {   # IMAGE [extra podman create options]
        local image=$1; shift
        if exists; then
            if ! ours; then
                read -rp "There's already a container called \"${BOX}\". Replace it? [y/N] " answer
                [[ "${answer}" =~ ^[Yy] ]] || exit 0
            fi
            stop_darling
            podman rm --force "${BOX}" >/dev/null
        fi
        mkdir -p "${HOME}/.cache"
        podman create --name "${BOX}" --hostname "${BOX}" --label "${LABEL}=1" "$@" \
            --userns keep-id --privileged --security-opt label=disable \
            --volume "${HOME}:${HOME}" --env "HOME=${HOME}" --workdir "${HOME}" \
            --volume /tmp/.X11-unix:/tmp/.X11-unix --env "DISPLAY=${DISPLAY:-:0}" \
            "${image}" sleep infinity >/dev/null
    }
    rpm_box() {
        echo "Getting Fedora ${REL_FEDORA} for the container..."
        create_box "registry.fedoraproject.org/fedora:${REL_FEDORA}" \
            --label "${RPM_LABEL}=1" --label "${FEDORA_LABEL}=${REL_FEDORA}"
    }

    add_entry() {
        mkdir -p "${APPS}"
        {
            echo "[Desktop Entry]"
            echo "Type=Application"
            echo "Name=macOS Terminal (Darling)"
            echo "Comment=Run macOS command-line programs (experimental)"
            echo "Exec=firox-terminal -T \"macOS Terminal\" -x ujust darling"
            echo "Icon=utilities-terminal"
            echo "Categories=System;TerminalEmulator;"
            echo "Keywords=mac;macOS;darwin;darling;"
        } > "${ENTRY}"
    }

    # The latest release: sets REL_TAG, REL_FEDORA (from Darling-Fedora<N>.tar.gz),
    # REL_SHA (GitHub's SHA-256 of that file) and REL_URL
    latest_release() {
        local json
        REL_TAG="" REL_FEDORA="" REL_SHA="" REL_URL=""
        json="$(curl -fsSL -H "Accept: application/vnd.github+json" "${RELEASES}")" \
            || { echo "Couldn't reach GitHub to find the latest Darling release. Check the internet connection."; exit 1; }
        read -r REL_TAG REL_FEDORA REL_SHA REL_URL < <(python3 -I -c '
    import json, re, sys
    release = json.load(sys.stdin)
    for asset in release.get("assets") or []:
        m = re.fullmatch(r"Darling-Fedora(\d+)\.tar\.gz", asset.get("name") or "")
        if m:
            digest = asset.get("digest") or ""
            print(release.get("tag_name") or "?", m.group(1),
                  digest[len("sha256:"):] if digest.startswith("sha256:") else "-",
                  asset["browser_download_url"])
            break
    ' <<<"${json}") || true
        [ -n "${REL_URL}" ] || { echo "The latest Darling release has no Darling-Fedora<N>.tar.gz to install."; exit 1; }
        [ "${REL_SHA}" != "-" ] || { echo "GitHub gives no checksum for Darling ${REL_TAG}'s download: not installing it."; exit 1; }
    }

    # Download the latest release (latest_release first), check it and pick
    # its RPMs (into RPMS), before anything in the container is touched: a
    # bad download leaves the Darling you have as it was
    fetch_rpms() {
        local rpm
        RPMS=()
        mkdir -p "${HOME}/.cache"
        FETCHED="$(mktemp -d "${HOME}/.cache/firox-darling.XXXXXX")"    # (the container sees your home)
        trap 'rm -rf "${FETCHED}"' EXIT
        echo "Downloading Firox's Darling ${REL_TAG}..."
        curl -fL --progress-bar -o "${FETCHED}/darling.tar.gz" "${REL_URL}"
        echo "${REL_SHA}  ${FETCHED}/darling.tar.gz" | sha256sum -c --quiet - \
            || { echo "The download doesn't match the release's checksum: not installing it."; exit 1; }
        mkdir "${FETCHED}/rpms"
        tar -xzf "${FETCHED}/darling.tar.gz" -C "${FETCHED}/rpms" --no-same-owner
        # What the release's installDarling.sh installs: every RPM but
        # darling-cli-devenv (it conflicts with darling-gui) and
        # darling-macho-deps (a tool for building RPMs). Keep this in step
        # with that script.
        for rpm in "${FETCHED}"/rpms/darling-*.rpm; do
            case "${rpm##*/}" in
                darling-cli-devenv-[0-9]*|darling-macho-deps-[0-9]*) ;;
                *) RPMS+=("${rpm}") ;;
            esac
        done
        [ -e "${RPMS[0]:-}" ] || { echo "Darling ${REL_TAG}'s download has no RPMs in it."; exit 1; }
    }

    # Install what fetch_rpms picked in the container
    install_rpms() {
        echo "Installing it in its container (a few minutes)..."
        stop_darling
        # (llvm-libs: Darling's Metal support loads libLLVM-<version>.so by
        # name, which the RPMs can't declare)
        as_root dnf install -y -q "${RPMS[@]}" llvm-libs
    }

    # Get (or update) the source, build it and install it in the container.
    # Each step picks up where it stopped, so running it again after a
    # failure or an interruption carries on.
    build_source() {
        local src="${WORK}/src" build="${WORK}/build"
        set -E    # so the trap below also sees failures inside as_you, logged...
        mkdir -p "${WORK}" "${HOME}/.cache"
        : > "${LOG}"
        step() { echo "==> $1"; echo "==> $1" >> "${LOG}"; }
        logged() { "$@" >> "${LOG}" 2>&1; }
        # (the trap can fire inside logged, so it writes to the terminal, kept as fd 3)
        exec 3>&1
        trap '{ echo; tail -n 15 "${LOG}"; echo; echo "The build stopped: the end of ${LOG} (above) says why."; echo "Run ujust darling build again to carry on from there."; } >&3' ERR

        step "Installing git in the container..."
        logged as_root dnf install -y git
        if [ ! -d "${src}/.git" ]; then
            step "Getting Firox's Darling (${REF})..."
            as_you git clone --branch "${REF}" "${REPO}" "${src}"
        else
            step "Updating the source..."
            # Firox's changes to Darling's submodules are patches: take them
            # out while the submodules move, and put them back afterwards.
            # (It refuses while a submodule isn't checked out yet, as after
            # an interrupted first run; apply below sorts that out.)
            logged as_you bash -c 'cd "$1" && tools/firox-patches unapply' sh "${src}" || true
            as_you git -C "${src}" fetch origin "${REF}"
            as_you git -C "${src}" checkout -q --detach FETCH_HEAD
        fi
        step "Getting Darling's submodules (several GB the first time)..."
        as_you git -C "${src}" submodule update --init --recursive --jobs 8
        step "Applying Firox's changes..."
        logged as_you bash -c 'cd "$1" && tools/firox-patches apply' sh "${src}"

        step "Installing what the build needs (dnf)..."
        logged as_root bash "${src}/install-prereqs.sh"
        # (The ARM64 CPU core, BoxArm, and its Dynarmic JIT are built with
        # Darling itself, from src/boxarm and its submodule.)

        step "Configuring Darling..."
        logged as_you cmake -S "${src}" -B "${build}" \
            -DMLDR_ARM64=ON -DTARGET_arm64=ON \
            -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++
        step "Building Darling. This takes hours; to watch it: tail -f ${LOG}"
        logged as_you cmake --build "${build}" -j "$(nproc)"
        step "Installing Darling in its container..."
        stop_darling
        logged as_root cmake --install "${build}"
        trap - ERR
    }

    ready() {
        echo
        echo "Darling is ready. Open Start -> macOS Terminal (Darling), or run: ujust darling"
        echo "The first start sets up your macOS files in ~/.darling, which takes a minute."
        echo "macOS apps with windows, Intel or ARM64: put them in ~/Applications and open Start -> macOS Apps (Darling)."
        echo "To update it later: ujust darling update"
    }

    case "{{ ACTION }}" in
        install)
            check_host
            if ours && from_rpms; then
                echo "Darling is already installed. To update it: ujust darling update"
                exit 0
            elif ours && from_source; then
                echo "Darling is already installed (built from source). To update it: ujust darling update"
                echo "To use the released Darling instead: ujust darling remove, then ujust darling install"
                exit 0
            fi
            latest_release
            echo "Darling runs macOS programs, including ones made only for Apple Silicon (ARM64)."
            echo "It's experimental: command-line programs work best, and many apps with windows don't run yet."
            echo "This installs Firox's Darling ${REL_TAG}: about 1.5 GB, in a container of its own."
            if ours; then
                echo "It replaces the older Darling installed now (Ubuntu packages). Your macOS files in ~/.darling stay."
            fi
            read -rp "Install it? [y/N] " answer
            [[ "${answer}" =~ ^[Yy] ]] || exit 0
            fetch_rpms
            rpm_box
            install_rpms
            add_entry
            ready
            ;;
        build)
            check_host
            if ! { ours && from_source; }; then
                echo "This builds Firox's Darling from source, to try changes that aren't released yet"
                echo "(ujust darling install gets the latest release in a few minutes instead)."
                echo "It takes hours (most of it compiling), and about 40 GB in your home folder"
                echo "(${WORK}). It replaces a Darling from ujust darling install."
                free=$(df --output=avail -BG "${HOME}" | tail -n1 | tr -dc 0-9)
                if [ "${free:-0}" -lt 40 ]; then
                    echo "Your home folder has ${free:-0} GB free: the build would run out of space."
                    exit 1
                fi
                read -rp "Build it? [y/N] " answer
                [[ "${answer}" =~ ^[Yy] ]] || exit 0
                # Fedora, the same version as Firox (clang and LLVM come from it)
                fedora=$(. /etc/os-release && echo "${VERSION_ID:-latest}")
                echo "Getting Fedora ${fedora} for the container..."
                create_box "registry.fedoraproject.org/fedora:${fedora}" --label "${SOURCE_LABEL}=1"
            fi
            build_source
            add_entry
            ready
            ;;
        shell)
            need_box
            up
            exec podman exec -it --user "$(id -u)" --workdir "${HOME}" "${BOX}" darling shell
            ;;
        update)
            need_box
            if from_source; then
                build_source
                echo "Darling is updated and rebuilt."
                exit 0
            fi
            latest_release
            new_box=""
            if ! from_rpms; then
                echo "This is the older Darling (Ubuntu packages). Firox's Darling ${REL_TAG} replaces it, with"
                echo "ARM64 support: about 1.5 GB, in a new container. Your macOS files in ~/.darling stay."
                read -rp "Switch to it? [y/N] " answer
                [[ "${answer}" =~ ^[Yy] ]] || exit 0
                new_box=1
            elif [ "$(label "${FEDORA_LABEL}")" != "${REL_FEDORA}" ]; then
                echo "Darling ${REL_TAG} is built for Fedora ${REL_FEDORA}; its container has Fedora $(label "${FEDORA_LABEL}")."
                echo "It gets a new container (your macOS files in ~/.darling stay)."
                new_box=1
            else
                case "$(installed_version)" in
                    *"${REL_TAG}"*) echo "Darling is up to date (${REL_TAG})."; exit 0 ;;
                esac
            fi
            fetch_rpms
            [ -z "${new_box}" ] || rpm_box
            install_rpms
            add_entry
            echo "Firox's Darling ${REL_TAG} is installed."
            ;;
        remove)
            if ours; then
                stop_darling
                podman rm --force "${BOX}" >/dev/null
            fi
            rm -f "${ENTRY}"
            echo "Darling is removed. Your macOS files are still in ~/.darling."
            if [ -d "${HOME}/.darling" ]; then
                echo "To delete them too (some belong to the container's users, hence podman unshare):"
                echo "    podman unshare rm -rf ~/.darling"
            fi
            if [ -d "${WORK}" ]; then
                echo "Its source and build (ujust darling build) are still in ${WORK}. To delete them:"
                echo "    podman unshare rm -rf ${WORK}"
            fi
            ;;
        status)
            if ours && from_source; then
                echo "Darling: built from source with ARM64 support (container \"${BOX}\", ${WORK}); macOS files: ~/.darling"
            elif ours && from_rpms; then
                have="$(installed_version)"
                echo "Darling: Firox's Darling ${have:-(not finished installing: run ujust darling update)} (container \"${BOX}\", Fedora $(label "${FEDORA_LABEL}")); macOS files: ~/.darling"
                echo "To update to the latest release: ujust darling update"
            elif ours; then
                echo "Darling: the older Darling from Ubuntu packages (container \"${BOX}\"); macOS files: ~/.darling"
                echo "ujust darling update switches to Firox's Darling, with ARM64 support"
            else
                echo "Darling: not installed (ujust darling install)"
            fi
            ;;
        *)
            echo "Usage: ujust darling [install|build|shell|update|remove|status]"
            exit 2
            ;;
    esac
