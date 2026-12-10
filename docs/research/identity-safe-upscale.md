# Identity-preserving cleanup and upscaling

The supplied folder exposed one local 1,920 × 1,440 PNG with a strong magenta
cast. The comparison covers that image. Both workflows default to Lanczos 2×
and have a switch for Real-ESRGAN x2plus.

- **56 - Identity-Safe Photo Cleanup and Upscale** starts with the color grade
  tuned for the test image.
- **57 - Identity-Safe Photo Cleanup and Upscale - Neutral** starts with
  luminance correction at 60% strength and zero brightness, contrast,
  saturation and RGB offsets. Use this version as the starting point for mixed
  lighting. Choose RGB and adjust the channels when a specific photo needs it.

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
