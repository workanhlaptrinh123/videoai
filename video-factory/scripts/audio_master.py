"""Opt-in pilot audio master. No fallback, audio filters, padding, tempo or guessed alignment."""
import copy
import json
import re
from pathlib import Path

VOICE = 'vi-VN-NamMinhNeural'
RATE = '+5%'
MODE = 'audio-master-v1'


def normalized(text):
    return re.sub(r'\s+', '', text)


def align(script, cues, seconds):
    """Require exact source cue coverage and scene boundaries; fail closed on ambiguity."""
    if not 5 <= seconds <= 60:
        raise ValueError('Measured master duration outside 5-60 seconds')
    voices = [normalized(s['voice']) for s in script['scenes']]
    expected = ''.join(voices)
    if ''.join(normalized(c[2]) for c in cues) != expected:
        raise ValueError('Master subtitles do not exactly cover approved voice text')
    positions, cursor, previous = [0], 0, 0.0
    for a, b, text in cues:
        if a < previous - .001 or b <= a or b > seconds + .05:
            raise ValueError('Invalid master subtitle timing')
        cursor += len(normalized(text))
        positions.append(cursor)
        previous = b
    boundaries, cursor = [0], 0
    for text in voices:
        cursor += len(text)
        if cursor not in positions:
            raise ValueError('Scene boundary has no exact edge SentenceBoundary cue; revise approved punctuation or provide word alignment')
        boundaries.append(positions.index(cursor))
    effective = copy.deepcopy(script)
    effective['duration'] = seconds
    local = []
    for i, scene in enumerate(effective['scenes']):
        lo, hi = boundaries[i:i+2]
        start = 0.0 if i == 0 else cues[lo][0]
        end = seconds if i == len(voices)-1 else cues[hi][0]
        if end <= start:
            raise ValueError('Empty master-aligned scene')
        scene['start'], scene['end'] = start, end
        local.append([(a-start, b-start, text) for a, b, text in cues[lo:hi]])
    return effective, local


def write_srt(path, cues):
    from prepare_video import _srt_time
    Path(path).write_text('\n\n'.join(f'{i}\n{_srt_time(a)} --> {_srt_time(b)}\n{text}'
                                     for i, (a, b, text) in enumerate(cues, 1)) + '\n', encoding='utf-8')


def prepare_master(script, cache, folder, output):
    # Owner msg559 explicitly replaces NamMinh for this campaign; approved text remains frozen.
    if script.get('job_id', '').startswith('cat-tuong-yen-phong-20261114-'):
        from piper_master import prepare_piper_master
        return prepare_piper_master(script, cache, folder, output)
    from prepare_video import _edge_tts, captions, duration
    from production_cache import copy_asset, sha
    if script.get('voice', VOICE) != VOICE or script.get('rate', RATE) != RATE:
        raise ValueError('Audio master requires raw edge NamMinh +5% only')
    # Read approved text verbatim. No pronunciation rewrite, synthesized transcript, or fallback.
    text = ' '.join(s['voice'].strip() for s in script['scenes'])
    work, meta, hit = cache.get('tts-audio-master-v1', [text, VOICE, RATE],
                               lambda target: _edge_tts(text, VOICE, RATE, target))
    dest = folder / 'input/voice-master.mp3'
    copy_asset(work / 'voice.mp3', dest)
    copy_asset(work / 'voice.srt', folder / 'input/voice-master.srt')
    seconds = duration(dest)
    effective, local = align(script, captions(folder / 'input/voice-master.srt'), seconds)
    receipts = []
    for i, (scene, cues) in enumerate(zip(effective['scenes'], local), 1):
        write_srt(folder / f'input/voice-{i}.srt', cues)
        receipts.append(dict(scene=i, engine='edge-tts', tts_engine='edge-tts', voice=VOICE,
                             rate=RATE, duration=scene['end']-scene['start'], audio_mode=MODE,
                             master_sha256=sha(dest), tempo=1, fallback=False))
    receipt = dict(schema=1, audio_mode=MODE, engine='edge-tts', voice=VOICE, rate=RATE,
                   raw_audio=str(dest), raw_sha256=sha(dest), duration_seconds=seconds,
                   approved_voice_sha256=__import__('hashlib').sha256(text.encode('utf-8')).hexdigest(),
                   cache_hit=hit, audio_processing='NONE', alignment='exact SentenceBoundary coverage',
                   attempts=json.loads((work / 'attempts.json').read_text()),
                   commercial_usage_terms='APPROVED_BY_OWNER 23/10/2026')
    (output / 'audio-master-receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    (folder / 'effective-script.json').write_text(json.dumps(effective, ensure_ascii=False, indent=2), encoding='utf-8')
    return effective, receipts


def effective_script(script, workspace, manifest):
    if manifest.get('audio_mode') != MODE:
        return script
    effective = json.loads((Path(workspace) / 'effective-script.json').read_text(encoding='utf-8'))
    # Timeline alone may change. No text, metadata, or asset-selection changes allowed.
    original, measured = copy.deepcopy(script), copy.deepcopy(effective)
    original.pop('duration', None); measured.pop('duration', None)
    for data in (original, measured):
        for scene in data['scenes']:
            scene.pop('start', None); scene.pop('end', None)
    if original != measured:
        raise ValueError('Effective timeline changed approved content')
    return effective
