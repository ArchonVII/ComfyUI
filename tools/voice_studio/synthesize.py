"""One-shot worker: process exit frees GPU memory for H3."""
import argparse
import json
import os
from pathlib import Path
from core import write_json
import direction


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('job')
    args = parser.parse_args()
    job = json.loads(Path(args.job).read_text(encoding='utf-8'))
    engine = job.get('engine', 'qwen')
    parts = [{'kind':'speech','text':'Recorded performance','controls':direction.controls(job.get('controls'))}] if engine=='chatterbox-vc' else direction.parse(job['text'], job.get('controls'), engine=engine)
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    import torch
    import soundfile as sf
    import random
    import numpy as np
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA is unavailable in Voice Studio; check the NVIDIA driver.')
    torch.set_num_threads(8)
    voice_prompt = None
    if engine == 'chatterbox-turbo':
        from chatterbox.tts_turbo import ChatterboxTurboTTS
        model = ChatterboxTurboTTS.from_local(job['model'], device='cuda')
        model.prepare_conditionals(job['reference'],norm_loudness=job.get('native',{}).get('norm_loudness',True))
    elif engine == 'chatterbox':
        from chatterbox.tts import ChatterboxTTS
        model = ChatterboxTTS.from_local(job['model'], device='cuda')
        model.prepare_conditionals(job['reference'],exaggeration=job['native']['exaggeration'])
    elif engine == 'chatterbox-multilingual':
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        model = ChatterboxMultilingualTTS.from_local(job['model'], device='cuda')
        model.prepare_conditionals(job['reference'],exaggeration=job['native']['exaggeration'])
    elif engine == 'chatterbox-vc':
        from chatterbox.vc import ChatterboxVC
        model = ChatterboxVC.from_local(job['model'],device='cuda')
        model.set_target_voice(job['reference'])
    else:
        from qwen_tts import Qwen3TTSModel
        model = Qwen3TTSModel.from_pretrained(job['model'], device_map='cuda:0',
                                         dtype=torch.bfloat16, attn_implementation='sdpa')
        text = job.get('transcript', '').strip()
        voice_prompt = model.create_voice_clone_prompt(ref_audio=job['reference'], ref_text=text or None,
                                                   x_vector_only_mode=not bool(text))
    for number, variant in enumerate(job['variants'], start=1):
        seed = variant['seed']
        torch.manual_seed(seed)
        random.seed(seed)
        np.random.seed(seed)
        print(f'Generating take {number} of {len(job["variants"])}', flush=True)
        render_take(job, parts, model, voice_prompt, Path(variant['output']), sf)


def render_take(job, parts, model, voice_prompt, output, soundfile):
    engine = job['engine']
    part_folder = output.with_suffix('.parts')
    part_folder.mkdir(exist_ok=False)
    clips = []
    for index, part in enumerate(parts):
        if part['kind'] == 'pause':
            clips.append(part['seconds'])
            continue
        print(f'Generating section {index + 1} of {len(parts)}', flush=True)
        if engine.startswith('chatterbox'):
            if engine=='chatterbox-vc':
                generated=model.generate(job['performance_audio'])
            elif engine=='chatterbox-multilingual':
                generated=model.generate(part['text'],language_id=job['language_id'],**job['native'])
            else:
                generated=model.generate(part['text'],**job.get('native',{}))
            audio = generated.squeeze().cpu().numpy()
            sample_rate = model.sr
        else:
            audio, sample_rate = model.generate_voice_clone(
                text=part['text'], language=job.get('language', 'English'),
                voice_clone_prompt=voice_prompt, max_new_tokens=2048)
            audio = audio[0]
        raw, processed = part_folder / f'{index:02d}-raw.wav', part_folder / f'{index:02d}-processed.wav'
        soundfile.write(raw, audio, sample_rate, subtype='FLOAT')
        direction.process(raw, processed, part['controls'])
        clips.append(processed)
    timeline = direction.assemble(clips, output)
    for timing, part in zip(timeline, parts):
        timing.update(part)
    write_json(output.with_suffix('.timing.json'), timeline)
    print(json.dumps({'output': str(output), 'sample_rate': 24000,
                      'duration': timeline[-1]['end']}), flush=True)


if __name__ == '__main__':
    main()
