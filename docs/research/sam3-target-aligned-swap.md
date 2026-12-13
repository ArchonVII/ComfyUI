# SAM3 target-aligned swap

[Meta's SAM3 description](https://ai.meta.com/research/sam3/) covers text and point prompts. On the installed ComfyUI 8192 build, the text prompt `human head` missed the detected face in one of two bundled test portraits. Adding detected facial points produced a mask covering all five landmarks on both portraits. The full-head option also asks SAM3 for hair and ears.

[OpenCV's face-swapping tutorial](https://docs.opencv.org/4.12.0/d1/d52/tutorial_face_swapping_face_landmark_detection.html) uses landmark alignment and confines the composite to a mask. The default here transfers identity at the original body photo's landmarks and clips the result to the detected target face. Whole-head replacement uses a single similarity transform and feathers inside the intersection of the two head masks. A triangle-by-triangle warp driven by only five facial landmarks and the hair outlines visibly distorted the cheek in the test pair. The single transform preserved the face shape, with a visible edge when the two hair silhouettes differed.

Both installed modes reproduced the body photo's decoded RGB pixels outside the target mask exactly on the two bundled ComfyUI portrait inputs. These checks establish geometry and mask containment for the tested pair. Visual review remains necessary for lighting and seams.
