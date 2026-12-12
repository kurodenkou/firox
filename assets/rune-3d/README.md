# Rune 3D

A standalone prototype of the Firox Linux desktop mascot. The desktop program loads Rune’s lighter, rigged GLB and animates its bones in real time. All three GLBs open in standard 3D tools.

## Run on Firox

From the repository root, run the standalone prototype.

```sh
cd assets/rune-3d
./rune-desktop
```

Rune idles near the bottom-right corner, below app windows. Left-click him to play the greeting. When the pointer is over Rune’s window, his head and eyes glance toward it, then ease back after it leaves. Gaze is a live launcher effect and uses only local window events. Right-click and choose **Stretch wings** to play the wing stretch, or use the same menu to pause, resume, or quit. Pausing freezes the current pose, animated firelight, and drifting embers until playback resumes. If the existing Firox helper is visible in that corner, choose another corner for this prototype.

```sh
./rune-desktop --corner bottom-left --size 360
./rune-desktop --above --click-through
./rune-desktop --still
./rune-desktop --window
./rune-desktop --turntable
```

`--above` uses the top layer. `--click-through` gives the entire Wayland surface an empty input region, including Rune himself. To stop it in that mode, press Ctrl+C in the terminal that launched it. With clicks enabled, the window receives pointer events across its square bounds. `--window` opens a normal preview and is also the automatic fallback when layer shell is unavailable. `--turntable` opens a preview that completes one full orbit in 12 seconds.

A soft, transparent contact shadow grounds Rune against the wallpaper. Rune renders at double the window’s pixel resolution for smoother edges. The launcher chooses the compact mesh at sizes up to 360 and the desktop mesh for larger sizes and turntables. Use `--detail compact`, `--detail desktop`, or `--detail full` to choose explicitly. Use `--supersample 1` for lower GPU load.

The runtime uses the system Python, GTK 3, PyGObject, Pycairo, NumPy, PyOpenGL, and desktop OpenGL 3.3. Wayland corner placement also uses GTK Layer Shell. The tested Firox 45 desktop already had these libraries. On a minimal image, the corresponding Fedora packages are `gtk3`, `python3-gobject`, `python3-cairo`, `python3-numpy`, `python3-pyopengl`, and `gtk-layer-shell`.

## Model and animation

- **Rune.blend** is the editable Blender 4.5 scene. Select **Rune Rig** and open the Action Editor to work with **Idle**, **Greeting**, and **Stretch**. Toggle viewport overlays to expose the rig.
- **Rune.glb** is the full-detail export. **Rune-desktop.glb** preserves the skin, markings, and normal maps at about half the triangle count. **Rune-compact.glb** preserves the material maps, uses about 102,000 triangles, and groups the geometry into 17 material surfaces on one skinned mesh. All three carry the same 34-joint skin and animation clips. Idle loops through breathing, blinks, a double sniff, an asymmetric ear flick, wing motion with articulated tips, and a flickering tail flame. The lower muzzle and nose have independent skin weights. Both forelegs attach at defined shoulders below the neck. All four flattened paws rest on the same ground plane during idle. The front contact controls stay editable in Blender, and their motion is baked into the GLBs. Greeting adds an anticipatory head dip, a forepaw lift, and a brow raise. Stretch rolls through the shoulders and lifts the wings before the tips curl and settle. The launcher blends into and out of either action while the idle clock continues. The rounded amber lenses and their two catchlights follow separate iris joints, which retract beneath the eyelids during a full blink.
- **Rune-Turntable.mp4** is a full orbit captured from the live OpenGL renderer. **Rune-Animation.mp4** shows the desktop renderer blending idle, greeting, and wing stretch in one continuous capture.
- **Rune.png** is a 1,440 × 1,440 transparent render from the included Blender scene. **Rune-Studio.png** is a 1,640 × 1,640 portrait of the same rigged model under studio lighting.
- **build_rune.py** regenerates the model, export, and render. Run `blender -b -t 8 --python-exit-code 1 --python build_rune.py` from this folder after backing up any manual changes to the model files.

Rune's seated silhouette, cobalt coat, ivory muzzle and chest, amber slit eyes, blue banded horns, orange scalloped wings, and flame-tipped tail come from the repository artwork. The sculpt translates the flat illustration into rounded forms and infers the far side, back, and wing depth. The head, neck, torso, legs, and tail share one continuous skinned surface, with distinct toes and small keratin claws bound to each paw. The head has an integrated muzzle and jaw, and sculpted coat locks around the cheeks and chest follow the underlying skin weights. Each animated ear is a single sculpt with a recessed inner cup. The wing roots share deformation weights with the torso. The fur markings, including the blue haunch crescent and navy undercoat, are included as GLB vertex colors alongside iris pigmentation, horn bands, wing gradients, and flame coloration. The desktop renderer uses material roughness, glTF specular, sheen and clearcoat settings, soft self-shadows from the main light, and a warm local light that moves with the tail flame. The Blender scene has a matching point light attached to the flame joint. The GLBs carry translucent flame layers, and the desktop renderer composites them after the opaque body with a time-varying emissive ripple. The continuous coat uses an embedded 2,048 × 2,048 tangent-space normal map. The eight wing panels share their own detail map for fine, branching membrane ridges. The desktop renderer samples both maps and models the warmer light that passes through the thin wings. A separate 2,048 × 2,048 atlas packs standard glTF occlusion and roughness into separate channels. Occlusion shades the tighter overlaps, while roughness varies the sheen across the muzzle, chest, coat, and paws. The model has a tapered muzzle, a short curled tail with a tapered flame tip, scalloped wing membranes, and articulated elbows and hocks. [Rune solo artwork](https://github.com/kurodenkou/firox/blob/210fb5cbc3b03683314dac973109ed86b96231b6/system_files/usr/share/firox/rune/rune-solo.png) · [Mascot artwork](https://github.com/kurodenkou/firox/blob/210fb5cbc3b03683314dac973109ed86b96231b6/docs/assets/firox-mascot.png)

## Desktop integration

Firox starts labwc on Wayland, ships Waybar, and already uses GTK 3 with GTK Layer Shell for its 2.5D helper. Ordinary Wayland application windows leave placement to the compositor. The prototype uses layer-shell corner anchors on the compositor-selected output. It reserves no screen space and requests no keyboard focus. The launcher is standalone. The existing helper still owns chat, settings, login behavior, and monitor/sidebar integration. [Firox Wayland session](https://github.com/kurodenkou/firox/blob/210fb5cbc3b03683314dac973109ed86b96231b6/system_files/usr/share/wayland-sessions/firox.desktop) · [Firox image dependencies](https://github.com/kurodenkou/firox/blob/210fb5cbc3b03683314dac973109ed86b96231b6/build_files/build.sh) · [Existing Rune helper](https://github.com/kurodenkou/firox/blob/210fb5cbc3b03683314dac973109ed86b96231b6/system_files/usr/bin/firox-rune) · [GTK Layer Shell](https://github.com/wmww/gtk-layer-shell)

## Godot import verification

All three GLBs were tested in Godot 4.5.1. The compact scene imports as one skinned mesh. All three scenes retain the 34 joints, Idle, Greeting, and Stretch, vertex colors, normal and occlusion maps, and translucent flame materials. **Rune-Godot.png** is a capture from Forward+ using the unmodified desktop GLB and a neutral test stage. The desktop launcher’s moving firelight and drifting embers are renderer effects. In a Godot project, place a GLB in the project folder and instantiate the imported scene. [Godot’s 3D asset import guide](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/available_formats.html)
