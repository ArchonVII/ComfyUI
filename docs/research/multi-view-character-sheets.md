# Multi-view character sheets from reference photos

Research and local inventory checked December 10, 2026.

Start with **FLUX 3 Image Klein Distilled INT8** in the existing ComfyUI
0.47 local installation. Generate each angle from the same original photos,
review the individual panels, then assemble the approved views into a sheet.
Use Qwen-Image-Edit-2511 with the Multiple Angles LoRA as the first controlled
comparison if Klein misses the profiles or rear view. This is a recommendation
from the sources and local inventory. A local turnaround benchmark is pending.

## Candidates

| Candidate | Where it fits | Evidence and local state |
| --- | --- | --- |
| FLUX 3 Image Klein Distilled INT8 | First test for face and outfit continuity across multiple references. | Black Forest Labs supports up to ten references and supplies an image-edit template with a prompt upsampler. The transformer, Qwen3-VL encoder, VAE, and w4a8 upsampler are already in the shared model folders. The offline ComfyUI 0.47 install reads those folders and already contains `70 - FLUX 3 Klein Replace Person with Prompt Upsampler.json`, a useful starting graph for a separate workflow. [BFL ComfyUI model card](https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy) |
| Qwen-Image-Edit-2511 + fal Multiple Angles LoRA | First comparison for explicit side and rear views. | The ComfyUI template exposes horizontal angle, camera elevation, and shot size. Its adapter was trained on synthetic views and targets the 2511 checkpoint. The Qwen encoder and VAE are on disk. The 2511 diffusion checkpoint and the angle adapter were absent from the checked shared model folders. [ComfyUI template guide](https://github.com/Comfy-Org/docs/blob/main/tutorials/image/qwen/qwen-image-edit-2511.mdx) · [fal adapter card](https://huggingface.co/fal/Qwen-Image-Edit-2511-Multiple-Angles-LoRA) |
| Krea 2 Identity Edit | Compare likeness on a side view, or test repairing identity in an otherwise usable panel. | The local v1.2 workflow has a recorded identity-transfer test with separate scene and subject slots. The V2 author demonstrates turnarounds and also reports that it can ignore camera changes and carry clothing over. V2 calls for newer Krea2Edit nodes and the V2 adapter. [Local workflow notes](../modern-identity-workflows.md) · [Adapter author's V2 card](https://huggingface.co/conradlocke/krea2-identity-edit) |

An October FLUX 3 Klein demonstration generated full-body and chest-up
turnaround sheets in separate passes. It reported weaker face detail when
multiple full-length figures shared an image, and inconsistencies in
accessories hidden in the original. Treat a one-pass sheet as a useful
comparison for wardrobe and layout continuity, then compare it with
individually rendered panels at the intended face size.
[Published ComfyUI turnaround example](https://www.mindtheory.sg/comfyui-multi-angle-character-sheet/).

Camera control needs its own check. A 2026 preprint found that the 2511 angle
adapter improved viewpoint changes relative to the base editors it tested.
Only 169 of 400 later adapter outputs passed both angle tests in its
person-in-scene experiment. That experiment checked camera geometry in scenes.
It gives no expected pass rate for a studio character sheet.
[Multi-view evaluation preprint](https://arxiv.org/abs/2609.04603).

## Proposed local workflow

1. Start from one sharp, well-lit photo with a clear face. Add a same-person
   three-quarter or profile photo when available, and a full-body photo for
   body proportions and wardrobe. Use a real rear reference when back hair,
   fit, or clothing details matter. Views that the camera never captured
   necessarily include inferred details.
2. Set the same outfit, simple background, diffuse lighting, expression, and
   posture across the views. Define angles by which side of the person is
   visible so an asymmetric part or accessory can be checked.
3. Generate one angle per run from the original photos. A useful sheet has
   four full-body views (front, left profile, right profile, rear) and five
   closer head views (front, both three-quarter angles, both profiles). Keep
   the body scale consistent across the full-body row. Render individual
   panels at about one megapixel as a starting point on the 16 GB RTX 5070 Ti.
4. Retain the approved panels as separate PNGs and assemble them into a
   labelled review sheet after generation. This allows a single off-angle or
   off-identity panel to be regenerated independently.

## First benchmark

Use the same originals and framing controls for all candidates. Start with
two subjects that have real front and side photos. Hold out one known side
photo per subject and compare a front, three-quarter view, profile, and rear
view with three seeds each. Run the installed Klein checkpoint first. Test
the dedicated camera adapter where Klein has trouble turning the whole body.

Record target angle achieved, recognizability, hair and asymmetry, clothing and
body proportions, and elapsed time. Rank the accepted candidates by viewpoint
and likeness together. The existing OpenCV identity scorer can compare
detectable faces to the nearest real angle. Review a strict profile visually
when detection fails and assess a rear view by hair, build, and outfit. OpenCV
reports different SFace operating points for frontal and frontal-to-profile
benchmarks, so a single threshold would be a poor sheet-wide gate.
[Local identity scoring notes](../modern-identity-workflows.md#outputs-and-scoring) ·
[OpenCV SFace evaluation](https://github.com/opencv/opencv/blob/5.x/doc/tutorials/dnn/dnn_face/dnn_face.markdown).
