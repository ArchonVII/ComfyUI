# Local Voice Studio

Open http://127.0.0.1:8793 or the **Voice Studio** desktop shortcut.
The **Open samples inbox** button opens the inbox in your Voice Studio data
folder. Put each person's MP4/audio samples in their own subfolder.
The watcher extracts mono 24 kHz PCM WAV files automatically. It never modifies,
moves, or deletes source recordings. Models, media, profiles and output stay local
under `%LOCALAPPDATA%\VoiceStudio`, outside git.

## Set up on Windows

Install uv, FFmpeg and an NVIDIA driver that supports CUDA 13. In PowerShell 7,
run these commands from the ComfyUI checkout:

```powershell
pwsh -File tools/voice_studio/setup.ps1
pwsh -File tools/voice_studio/launch.ps1 -OpenBrowser
```

Setup creates separate Python 3.12 environments and downloads the model files.
An interrupted download resumes on the next run. Large files are checked
against the publisher's SHA-256 before Voice Studio uses them.
Use `setup.ps1 -TurboOnly` to install just the default English voice-cloning
engine. Run setup again without that switch to add the other engines. To use a
different data folder, set `VOICE_STUDIO_ROOT` to its absolute path for both setup
and launch. Back up the inbox, presets, voices and output folders to retain your
recordings, voice library and takes.

## Voice and dialogue

1. Import an MP4 or audio file directly (up to 256 MB), or open the samples
   inbox and drop in a recording. Direct imports open automatically once the
   audio is ready. Select a 6–15 second clear excerpt for Turbo. The other models
   can use saved excerpts from 3 to 30 seconds.
2. Play the selection. Chatterbox uses the audio directly. An optional exact
   transcript applies only to Qwen; blank uses Qwen's speaker-embedding-only mode. No automatic transcription,
   speaker separation or music removal is performed.
3. Enter a person and performance name (for example Alice / Angry), then click
   **Save to voice library**. Repeat for other tones or excerpts, including
   multiple excerpts from the same clip. Select these saved presets on later visits;
   no trimming is needed. Each has an independent reference WAV and transcript.
4. Write dialogue and click **Generate voice take** or **Generate 3 takes**.
   Generation status is visible across tabs. Dialogue shows which engines
   still need setup. This step saves audio only, even if an image is selected.
5. In **Listen & refine**, play the take. Use **Refine dialogue** to change words
   or delivery and generate another version; previous audio stays saved.
6. Choose **Use this take for video** when satisfied. In **Video**, select an
   image and visual direction, then click **Create H3 workflow from this take**.
   It reuses that exact saved WAV without speech synthesis. Each scene export
   creates a new workflow; existing workflows and the original audio are preserved.
7. Download the workflow and open it in H3 on port 8192 to render.

H3 export reads workflow 47 without modifying it, adds `LoadAudio` and
`MiniMaxH3AddGuide`, anchors the speech at frame zero, and uses the original WAV
in `CreateVideo`. It rounds duration up to H3's valid frame grid at 24 fps, with
a 124-frame minimum. Mouth synchronization is model-dependent and must be reviewed.
Longer dialogue remains a valid saved WAV but does not get a video workflow.

## Compare takes and save scenes

**Generate 3 takes** uses the same input and delivery settings with three
different seeds in one model session. An entered seed is used for take A.
In **Listen & refine**, click A, B or C to audition it. Comparison playback
matches measured loudness when all takes can be measured. The saved WAVs retain
their original levels. Choose **Keep take** and **Use keeper for video** to send
that exact take to the Video tab. Durations are shown before the handoff.

In **Scenes**, name a scene, then add and reorder its lines. Each line has its
own saved voice, text, engine and language. Use the same inline direction tags
as Dialogue. **Save scene** saves your edits locally, and choosing **Generate**
or **Generate 3** on a line saves the draft before generating that line. Use
**Review takes** to audition its history. Keeping a take attaches it to that
line. Editing the line's words or voice settings clears its current keeper.
Earlier takes stay available for listening, and other lines keep their own
approved audio.

