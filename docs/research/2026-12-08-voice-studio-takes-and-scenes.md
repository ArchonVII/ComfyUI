# Voice Studio take and scene checks

The installed FFmpeg reported −21.760 LUFS for a synthetic 440 Hz tone and
returned its −70 LUFS floor for silence. The comparison ignores the floor
and attenuates measured takes to the quietest candidate during audition.
[FFmpeg EBU R128 filter](https://ffmpeg.org/ffmpeg-filters.html#ebur128)

An isolated Chrome session used the installed Voice Studio CUDA environments
and models. A batch using synthetic speech produced three different takes.

| Take | Duration | Integrated loudness |
| --- | ---: | ---: |
| A | 2.92 s | −24.860 LUFS |
| B | 2.96 s | −24.436 LUFS |
| C | 3.16 s | −24.723 LUFS |

Chrome played B at approximately 0.952 times its original amplitude,
persisted B as the keeper across reload, and opened the exact WAV in Video.

A named two-line scene used two different synthetic voices. Editing the
first line cleared its approval and blocked approval of its prior take.
Regenerating and keeping a new take for that line preserved the second
line's approved WAV. Both approvals survived reload, and the second
line opened its approved WAV in Video. Fixture checks exercised partial
batch recovery, stale edits and H3 export of the kept WAV.
