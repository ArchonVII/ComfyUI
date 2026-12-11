# Identity-preserving cleanup and upscaling

The initial comparison used one local 1,920 × 1,440 PNG with a strong magenta
cast. The lighting revision below uses the full ten-photo set. All three
workflows default to Lanczos 2× and have a switch for Real-ESRGAN x2plus.

- **56 - Identity-Safe Photo Cleanup and Upscale** starts with the color grade
  tuned for the test image.
- **57 - Identity-Safe Photo Cleanup and Upscale - Neutral** starts with
  luminance correction at 60% strength and zero brightness, contrast,
  saturation and RGB offsets. Use this version as the starting point for mixed
  lighting. Choose RGB and adjust the channels when a specific photo needs it.
- **58 - Identity-Safe Upscale - Neutral Lighting and Clarity** corrects the
  lighting before resizing. It has independent white balance, midtone,
  shadow, highlight, and sharpening controls plus a before/after preview.

## Color comparison

All three grades used LayerStyle AutoAdjust V2 at 80% strength, brightness
+5, contrast −4 and saturation −9. The RGB variants changed channel balance;
the green-lift variant also set the green control to +20.

| Grade | SFace cosine to source | Median luma | Face patch Lab a* | Channel samples ≥254 |
| --- | ---: | ---: | ---: | ---: |
| Source | 1.0000 | 81 | 39 | 0.237% |
| Luminance | 0.9555 | 85 | 39 | 0% |
| RGB, green 0 | 0.9944 | 86 | 37 | 0% |
| RGB, green +8 | 0.9805 | 90 | 34 | 0% |
| RGB, green +12 | 0.9629 | 91 | 32 | 0% |
| RGB, green +16 | 0.9429 | 93 | 31 | 0% |
| RGB, green +20 | 0.9435 | 95 | 30 | 0% |

Luma uses the 8-bit OpenCV grayscale conversion. Lab a* is the median from a
central face patch, expressed after undoing OpenCV's 128 offset. A smaller
positive a* means less red/magenta in that patch. Neither the face score nor
the color statistics measure visual quality by themselves. Green +8 gives a
moderate cast correction with a smaller score drop than the stronger grades.

## Resize comparison