The `scenes`, `keepers` and `output` folders are part of the local project data.
Back them up with `presets` to retain saved scripts, approvals and rendered audio.

## Native Chatterbox tools

Chatterbox Turbo remains the default. **What do you want to do?** chooses the
actual model, and shows only controls that model supports:

- **Sound cues / Turbo (English):** nine documented sound buttons, plus ten
  separately marked experimental style tokens from the installed tokenizer.
  Buttons insert editable tags at the cursor. Temperature, repetition penalty,
  top-p, top-k and reference loudness normalization feed the native API.
  Turbo does not implement CFG, exaggeration or min-p; those controls are hidden
  and rejected by the server for Turbo.
- **Expressive delivery / Original (English):** native exaggeration (labelled
  Expressiveness), CFG guidance, temperature, repetition penalty, top-p and min-p.
  Expressiveness is not an emotion selector.
- **Other languages / Multilingual V2:** the same native controls, with all 23
  supported languages. This installation uses the V2 checkpoint supported by
  chatterbox-tts 0.1.7; it is not the newer V3 or Nano release.
- **Convert a recorded performance:** native ChatterboxVC changes an imported
  recording, existing take or saved clip to the selected library voice. Use the
  waveform to select up to 60 seconds and audition it. This gives the model an
  actual performance for held vowels, pauses and emotional delivery; preservation
  must still be judged by listening. Conversion saves an independent WAV.
- **Qwen:** retained as the existing alternative, with its own language selection.

Saved voice/performance references work across all these modes; no repeat
clipping is needed. Save multiple performances for one person. Voice creation
makes an independent reference WAV and metadata, not a newly trained checkpoint.

Leave Seed blank for a new candidate. Saved takes store native controls, language,
reference ID, seed and conversion bounds. **Refine dialogue / Refine conversion**
restores the take's inputs; **Repeat settings** also restores its seed. GPU
nondeterminism can still prevent bit-identical results. Python, NumPy and Torch
are seeded together. Watermarking supplied by Chatterbox remains enabled.

Original, Multilingual V2 and conversion weights are pinned to
`ResembleAI/chatterbox` revision `5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18`.
The Chinese Cangjie lookup is also pre-cached under the studio model folder’s HF cache so the
native tokenizer can initialize offline. Local models are under
`models/chatterbox` in the data folder. Workers use `.venv-chatterbox`.

## Optional audio editing effects

These controls are collapsed below the native controls and are explicitly
labelled as post-generation effects.


Whole-take controls set speed (0.5–2×), pitch (−6 to +6 semitones), and volume
(−18 to +6 dB). Speed and pitch are adjusted independently with FFmpeg Rubber
Band; formant preservation reduces changes to voice character. A limiter protects
against clipping when volume is boosted. Extreme changes can still sound unnatural.

Use inline tags between phrases to override those defaults:

| Tag | Behavior |
| --- | --- |
| `[pause=0.8]` | Insert 0.8 seconds of silence; allowed range 0.1–10 seconds. |
| `[speed=0.85]` | Following speech at 85% speed, without lowering pitch. |
| `[pitch=-2]` | Following speech two semitones lower, without slowing it. |
| `[volume=-6]` | Following speech 6 dB quieter. |
| `[reset]` | Restore the whole-take controls. |

Values are absolute and persist until changed/reset. Tags are removed before
synthesis, and silence is inserted after speech processing, so speed never changes
the requested pause length. The model may also produce natural leading/trailing
silence. Each tag boundary creates a new speech section; place changes at phrase
boundaries for smoother delivery. One cached voice prompt is reused across sections.
Unsupported/malformed tags, including `[whisper]`, and SSML fail before GPU work.
At most 20 spoken sections and 30 seconds of inserted pauses are allowed per take.

Example: `Hello. [pause=0.8] [pitch=-2] Listen carefully. [reset] We are ready.`

