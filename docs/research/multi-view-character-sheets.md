# Multi-view character sheets from reference photos

Research and local inventory checked December 10, 2026.

Start with **FLUX 3 Image Klein Distilled INT8** in the existing offline ComfyUI
0.47 installation. The [character turnaround workflow](../../user/default/workflows/agent/71%20-%20FLUX%203%20Klein%20Character%20Turnaround.json)
generates each angle from the original photos and saves the panels and a first
sheet for review. Use Qwen-Image-Edit-2511 with the Multiple Angles LoRA as the
first controlled comparison if Klein repeatedly misses the profiles or rear view.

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

## Local workflow

1. Start from one sharp, well-lit photo with a clear face. Add a same-person
   three-quarter or profile photo when available, and a full-body photo for
   body proportions and wardrobe. Use a real rear reference when back hair,
   fit, or clothing details matter. Views that the camera never captured
   necessarily include inferred details.
2. Set the same outfit, simple background, diffuse lighting, expression, and
   posture across the views. Define angles by which side of the person is
   visible so an asymmetric part or accessory can be checked.
3. Select **Primary reference**. To add a second original, select it in
   **Optional reference**, then select that node and press **Ctrl+M** to enable
   it. Use **Shared appearance notes** for a detail the photos do not make clear.
4. Queue the graph. It uses separate fixed-seed samples for four full-body
   views at 640 × 1024 and five head-and-shoulders views at 512 × 640. Each
   sample uses the same original inputs and studio setup. The prompts are
   written as full captions and run directly through the FLUX 3 text encoder.
   The graph uses local installed weights and built-in nodes.
5. Review the individual PNGs and 2560 × 1664 labelled sheet under
   `agent/character-turnaround` in the ComfyUI output directory. The labels
   identify requested angles. Change the seed in a panel's sampler and queue
   again to retry a weak panel. ComfyUI can reuse the other cached panels.

The installed copy opens with the fictional test subject. When importing into
another 0.47 installation, select your own input files. The demo images and
output PNGs are local runtime files.

## Local pilot

ComfyUI 0.47 ran offline on the RTX 5070 Ti (16 GB). The single-reference run
used one generated full-body front photo. The two-reference run added a
head-and-shoulders crop from that same source. These runs exercised both input
paths and each produced nine plain panels and a labelled sheet. ComfyUI reported
93.4 s for the single-reference pilot and 95.6 s for the two-reference pilot,
with the GPU serving only the test queue. The second run used the browser's
serialized graph, with the optional reference enabled.

The table reports SFace cosine similarity to the synthetic front reference
after YuNet detection. Face view changes affect the values. Rear views had no
detectable face in either run. A nose position relative to the projected eye
line provided an angle diagnostic for the left three-quarter retry. That
diagnostic does not measure yaw in degrees.

| Requested view | One reference | Full-body and head crop |
| --- | ---: | ---: |
| Body front | 0.873 | 0.907 |
| Body left profile | 0.443 | 0.571 |
| Body right profile | 0.475 | 0.541 |
| Body rear | — | — |
| Head front | 0.894 | 0.918 |
| Head left three-quarter | 0.871 | 0.889 |
| Head right three-quarter | 0.647 | 0.824 |
| Head left profile | 0.424 | 0.580 |
| Head right profile | 0.469 | 0.495 |

The first left three-quarter panel had a nearly centered nose landmark, at
−0.04 eye spans, and the head crop moved it to −0.13. Three single-panel retries
gave the following results. The workflow uses the second retry's prompt and
seed to get a clearer left turn while retaining more similarity than the first
retry. The first two retries put the direction and visible-face cues first.

| Left three-quarter retry | Seed | Nose offset (eye spans) | SFace cosine |
| --- | ---: | ---: | ---: |
| Direction first | 6402355 | −0.37 | 0.589 |
| Direction first | 6402481 | −0.31 | 0.720 |
| Original prompt | 6402491 | −0.24 | 0.769 |

The installed workflow was then opened and queued with the ComfyUI Run button.
The final single-reference run saved the 2560 × 1664 sheet and all nine plain
PNGs. Its 41.6 s elapsed time includes cache reuse. The optional reference
toggle was checked in the workflow editor.

The source and crop share the same pose. This pilot gives no estimate for
identity accuracy against unseen photos of a real person or for how much an
actual side or back reference would help. Qwen 2511 was not run.

## Held-out reference benchmark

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
