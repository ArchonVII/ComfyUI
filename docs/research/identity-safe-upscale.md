# Identity-preserving cleanup and upscaling

The test set was one local 1,920 × 1,440 portrait with a strong magenta cast.
Compare color correction at source resolution before resizing. Then compare
Lanczos, Real-ESRGAN x2plus, 4x-UltraSharp and 4x NMKD Siax at the same
output size. The editor workflow will use the installed ComfyUI nodes.

## Color comparison

All three grades used LayerStyle AutoAdjust V2 at 80% strength, brightness
+5, contrast −4 and saturation −9. The RGB variants changed channel balance;
the green-lift variant also set the green control to +20.

| Grade | SFace cosine to source | Median luma | Face patch Lab a* | Channel samples ≥254 |
| --- | ---: | ---: | ---: | ---: |
| Source | 1.0000 | 81 | 39 | 0.237% |
| Luminance | 0.9555 | 85 | 39 | 0% |
| RGB, green 0 | 0.9944 | 86 | 37 | 0% |
| RGB, green +20 | 0.9435 | 95 | 30 | 0% |

Luma uses the 8-bit OpenCV grayscale conversion. Lab a* is the median from a
central face patch, expressed after undoing OpenCV's 128 offset. A smaller
positive a* means less red/magenta in that patch. Neither the face score nor
the color statistics measure visual quality by themselves.

The resize comparison uses the same corrected crop for all candidates.
Real-ESRGAN x2plus is a native 2× model. Evaluate 4× models after resizing
their outputs to the same 2× dimensions with Lanczos.
[Real-ESRGAN model zoo](https://github.com/xinntao/Real-ESRGAN/blob/master/docs/model_zoo.md).