Use **Check dialogue controls** to see which words receive each setting. The
insertion buttons add tags at the cursor. Draft text and whole-take controls are
stored in the current browser's local storage; they are not sent anywhere else.
**Reuse script** on a new saved take restores its dialogue and delivery settings;
select the intended speaker before regenerating.
Each generated take stores its script/settings, raw/processed sections in a
`.parts` folder, and sample-accurate boundaries in `.timing.json` beside its WAV.
H3 export uses the final audio duration, including pauses and speed adjustments.

## Runtime

- The web service and Qwen share the `.venv` environment in the data folder.
- Qwen3-TTS 1.7B Base; model revision
  `fd4b254389122332181a7c3db7f27e918eec64e3`.
- Torch 2.11.0 / torchaudio 2.11.0 CUDA 13.0; qwen-tts 0.1.1.
- The worker loads only local model files (`HF_HUB_OFFLINE=1`), runs on CUDA,
  and exits after each take to free GPU memory for H3. The studio waits up to
  15 minutes for an existing H3 queue to finish, then releases H3's idle model
  cache to make room (no job cancellation). Avoid starting H3 while speech
  is generating. First speech generation includes model loading.
- FFmpeg/ffprobe are resolved from PATH; the live ComfyUI environment is untouched.
- Startup shortcut: `Voice Studio Inbox.lnk` in the current user's Startup folder.
  Remove that shortcut to disable automatic inbox watching. Desktop launcher calls
  `launch.ps1 -OpenBrowser`; launch is idempotent if the service is already healthy.
- Local HTTP service listens only on 127.0.0.1:8793, rejects foreign origins, and
  serves derived WAV files and locally uploaded scene PNGs. No media leaves the machine.
- Per-take logs and service logs are in the data folder's `logs` directory. Failed requests show their
  error in the UI; sources stay available to correct and retry.

## Focused checks

`python -m unittest discover -s tools/voice_studio -p "test_*.py"`

Tests cover actual FFmpeg extraction, original preservation, repeat scanning,
corrupt input isolation, excerpt bounds, path containment, duration calculation,
and new H3 workflow link integrity / overwrite protection.
Direction tests additionally measure pitch/frequency and duration independently,
check gain/clipping, prove inserted silence has the exact sample count, and verify
that invalid tags cannot enter the spoken text.

Verified 2026-09-29: six focused tests pass; the 89-package dependency check and
real Qwen CUDA import pass. A synthetic Windows speech recording was encoded
as MP4, extracted by the watcher, and cloned through the browser without a
transcript into a 4.64-second, 24 kHz WAV. H3's live LoadAudio picker discovers
the exported audio; the new 124-frame workflow and its download were checked.
H3 rendering/lip synchronization and resemblance to owner-provided speakers
remain untested. The setup demo is explicitly labeled as synthetic.

Dialogue-controls verification, 2026-09-29: all ten focused tests pass. A real
two-section Qwen take completed after waiting for the owner's H3 queue, with
1.15× speed and −2 semitones on the second section and −3 dB overall. The final
4.129-second WAV contains exactly 19,200 zero-valued samples for the requested
0.8-second pause. Its new 124-frame H3 workflow references audio discoverable in
the live loader. Browser checks passed for tag insertion, script validation,
draft restoration, and saved-script/settings reuse. Existing saved workflows
were not edited.

Sources: [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS), installed H3 nodes in
`C:\tools\image\ComfyUI-v0.34.2-h3-test\comfy_extras\nodes_minimax_h3.py`.

## Reusable performances and scene setup

Presets are stored under `presets` in the data folder, with one UUID directory per
performance. Saving creates an independent 24 kHz reference WAV plus metadata;
changing the original inbox recording does not alter a saved preset. This is
reference-based voice cloning, not a separately trained model per person. Qwen
rebuilds its conditioning from that saved reference on each generation. Labels
such as Angry or Laughing organize the library; they do not guarantee emotional
transfer. Include an exact reference transcript for expressive samples: leaving
it blank uses speaker-embedding-only mode. Use speech with the desired delivery
and review generated takes.

