# Voice Studio Windows rebuild checks

The surviving app expected its Python environments, models and user files under
the removed D: drive. The rebuilt install uses a separate app-data directory and
Python 3.12 environments. The installed RTX 5070 Ti reported CUDA available with
Torch and torchaudio 2.11.0+cu130. Chatterbox's published package pins Torch to
2.6 for Python 3.12, so setup overrides those two packages as a matched pair.
[Chatterbox package release](https://pypi.org/project/chatterbox-tts/0.1.7/)

Large model downloads stalled on this machine with both the Hugging Face Xet
client and the client's whole-file HTTP transfer. An HTTPS byte-range request
to the publisher returned the expected range of a pinned model file. A second
request resumed a partially written range and matched the corresponding bytes
in a checksum-verified file. Setup uses 32 MiB ranges to bound the response
buffer and preserve work between runs. It moves a model file into place only
after matching the publisher's SHA-256.
[Pinned Turbo model files](https://huggingface.co/ResembleAI/chatterbox-turbo/tree/749d1c1a46eb10492095d68fbcf55691ccf137cd)

Both the installed Turbo setup and the full setup ran again against existing
weights and verified them. Chrome exercised an empty voice library, direct import of a
synthetic Windows speech recording, automatic selection, waveform loading,
saving a voice and generating a new take. Generation status remained visible
on a different tab. The resulting 2.96-second WAV was mono PCM16 at 24 kHz,
played in Chrome, and supported a seekable byte range. The import and save
flow also worked at 390 pixels wide.

The isolated test instance used the installed app files, CUDA environments
and model folders. Each mode produced a 24 kHz WAV from the synthetic voice.

| Mode | WAV duration |
| --- | ---: |
| Chatterbox Turbo | 2.96 s |
| Chatterbox Original | 2.80 s |
| Chatterbox Multilingual V2, French | 4.72 s |
| Chatterbox voice conversion | 2.96 s |
| Qwen | 2.64 s |

The existing H3 workflow export tests ran with fixtures. Live H3 video
rendering remains unverified.