All candidates used the same green +20 corrected face crop. Real-ESRGAN
x2plus is a native 2× model. The 4× models were reduced to 2× with Lanczos
before measurement.
[Real-ESRGAN model zoo](https://github.com/xinntao/Real-ESRGAN/blob/master/docs/model_zoo.md).

| Resize | SFace cosine to corrected crop | Luma PSNR after reducing to input size | Mean absolute luma Laplacian |
| --- | ---: | ---: | ---: |
| Lanczos 2× | 0.9358 | 47.73 dB | 4.73 |
| Real-ESRGAN x2plus | 0.9283 | 34.73 dB | 5.48 |
| 4x-UltraSharp | 0.9222 | 37.92 dB | 16.49 |
| 4x NMKD Siax | 0.9080 | 34.42 dB | 25.60 |

PSNR measures agreement after the enlarged image is reduced to the input
dimensions. The Laplacian measures high-frequency energy, which includes
detail, noise, and sharpening. Lanczos had the closest round-trip match to the
input pixels. Real-ESRGAN made a smaller increase in high-frequency energy
than either 4× model.

## Full-image verification

Both routes ran on the installed ComfyUI against the full input with the
green +8 grade. Both produced 3,840 × 2,880 PNGs. Face scores below compare the
original with output resized back to the original dimensions before detection
and recognition.

| Route | SFace cosine to original | Queue to saved PNG |
| --- | ---: | ---: |
| Lanczos 2× | 0.9741 | 2.06 s |
| Real-ESRGAN x2plus | 0.9383 | 6.61 s |

Times include file output and API polling on the RTX 5070 Ti during a shared
machine session. The Lanczos route also ran successfully from the ComfyUI
editor. The test measures one image. Face embedding scores are sensitive to
color and sampling as well as identity.

The neutral workflow was verified on the same available image. Both routes
again produced 3,840 × 2,880 PNGs. SFace cosine was 0.9874 for Lanczos and
0.9320 for Real-ESRGAN. The Lanczos output's median luma at source size was
80, compared with 81 in the source.

In **Source photo**, choose an image from the input folder. **Use learned
upscale** toggles the path. The color controls are supplied by LayerStyle.

## Neutral lighting and clarity on the ten-photo set

The old neutral grade enabled only luma normalization. Its output on the
initial sample had nearly the same median luma as the source. An RGB trial
with strength 45, brightness +4, and saturation −3 independently stretched
channel ranges. On the strong magenta sample, the trial with shadow and
midtone controls increased face-patch Lab a* from 40.3 to 52.6. A stronger
shadow and highlight prototype also raised already-bright midtones. The
workflow starts with luminance levels at strength 20, gamma 0.95, shadow
brightness 1.42, highlight brightness 0.96, and light sharpening at alpha 0.12.
Its white balance controls act separately from the tone adjustments.

The comparison sheet uses the full default grade on four photos, gamma 0.82
on one dark photo, and `magenta_green` +0.10 on two cast-heavy photos. Three
brighter photos use brightness 0, gamma 1.02, shadow brightness 1.16,
highlight brightness 0.98 and sharpening alpha 0.08. Numbers below identify
the local comparison rows. The metric samples fit within 640 px on their
long edge, after reducing each 2× output to the source size. L25 and L50 are
Lab lightness percentiles. Clip percent counts pixels with at least one
channel at or above 0.996 after resizing. The right column compares the
largest detected face before and after using the local YuNet/SFace models.

| Photo | Grade | L25 source → result | L50 source → result | Clip % source → result | Face cosine |
| ---: | --- | --- | --- | --- | ---: |
| 1 | Default | 19.1 → 29.6 | 35.6 → 48.7 | 0.26 → 0.01 | 0.938 |
| 2 | Dark photo | 2.3 → 5.5 | 5.0 → 14.3 | 1.17 → 0.00 | 0.955 |
| 3 | Default | 9.5 → 15.4 | 21.5 → 31.4 | 2.42 → 0.00 | 0.955 |
| 4 | Light touch | 38.3 → 41.8 | 60.9 → 63.6 | 1.83 → 0.01 | 0.979 |
| 5 | Light touch | 44.5 → 46.8 | 54.7 → 56.0 | 3.65 → 0.02 | 0.983 |
| 6 | Default | 11.5 → 18.8 | 19.8 → 31.1 | 0.38 → 0.04 | 0.961 |
| 7 | Green +0.10 | 18.2 → 25.1 | 35.1 → 44.2 | 2.14 → 0.13 | 0.963 |
| 8 | Light touch | 30.4 → 33.3 | 58.0 → 62.7 | 3.05 → 0.00 | 0.979 |
| 9 | Default | 30.7 → 40.6 | 40.6 → 50.0 | 3.81 → 0.01 | 0.938 |
| 10 | Green +0.10 | 19.1 → 27.0 | 35.3 → 45.1 | 0.25 → 0.00 | 0.946 |

Face-patch Lab a* on the two tint-corrected photos decreased from 43.9 to 33.0
and from 40.3 to 24.2. The photo with the stronger cast also ran through
Real-ESRGAN x2plus at the same settings and gave 0.942 face cosine. The grade
only adjusts pixels and the upscaling model can change small texture details.
Neither the metrics nor the workflow determines the correct lighting for a
scene with no reliable neutral reference.

The new workflow ran using the installed ComfyUI and local LayerStyle pack in
an isolated runtime. The saved workflow opened in the editor and ran from the
Run button, producing the preview and a 2× PNG. All ten review outputs and the
comparison sheet remain in `upscale_clean_test/neutral-lighting-results` on the
local machine.

### Photo-specific white-balance follow-up

Four photos received two additional white-balance trials each in the installed
ComfyUI 0.26 and LayerStyle runtime on CPU. All other settings came from their
prior saved PNG prompts. For each photo, the same bright, relatively low-chroma
pixels were sampled at the source, prior result, and candidate settings. The
sample tests for tint drift and cannot establish a true neutral reference.
SFace similarity here uses the source face landmarks to align each candidate.

| Photo | Green / blue settings | Median sampled Lab a*, b* | Face cosine |
| ---: | --- | --- | ---: |
| 4 | Prior 0 / 0 | +2.72, −1.36 | 0.974 |
| 4 | Selected +0.025 / 0 | −0.80, +1.07 | 0.974 |
| 4 | +0.045 / 0 | −3.43, +3.02 | 0.976 |
| 5 | Prior 0 / 0 | +1.02, −8.42 | 0.989 |
| 5 | Selected 0 / −0.025 | −0.02, −4.84 | 0.989 |
| 5 | 0 / −0.045 | −1.08, −1.42 | 0.989 |
| 8 | Prior 0 / 0 | +5.27, +18.97 | 0.986 |
| 8 | Selected 0 / +0.035 | +6.69, +14.02 | 0.985 |
| 8 | 0 / +0.065 | +7.88, +10.31 | 0.985 |
| 10 | Prior +0.10 / 0 | +18.83, +12.17 | 0.958 |
| 10 | +0.10 / +0.025 | +19.91, +7.33 | 0.960 |
| 10 | Selected +0.12 / +0.03 | +15.99, +8.44 | 0.955 |

The lighter trials on photos 5 and 8 made smaller shifts on the face than
the stronger candidates. The selected photo 10 trial reduced both residual
tint components relative to the first grade. The remaining six photos reuse
the earlier renders. Final PNGs, the comparison, and a settings table derived
from the embedded PNG prompts are in the local `photo-by-photo` result folder.