Source PNG/JPEG/WebP images are validated (20 MB / 25 megapixel limit), oriented
and saved as local RGB PNGs in the data folder's `images` directory. New H3 workflows get
unique image copies in the H3 input directory and your visual direction appended
to the speaking instructions. Existing saved workflows are never edited. Scene,
preset selection and dialogue drafts survive browser reloads; new result records
save the preset ID, image ID and prompt for Reuse script. No automatic rendering.

Design decision: keep multiple named reference performances per person instead
of combining different moods into one reference. Keep the single-user loopback
service and disposable GPU worker; no new dependency or external service.

Verification: 12 focused checks pass, including independent presets surviving
source changes, real image HTTP validation, and image/prompt workflow wiring.

Live verification: saved synthetic Neutral demo preset generated a 2.96-second
line without excerpt parameters. Its new workflow contains matching image bytes
and the requested visual prompt. Browser preset saving, reload persistence and
saved-take scene restoration passed. Automated file-chooser testing was blocked
by the browser extension file-access setting; direct HTTP image upload passed.
H3 video rendering and emotional fidelity were not tested.

## Adversarial review — 2026-09-29

Implementation/standards findings fixed:
- H3 queue timeouts, invalid replies and failed cache unloading previously allowed
  GPU work to proceed. Only a valid idle queue or connection refusal now permits it.
  Invalid reference selections are checked before H3 access (service.py).
- Long inbox extraction held the UI lock. Extraction now runs outside it and only
  the finished audio/metadata publication takes the lock (core.py).
- Malformed metadata JSON could break state reads or startup. Read failures are
  logged and isolated across samples, presets, profiles and output history.
- Invalid numeric/image payload types now return validation errors.
- Export timing assumed 24 fps but inherited template playback FPS. New exports
  explicitly set playback to 24 fps; existing saved workflows are untouched.

Requirements/UI findings fixed:
- Legacy take reuse could silently retain a different preset. It now clears the
  voice selection when the original preset is unavailable and requires a choice.
- A preset locked new dialogue language. Target language is now independent,
  persisted in results and drafts, and restored on reuse.
- Out-of-order image uploads could select the wrong image or undo audio-only mode.
  Request sequencing rejects stale results, including pending excerpt previews.
- Changing sample/trim invalidates the old preview. Saving a preset immediately
  persists its selection in the browser draft.

Verification: 20 Python tests and seven actual-page-script Node behavior checks
pass. Run the Python command above and `node tools/voice_studio/test_ui.cjs`.
Live service restarted only after confirming no active voice job; existing two
samples, one preset and five completed takes remained accessible.

Open gaps: preset rename/transcript editing/removal has no UI; scene-only changes
cannot export an existing WAV without regenerating speech; emotional fidelity
and rendered H3 lip sync remain unverified. The queue check is not an atomic GPU
reservation across both apps: do not start an H3 job while voice synthesis runs.
No dependency vulnerability scan or full H3 render was performed in this review.

## Simplified studio navigation

The studio now has four tabs: Voice Library, Dialogue, Video, Results. Saved
voices are the default entry; import/trim controls open only through Add a voice.
Dialogue keeps delivery/language controls collapsed and offers an explicit
Generate audio only action. Video requires a source image and creates speech
plus a new workflow. Successful submission opens Results, which contains audio,
workflow downloads, saved takes and short H3 rendering instructions. Tabs keep
form values intact; missing voice/image and invalid dialogue show visible errors.

Verified actual browser voice-to-dialogue-to-video navigation and import reveal,
plus Node behavior checks for single-panel navigation, retained drafts, required
voice/image, audio-only payload clearing and routing generation to Results.
No service restart, GPU generation or existing workflow changes were needed.

## Audio-first workflow update

Current order: Voice Library → Dialogue → Listen & refine → Video. This supersedes
previous notes about automatic workflow creation and the old Results tab.
POST /api/generate always produces speech only; scene fields from older clients
cannot trigger export. POST /api/export requires an explicit completed take ID,
source image and optional visual prompt. Export records are separate files under
`exports` in the data folder, with unique workflow/audio/image destinations for each
scene. Earlier result manifests and workflows are not rewritten.

