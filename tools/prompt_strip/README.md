# Strip Character Details

Paste an image or video generation prompt, click **Strip character details**, and click **Copy** to reuse the updated text. The local model removes names, ages, physical traits, clothing, and facial expressions while keeping generic subjects, actions, props, and scene and camera directions.

> Close-up of Mara, a freckled woman in a red coat, lifting a lantern on a foggy pier. Slow dolly in.

becomes

> Close-up of a woman lifting a lantern on a foggy pier. Slow dolly in.

## Run on Windows

Use Python 3, PowerShell 7.4 or newer, and Ollama on PATH. Download the public model once with `ollama pull qwen3.5:4b`. From the repository root, run the launcher.

```powershell
pwsh -File .\tools\prompt_strip\launch.ps1
```

The launcher opens [the editor](http://127.0.0.1:8792/) in your browser. It starts Ollama in local-only mode when a local Ollama server is unavailable. The app sends edits to the installed model over loopback and keeps prompts in memory. ComfyUI does not need to be running. Compare the result with the original before reusing it. The model can miss a character detail or drop an unrelated modifier.

- [Ollama model](https://ollama.com/library/qwen3.5:4b)
- [Ollama chat API](https://docs.ollama.com/api/chat)
