"""Create a NEW audio-guided H3 workflow; never write over saved workflows."""
import copy
import json
import shutil
import uuid
from pathlib import Path
from core import h3_frames, probe


def export(audio, runtime, image=None, prompt='', export_id=None):
    export_id = export_id or audio.stem
    if Path(export_id).name != export_id:
        raise ValueError('Invalid export name.')
    audio_name = export_id + '.wav'
    runtime = Path(runtime)
    base = runtime / 'runtime/user/default/workflows/agent/47 - MiniMax H3 Native I2V.json'
    graph = json.loads(base.read_text(encoding='utf-8'))
    graph['id'] = str(uuid.uuid4())
    frames = h3_frames(probe(audio))
    nodes = graph['nodes']
    by_type = {n['type']: n for n in nodes}
    cond = by_type['MiniMaxH3ImageToVideo']
    audio_vae = next(n for n in nodes if n['type'] == 'VAELoader' and 'audio' in str(n['widgets_values']))
    guider = by_type['BasicGuider']
    create = by_type['CreateVideo']
    # Frame counts and audio guides are calculated on H3's 24 fps time axis.
    # Do not inherit a playback speed edited in the source template.
    create['widgets_values'][0] = 24.0
    new_id = max(n['id'] for n in nodes) + 1
    load = dict(id=new_id, type='LoadAudio', pos=[-1000, 1150], size=[400, 180], flags={}, order=0, mode=0,
                inputs=[dict(name='audio', type='COMBO', widget={'name': 'audio'}, link=None)],
                outputs=[dict(name='AUDIO', type='AUDIO', links=[])],
                properties={'Node name for S&R': 'LoadAudio'},
                title='Cloned dialogue — exact audio used in final MP4',
                widgets_values=[f'voice-studio-{audio_name}'])
    guide = dict(id=new_id + 1, type='MiniMaxH3AddGuide', pos=[-400, 1000], size=[400, 240],
                 flags={}, order=0, mode=0, properties={'Node name for S&R': 'MiniMaxH3AddGuide'},
                 title='Guide H3 with dialogue at frame zero', widgets_values=[0],
                 inputs=[dict(name=name, type=kind, link=None) for name, kind in
                         [('positive', 'CONDITIONING'), ('vae', 'VAE'), ('audio_vae', 'VAE'),
                          ('latent', 'LATENT'), ('image', 'IMAGE'), ('audio', 'AUDIO')]] +
                        [dict(name='frame_idx', type='INT', link=None, widget={'name': 'frame_idx'})],
                 outputs=[dict(name='positive', type='CONDITIONING', links=[])])
    nodes.extend([load, guide])

    def link(source, slot, target, name):
        target_slot = next(i for i, inp in enumerate(target['inputs']) if inp['name'] == name)
        old = target['inputs'][target_slot].get('link')
        if old is not None:
            graph['links'] = [item for item in graph['links'] if item[0] != old]
            for n in nodes:
                for out in n.get('outputs', []):
                    out['links'] = [item for item in (out.get('links') or []) if item != old]
        key = max([item[0] for item in graph['links']] + [0]) + 1
        graph['links'].append([key, source['id'], slot, target['id'], target_slot, source['outputs'][slot]['type']])
        source['outputs'][slot]['links'] = (source['outputs'][slot].get('links') or []) + [key]
        target['inputs'][target_slot]['link'] = key

    link(cond, 0, guide, 'positive')
    link(cond, 1, guide, 'latent')
    link(audio_vae, 0, guide, 'audio_vae')
    link(load, 0, guide, 'audio')
    link(guide, 0, guider, 'conditioning')
    link(load, 0, create, 'audio')
    cond['widgets_values'][0] = ('The person in the source image speaks the supplied audio dialogue with natural '
                                  'facial motion and matching mouth movements. Preserve appearance and framing.')
    if prompt.strip():
        cond['widgets_values'][0] += '\n' + prompt.strip()
    if image is not None:
        image = Path(image)
        image_name = f'voice-studio-{export_id}-{uuid.uuid4().hex[:8]}{image.suffix.lower()}'
        image_dest = runtime / 'runtime/input' / image_name
        image_dest.parent.mkdir(parents=True, exist_ok=True)
        with image_dest.open('xb') as target:
            target.write(image.read_bytes())
        by_type['LoadImage']['widgets_values'][0] = image_name
    cond['widgets_values'][3] = frames
    cond['title'] = f'H3 speaking video — {frames} frames / {frames / 24:.2f} seconds'
    by_type['VAEDecode']['title'] = 'Decode speaking video'
    by_type['SaveVideo']['widgets_values'][0] = f'voice_studio/{export_id}'
    for n in nodes:
        if n['type'] == 'Note':
            n['widgets_values'] = [('Source image and visual direction are already selected. ' if image else 'Choose your source image. ') + 'Dialogue is already selected in LoadAudio. '
                'The audio guide conditions H3; mouth synchronization quality needs visual review. '
                'The final MP4 uses the original cloned dialogue, not regenerated audio. '
                'Duration was calculated from the WAV at 24 fps. This is a NEW workflow; workflow 47 is unchanged.']
    graph['last_node_id'] = new_id + 1
    graph['last_link_id'] = max(item[0] for item in graph['links'])
    graph['extra'] = copy.deepcopy(graph.get('extra', {}))
    graph['extra']['agent_workflow'] = {'slug': audio.stem, 'generated_by': 'tools/voice_studio/h3.py',
                                       'mode': 'audio_guided_image_to_video'}
    graph['extra']['voice_studio'] = {'audio': audio.name, 'frames': frames, 'lip_sync_verified': False}
    # LoadAudio's picker lists only the input directory itself, not subfolders.
    destination = runtime / 'runtime/input' / f'voice-studio-{audio_name}'
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise ValueError('H3 audio export already exists; refusing to overwrite it.')
    shutil.copy2(audio, destination)
    workflow = base.parent / f'Voice Studio - {export_id} - speaking.json'
    with workflow.open('x', encoding='utf-8') as out:
        json.dump(graph, out, indent=2)
    return str(workflow)