Verification: 21 Python tests and the UI script checks pass. Tests prove no export
occurs during speech generation even when scene data is present, selected saved
audio is used instead of unsynthesized editor text, and repeated scene exports
preserve earlier workflows. A live explicit export of the synthetic demo passed;
SHA-256 hashes confirm identical saved and exported audio. Browser selection of
a take into the Video panel and its separate player passed. No new speech or
video rendering was needed for this verification.

## Visual audio editing

Reference excerpts now use a waveform with draggable selection edges, zoom,
scroll and keyboard-accessible start/end sliders. The selection writes the
reference start/duration automatically; no typed timestamps are required.
References stay between 3 and 30 seconds. Large recordings are read in bins on
the server; the browser does not decode the entire recording to draw it.

In Listen & refine, choose Edit / splice on any take (or Splice good parts
together). Drag over a useful phrase, audition Play selection, and Add selection
to assembly. Choose another take and repeat. Drag pieces to reorder or use the
arrows; Trim changes a piece, Remove only removes it from the assembly, and Undo
reverses piece edits. Preview assembly renders only those cuts. Save combined
take creates a new PCM16 WAV and result manifest with the original edit recipe.
Reopen assembly restores the individual pieces. Browser-local drafts survive
refresh. Originals are read-only and no GPU model or H3 workflow is invoked.

Cut boundaries are rounded to samples at 24 kHz. Optional 5 ms edge fades reduce
clicks without overlapping clips or changing duration. Cut between words when
possible; fades cannot repair chopped syllables. Browser selection playback is
an audition aid; the rendered assembly preview and saved WAV use identical
sample-based cuts and fades. Play one source at a time to avoid overlapping audio.

Limits: 50 pieces, five minutes total; H3 export still allows at most 15 seconds.
Preview WAVs are cached by source fingerprint and edit recipe under
`previews` in the data folder. Saved edits live under output with the other takes.
No automatic cleanup deletes owner audio. This is sequential phrase assembly,
not a multitrack mixer or transcript-aligned editor.

Verification: 24 Python checks pass (including sample order, exact lengths,
source preservation, fade edges, invalid bounds and path rejection). Both
`node tools/voice_studio/test_ui.cjs` and
`node tools/voice_studio/test_wave_editor.cjs` pass. Browser checks covered actual
waveform dragging, zoom, selection playback, adding two sources, moving pieces,
Undo, trimming via slider, preview, saving and draft reload. A 4.602875-second
Synthetic splice demo was saved from two synthetic source takes. Reference
waveform drag updated a 4.56-second excerpt without typing timestamps.

Saved clip library: select a phrase on the waveform, name it, and choose Save selection to clip library. Each clip is a permanent independent WAV plus metadata in output, listed separately without the recent-takes limit. Add saved clips repeatedly to a new file, drag pieces to reorder, trim placements, preview, and Save new file. Removing a placement leaves its saved clip intact. This is sequential phrase composition; clips snap together without overlap. No workflow is generated.

## Chatterbox Turbo local comparison (2026-09-29)
Installed separately at D:/VoiceStudio/.venv-chatterbox; Qwen was the live studio engine during this comparison. Test runner: compare_local_voices.py, publisher: publish_voice_comparison.py. Uses only the existing synthetic setup reference; no personal recordings or uploads. Same plain and repeated-vowel lines in Qwen and Turbo, plus a Turbo-only [chuckle] line. Offline inference from downloaded weights; Chatterbox watermark retained. No automatic workflows or service changes.
Chatterbox package 0.1.7, transformers 5.2.0, PyTorch/torchaudio 2.11.0+cu130 (deliberately overrides upstream torch 2.6 pins for RTX 5070 Ti support). Gradio is omitted because this experiment uses the Python API. Frozen packages and model revision recorded in D:/VoiceStudio/checks/chatterbox-environment.txt and chatterbox-model.json; model revision 749d1c1a46eb10492095d68fbcf55691ccf137cd.
Five final mono PCM16 24 kHz WAVs and timing manifests: D:/VoiceStudio/checks/voice-comparison. Local listening page: http://127.0.0.1:8790/voice-comparison.html . Generation after loading: Qwen 7.36–8.36 seconds; Turbo 0.88–1.39 seconds. Turbo peak allocated GPU memory ~3.04 GiB; Qwen ~4.09 GiB. This is a small functional comparison, not a quality ranking or personal-voice benchmark.
D: is exFAT with 1 MiB allocation units; small Python files have large physical overhead. Initial Turbo run failed on disk-full during Numba cache creation. Removing redundant cached torch downloads recovered 14.6 GiB; retry generated all three Turbo clips. Optional removal of ten abandoned installer temporary directories was blocked by automatic policy and was not performed. Never remove user media to make space.

