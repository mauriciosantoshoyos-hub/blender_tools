# Blender Tools

[![Buy Me a Coffee](https://img.shields.io/badge/Buy_Me_a_Coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/mauriciosarr)

Twenty-one production tools for Blender 5.2 and newer, in one window of their own.

| Plan | Build | Rig | Animate | Finish |
| --- | --- | --- | --- | --- |
| Project | Modeling | Character | Animation | Caches |
| Storyboard | Shaders | Vehicle | Voice to Mouth Shapes | Render |
| Scene | Textures | Prop | Effects | Compositing |
| Library | | Constraints | Lights | Editor |
| | | | Cameras | Export |

![Blender Tools next to a scene](docs/window.jpg)

## The window

Press **Tools** at the top of Blender, next to the scene's name, or Ctrl+Shift+T.

- **Home** has every tool, sorted by stage. Each stage has its own color.
- **Search** with Ctrl+F or `/`. Type "walk", "copper" or "rain", and Enter takes you to it.
- **Numbers**: drag them, or click and type. Sums and units work too, such as `2*3` or `20cm`. Tab goes to the next one.
- **The bottom line** explains whatever the mouse is on, and says what just happened.
- **Undo, redo and adjust** are at the top right. Adjust changes the settings of the last thing you did.
- **A A** makes the letters smaller or bigger, and the bulb switches between dark and light. Both are remembered.

![Shaders, Voice, Cameras, Effects, Character, and the light look](docs/pages.png)

*Blender 5.3.1.*

**It can also be part of Blender's screen.** Every area has a menu in its corner that says which editor it is; choose **Blender Tools** there. To have the tools in the 3D view's sidebar as well, tick "Show the tools in the sidebars too" in Preferences > Add-ons > Blender Tools.

**On i3**, new windows share the screen. To let this one float over Blender instead:

1. Open i3's settings in a terminal: `nano ~/.config/i3/config` (or `~/.i3/config`, if that's where yours are).
2. Add this line at the end: `for_window [title="^Blender Tools$"] floating enable`
3. Save with Ctrl+O and Enter, and close with Ctrl+X.
4. Press Mod+Shift+R to restart i3 in place. Your windows stay open.

## Learn it by making a film

![Four shots from The Light Delivery](docs/film.jpg)

*The Light Delivery, made with these tools and nothing else. [Watch it](examples/the_light_delivery/renders/the_light_delivery.mp4), or open the [project](examples/the_light_delivery).*

The tutorial is inside the tool. Press **Learn** in the window, then **Start**. In twelve chapters you make this film yourself, and use every tool on the way.

![The chapters, and a step of the tutorial](docs/learn.png)

- A card stays with you in every tool. It says what to press and why, and ticks itself when you've done it.
- **Show me** does the step for you, as one undo step.
- Start with any chapter. It opens with everything before it already made.
- **Build the finished film** makes all of it in a new file, to play and take apart.

## Projects

![A project](docs/project.png)

A project keeps a production together. In Plan > Project, press **Choose a folder**: it opens the project that's there, or starts one.

- **Folder.** Renders, exports, textures and caches go in the project's folder, whichever scene is open. Under Folders, send any of them somewhere else, such as a bigger disk.
- **Tracking page.** Paste the address of the board or issue list, and **Open** takes you there.
- **Scenes.** Every .blend in the project, one click away. Files in the project's folder belong to it by themselves.
- **Picture.** One size and frame rate for the whole project, with a button to use them in a scene.
- **Library.** Share one library between projects, or give a project its own.

The settings are in `blender_tools_project.json` in that folder, so the project can be moved, copied or shared with a team. Without a project, files go next to the .blend.

## Faces that talk and feel

![Twelve expressions, and the library of mouth shapes](docs/faces.png)

1. Rig a character. Under Expressions, press **Make a simple face**, or **Use the face it has** when the mesh has lips and eyes of its own.
2. In Voice to Mouth Shapes, open a WAV file and press **Speak**. It hears the sounds, keys the mouth and adds the recording to the timeline.
3. In Character > Expressions, pick a face and key it. Expressions mix with speech.

Mouth shapes and expressions are two libraries. Every picture opens a shape you can change, rename, or pose by hand, and mouth shapes say which sounds they're for. Changing one updates everything already animated with it. Save a set and load it on any other character.

It also works on any mesh with shape keys for talking, such as game avatars and face tracking sets. It was made for English; other languages work, less exactly.

## Learn Blender itself

`tutorials/` is a web app that explains all of Blender with pictures, from the first cube to a finished film. See its [README](tutorials/README.md).

## Install

1. Run `python scripts/build.py`. It writes `dist/blender_tools-1.5.0.zip`.
2. In Blender, open Edit > Preferences > Get Extensions, choose Install from Disk in the top right menu, and pick the zip.
3. Press **Tools** at the top of Blender.

## Install on Guix

This installs Blender 5.3 and these tools. There's no channel to add and no `guix pull` to run:

```sh
git clone https://github.com/mauriciosantoshoyos-hub/blender_tools
guix install -L blender_tools/guix blender5.3 blender-tools
```

Then start it with `blender`. The first time, open Edit > Preferences > Add-ons and tick Blender Tools. Then press **Tools** at the top.

To update, run this from the folder that holds `blender_tools`:

```sh
git -C blender_tools pull
guix install -L blender_tools/guix blender5.3 blender-tools
```

Or let `./blender_tools/start.scm` do all of it: it pulls, installs or updates, ticks the add-on and opens Blender.

- **Nothing to compile.** It's the official build from blender.org, a 387 MB download, plus a few system libraries from Guix.
- **Graphics cards.** The viewport and EEVEE work with your normal drivers. Cycles uses an NVIDIA card only with CUDA on the system, and an AMD card only with ROCm 7. Otherwise it renders on the processor.
- **`canonicalize-path: No such file or directory: "../../blender_tools"`** means your copy is from before this was fixed. Pull and install again.
- **Compiling Blender yourself** takes hours and leaves some parts out: `guix install -L blender_tools/guix-from-source blender5.3-from-source`.

## Let an AI assistant drive

Every tool can be used without the window, so you can say "Using blender_tools, make a car drive past a crate at sunset" and it happens. Each request is a list of steps:

```json
[{"do": "starter", "starter": "crate"}, {"do": "shader", "shader": "oak"}, {"do": "picture"}]
```

Each step is one undo step. A step that can't be done says why and changes nothing.

- **In your open Blender window:** in Preferences > Add-ons > Blender Tools, tick "Let an AI assistant use the tools". Only programs on this computer can connect, and they can't run code.
- **From an assistant that speaks MCP:** have it run `python3 blender_tools/agent/mcp.py`. It uses the open window, or works without one if the `bpy` package is installed.
- **From a terminal:** `blender --command blender_tools do steps.json --save scene.blend`, or the same with `python -m blender_tools`. Use `list` to see everything there is.
- **From Python:** `from blender_tools.agent import do, describe`.

## Test

```sh
pip install bpy==5.3.1 pytest hypothesis mypy ruff
ruff check . && mypy && python -m pytest tests
```

The gallery pictures come from the presets themselves: `python scripts/make_thumbnails.py`. The window's icons come from Blender's source code: `python scripts/make_window_art.py`. The example project comes from the tutorial's own steps: `python scripts/make_example.py`.

## How it's built

- `blender_tools/core` is all the thinking: plain functions on plain data, with no Blender in it.
- `blender_tools/shell` is the thin layer that reads from and writes to Blender.
- `blender_tools/ui` is the buttons, the pages they're on, and the window. A tool draws its page once, and both the window and the sidebar show it.
- `blender_tools/agent` lets an assistant press every button. It's made from the same list, so nothing is missing from it.

Licensed under the GPL, version 3 or later. The speech model in `blender_tools/data` comes from CMU Sphinx and has its own license, and the window's icons are Blender's; see the [notices](blender_tools/data/NOTICE.txt).
