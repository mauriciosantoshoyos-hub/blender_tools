# Blender Tools

Nineteen production tools for Blender 5.2 and newer, in one sidebar panel.

| Plan | Build | Rig | Animate | Finish |
| --- | --- | --- | --- | --- |
| Storyboard | Modeling | Character | Animation | Caches |
| Scene | Shaders | Vehicle | Effects | Render |
| Library | Textures | Prop | Lights | Compositing |
| | | Constraints | Cameras | Editor |
| | | | | Export |

![Six of the panels](docs/panels.png)

*Drawn from the panels' own code, so Blender's version may differ slightly.*

## Install

1. Run `python scripts/build.py`. It writes `dist/blender_tools-1.0.0.zip`.
2. In Blender, open Edit > Preferences > Get Extensions, choose Install from Disk in the top right menu, and pick the zip.
3. In the 3D view, press N and open the **Tools** tab.

### On Guix

Guix's own Blender package is too old, so use the official download from blender.org inside a container. Unpack it, then from this folder run:

```sh
guix shell --container --emulate-fhs --network --manifest=manifest.scm \
  --preserve='^DISPLAY$' --preserve='^XAUTHORITY$' --expose=$XAUTHORITY \
  --expose=/tmp/.X11-unix --expose=/sys --share=/dev/dri --share=/dev/shm \
  --share=$HOME -- ./path/to/blender-5.2/blender
```

## Test

```sh
pip install bpy==5.2.6 pytest hypothesis mypy ruff
ruff check . && mypy && python -m pytest tests
```

The gallery pictures come from the presets themselves: `python scripts/make_thumbnails.py`.

## How it's built

- `blender_tools/core` is all the thinking: plain functions on plain data, with no Blender in it.
- `blender_tools/shell` is the thin layer that reads from and writes to Blender.
- `blender_tools/ui` is the panels and buttons.

Licensed under the GPL, version 3 or later.