## Chatterbox as the default studio engine (2026-09-29)
New dialogue now defaults to Chatterbox Turbo. Dialogue has a model selector, four common sound buttons (Laugh, Chuckle, Sigh, Gasp), and More sounds (Cough, Clear throat, Groan, Sniff, Shush). Buttons insert editable cues at the cursor. Native sound tags stay in the same synthesis phrase; explicit pause/speed/pitch/volume controls remain local DSP and separate phrase boundaries. No emotion-exaggeration or free-form instruction controls are exposed for Turbo.
Turbo is English-only and requires more than five seconds of reference audio; save a 6–15 second performance for best usability. Saved references are reused directly and transcripts are unnecessary for Turbo. Qwen remains selectable for other languages and shorter references. Unknown engines, unsupported tags, and incompatible target languages are rejected before GPU use. Short saved references produce an actionable validation message.
Each generation receives a fresh recorded random seed, so Generate again yields another candidate instead of an intentionally fixed repetition. Result metadata records engine and seed. Refine dialogue restores the take's engine; older unlabelled generated takes restore Qwen. Engine selection is saved with the browser draft. Existing source audio, presets, edited clips, and workflows remain unchanged. Video workflow creation remains explicit after listening.
The service runs Turbo workers in the isolated .venv-chatterbox, Qwen workers in the original environment. Workers run offline and exit after each take to release GPU memory. Both produce the same mono 24 kHz PCM16 output for waveform editing and H3.

## Reconnection review and usability fixes (2026-09-29)
Two independent review passes found the Chatterbox -> saved WAV -> editing -> explicit H3 path connected. Fixed: Refine dialogue preserves the current video scene draft; all saved takes remain available with text/name/voice search; native take players load on demand; Start new file resets only the draft with Undo; takes longer than 15 seconds offer Trim for video and start an undoable fresh arrangement; short reference compatibility is shown beside the engine before generation; audio delivery now streams HTTP byte ranges for seeking.
Verified with the existing synthetic Chatterbox result: independent saved clip remains usable after removal of a temporary source copy; repeated clip composition exports byte-identical audio to H3 guide and final CreateVideo; 24 fps and original workflow hashes preserved. Evidence: D:/VoiceStudio/checks/reconnection-review.json. Temporary test workflow was generated only in a test directory. No production H3 render was performed; lip-sync quality remains a visual review step.
Focused verification: 14 engine/direction/editing/H3 tests plus 2 HTTP tests, three JavaScript checks, browser history search and new-file/Undo check, and live 206 partial-audio response. No personal audio was synthesized or uploaded during this review.

## Native tools verification (2026-09-30)

Actual synthetic-reference generations passed for Turbo, Original, Multilingual V2
(French) and voice conversion, including nondefault native parameters. Browser
checks saved a new durable performance, restored conversion bounds and preserved
language/seed through reload. Direct MP4 import was extracted successfully.
23 focused Python tests and three JavaScript checks passed. All 23 language
tokenizers initialized with socket connections blocked, including Chinese mapping
and its cached segmenter. Optional Hebrew diacritization and Russian stress
annotation packages are absent; native tokenizer fallback uses supplied text.
Evidence: `D:/VoiceStudio/checks/native-tools-verification.json` and
`native-tokenizer-verification.json`. No personal recordings were generated in
these tests, and no new H3 render was launched.
