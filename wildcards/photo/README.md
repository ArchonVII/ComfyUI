# Photography wildcards

In ComfyUI, paste the prompt into the Adaptive Prompts **Prompt Generator** node
and connect its `prompt` output to your text encoder's text input. The node
replaces each `__photo/name__` token with one line from the named file. Set its
seed to randomize for a fresh draw on each run or keep the seed fixed to repeat
the draw.

```text
A bicycle leaning outside a corner shop, __photo/camera__, __photo/shot__, __photo/lighting__, __photo/quality__
```

Use `__photo/setup__` when you want a complete photography setup in one draw.
Use individual tokens when you want control over which parts vary.

```text
A bicycle leaning outside a corner shop, __photo/setup__
```

| Token | What it varies |
| --- | --- |
| `__photo/camera__` | Camera type |
| `__photo/lighting__` | Light source and character |
| `__photo/angle__` | Camera position and viewpoint |
| `__photo/shot__` | How much of the subject or setting is in frame |
| `__photo/quality__` | Clean detail, grain, noise, softness and compression |
| `__photo/lens__` | Focal length and lens character |
| `__photo/depth_of_field__` | What is in focus |
| `__photo/film_stock__` | The look of color and black-and-white film stocks |
| `__photo/color_grade__` | Color palette and contrast |
| `__photo/motion__` | Frozen action, motion blur and long exposure |
| `__photo/composition__` | Placement, balance and framing within the image |
| `__photo/style__` | Documentary, editorial, snapshot and other genres |
| `__photo/setup__` | A coordinated mix of camera, light, framing or finish |

The workflow add-on installers copy this pack into Adaptive Prompts' wildcard
folder. To install only this pack, copy the `photo` folder into
`custom_nodes/comfyui-adaptiveprompts/wildcards/` so it contains
`photo/camera.txt`. Add one prompt fragment per line in the relevant file.
