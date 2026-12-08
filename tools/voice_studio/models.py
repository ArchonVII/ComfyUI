"""The model folders used by offline synthesis and populated by setup."""
import argparse
import os
from pathlib import Path


MODELS = {
    'turbo': (
        'chatterbox-turbo', 'ResembleAI/chatterbox-turbo',
        '749d1c1a46eb10492095d68fbcf55691ccf137cd',
        ('ve.safetensors', 't3_turbo_v1.safetensors', 's3gen_meanflow.safetensors',
         'vocab.json', 'merges.txt', 'added_tokens.json', 'special_tokens_map.json',
         'tokenizer_config.json'),
    ),
    'chatterbox': (
        'chatterbox', 'ResembleAI/chatterbox',
        '5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18',
        ('ve.safetensors', 't3_cfg.safetensors', 's3gen.safetensors', 'tokenizer.json',
         've.pt', 's3gen.pt', 't3_mtl23ls_v2.safetensors',
         'grapheme_mtl_merged_expanded_v1.json'),
    ),
    'qwen': (
        'Qwen3-TTS-12Hz-1.7B-Base', 'Qwen/Qwen3-TTS-12Hz-1.7B-Base',
        'fd4b254389122332181a7c3db7f27e918eec64e3',
        ('config.json', 'generation_config.json', 'merges.txt', 'model.safetensors',
         'preprocessor_config.json', 'tokenizer_config.json', 'vocab.json',
         'speech_tokenizer/config.json', 'speech_tokenizer/configuration.json',
         'speech_tokenizer/model.safetensors', 'speech_tokenizer/preprocessor_config.json'),
    ),
}


def data_root():
    default = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'VoiceStudio'
    return Path(os.environ.get('VOICE_STUDIO_ROOT') or default).expanduser().resolve()


def model_for_engine(engine):
    return {'chatterbox-turbo': 'turbo', 'qwen': 'qwen'}.get(engine, 'chatterbox')


def model_folder(root, model):
    return root / 'models' / MODELS[model][0]


def missing_files(root, model):
    folder = model_folder(root, model)
    return [name for name in MODELS[model][3] if not (folder / name).is_file()]


def install(model):
    from huggingface_hub import hf_hub_download, snapshot_download

    root = data_root()
    _, repo, revision, files = MODELS[model]
    destination = model_folder(root, model)
    print(f'Downloading {repo} into {destination}', flush=True)
    snapshot_download(repo_id=repo, revision=revision, allow_patterns=files,
                      local_dir=destination, token=False)
    missing = missing_files(root, model)
    if missing:
        raise RuntimeError(f'Missing files in {repo}: {", ".join(missing)}')
    if model == 'chatterbox':
        # The multilingual tokenizer looks up this dictionary through the hub cache.
        hf_hub_download(repo_id=repo, filename='Cangjie5_TC.json',
                        cache_dir=destination, token=False)
    print(f'{repo} installed.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', choices=MODELS)
    args = parser.parse_args()
    install(args.model)
