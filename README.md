# Firox Linux

**[firoxlinux.com](https://firoxlinux.com/)**: screenshots, features, installing and the guide all live on the website.

A desktop Linux built on [Universal Blue](https://universal-blue.org/) (Fedora Atomic): image-based, self-updating, with a familiar classic desktop.

- **A Wayland desktop laid out like the classic XP desktop:** a taskbar with a **firox** button, a two-column Start menu, Quick Launch, desktop icons, its own file manager and Settings. It comes in three looks: [Modern, Classic and Glass](https://firoxlinux.com/looks.html).
- **Web apps as real apps,** with Firefox and [PWAsForFirefox](https://pwasforfirefox.filips.si/).
- **Windows apps with Proton-GE.** Find installed apps in Start, pin a working Proton build, or try another on a copy of the app’s C: drive. [Windows programs guide](docs/guide.html#windows-programs)
- **Android apps** with [Waydroid](https://waydro.id/).
- **Updates that can't break your computer:** each update is a complete new version of the system, switched to when you restart, and System Restore takes you back if one misbehaves.

**Firox is written almost entirely by AI.** Its code, website, help and artwork were written by Claude, an AI model made by Anthropic, using Claude Code. One human maintainer chooses the features, tests the builds and reviews and merges every change. See [How AI was used in this project](https://firoxlinux.com/ai.html).

Its mascot is **Rune**, a fox-dragon who keeps the stones Firox is carved into: [meet him](https://firoxlinux.com/rune.html). He sits in a corner of the desktop and, with your own Claude API key, answers questions, searches the web and does things for you, asking first every time. His pictures were made with Nano Banana, Google's image-generating AI.

Themes, icons, wallpapers and the Start menu are original work; no Microsoft assets are used. It was briefly called FirefoxOS, until it was determined that the name was already used, and was quickly renamed Firox Linux.

![Firox Linux desktop with the Start menu open](docs/screenshots/start-menu.png)

The [desktop guide](docs/guide.html#everyday-tasks) explains how to undo a move, eject a busy drive, compare a backup, find a setting and reconnect a stream.

## Install

On Fedora Atomic or Universal Blue, switch to Firox and restart:

```bash
sudo bootc switch ghcr.io/kurodenkou/firox:latest
```

```bash
systemctl reboot
```

For a fresh install from an ISO, NVIDIA graphics (`ghcr.io/kurodenkou/firox-nvidia-open`), or trying it in a VM, see **[Install](https://firoxlinux.com/install.html)**.

## Documentation

| | |
|---|---|
| [Features](https://firoxlinux.com/features.html) | Everything in the desktop, with screenshots, and the keyboard shortcuts |
| [Looks](https://firoxlinux.com/looks.html) | Modern, Classic and Glass, light or dark apps |
| [Install](https://firoxlinux.com/install.html) | Installing, NVIDIA, VMs, and your first login |
| [Guide](https://firoxlinux.com/guide.html) | `ujust` commands, customising, building and signing, nightly builds, known limitations |
| [Under the hood](https://firoxlinux.com/internals.html) | What each part of the desktop is and how it works |
| [How AI was used](https://firoxlinux.com/ai.html) | Who wrote Firox: an AI, directed by one person, and what that means for you |

The help that comes with Firox (Start → Help and Support) is in `system_files/usr/share/firox/help/`.

## Building

```bash
just build
```

```bash
just build-iso
```

`just build` makes the image; `just build-iso` makes an installer from it. Published images are built nightly by `scripts/nightly-build.sh` on a home build machine; the GitHub Actions workflows only run when started by hand. The website is `docs/`, served by GitHub Pages. Details: [Building and signing](https://firoxlinux.com/guide.html#building) and the [repository layout](https://firoxlinux.com/guide.html#layout).

[Report a problem](https://github.com/kurodenkou/firox/issues) · Licensed under the [Apache License 2.0](LICENSE)
