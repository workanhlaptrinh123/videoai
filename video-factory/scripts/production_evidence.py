"""Deterministic evidence for independent QA; no semantic QA verdicts.

Laptop port 28/10/2026: Windows puppeteer/chrome paths, numbered-sequence contact sheet (no glob).
"""
import argparse
import array
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

from production_cache import ROOT, sha
from prepare_video import captions
from audio_master import effective_script

sys.path.insert(0, str(ROOT.parent / 'tools' / 'production'))
from aid_workflow import artifact_hash, inspect_video
from process_control import run_owned


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def tool_versions():
    return {p.name: sha(p) for p in [Path(__file__), ROOT/'scripts/review_layout.cjs']}


def ff(arguments, timeout=120):
    return subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-threads', '2',
                           *map(str, arguments)], capture_output=True, check=True, timeout=timeout).stdout


def browser_environment():
    npx = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / 'npm-cache' / '_npx'
    # Prefer the puppeteer-core that ships next to the cached hyperframes@0.8.78.
    modules = sorted(npx.glob('*/node_modules/puppeteer-core/package.json'),
                     key=lambda p: ((p.parents[1] / 'hyperframes').is_dir(), p.stat().st_mtime))
    browsers = sorted((Path.home() / '.cache/hyperframes/chrome').glob('**/chrome-headless-shell.exe'))
    browsers = [p for p in browsers if p.is_file() and os.access(p, os.X_OK)]
    if not modules or not browsers:
        raise ValueError('Installed HyperFrames browser/puppeteer not found; no automatic downloads')
    return dict(os.environ, PHONGBAN_PUPPETEER=str(modules[-1].parent), PHONGBAN_CHROME=str(browsers[-1]))


def validate_layout(frames, placement, logo_required=True):
    errors = []
    for frame in frames:
        if (logo_required and not frame['logoLoaded']) or not frame['fontsLoaded']:
            errors.append('Missing logo/font at %.3fs' % frame['time'])
        logo = frame['logo']
        if logo_required and any(abs(logo[k] - placement[p]) > 1 for k, p in
               [('x', 'left_px'), ('y', 'top_px'), ('width', 'width_px')]):
            errors.append('Logo placement mismatch at %.3fs' % frame['time'])
        for text in frame['text']:
            box = text['rect']
            if text['overflow'] or box['x'] < 0 or box['y'] < 0 or box['x'] + box['width'] > 1080 or box['y'] + box['height'] > 1920:
                errors.append('Text overflow at %.3fs' % frame['time'])
            if logo_required and (box['x'] < logo['x'] + logo['width'] and box['x'] + box['width'] > logo['x']
                    and box['y'] < logo['y'] + logo['height'] and box['y'] + box['height'] > logo['y']):
                errors.append('Text overlaps logo at %.3fs' % frame['time'])
    return sorted(set(errors))


def build_pre(script_path, workspace, manifest_path, output):
    start = time.monotonic()
    output.mkdir(parents=True, exist_ok=True)
    script = json.loads(script_path.read_text(encoding='utf-8-sig'))
    manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    script = effective_script(script, workspace, manifest)
    review_script = workspace / 'effective-script.json' if manifest.get('audio_mode') == 'audio-master-v1' else script_path
    branding = json.loads((ROOT / 'branding/default-logo.json').read_text(encoding='utf-8-sig'))
    expected = artifact_hash(manifest_path)
    errors = []
    if branding.get('enabled', True) and sha(workspace / 'assets/logo.png') != branding['asset_sha256']:
        errors.append('Job logo differs from approved branding')
    subtitles = []
    for i, scene in enumerate(script['scenes'], 1):
        previous = 0
        for a, b, text in captions(workspace / f'input/voice-{i}.srt'):
            if a < previous - .01 or b > scene['end'] - scene['start'] + .05:
                errors.append(f'Subtitle overlap/outside scene {i}')
            previous = b
            subtitles.append(dict(scene=i, start=scene['start'] + a, end=scene['start'] + b, text=text))
    browser = run_owned(['node', str(ROOT / 'scripts/review_layout.cjs'), str(workspace),
                         str(review_script), str(output)], env=browser_environment(), timeout=120,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    browser.check_returncode()
    frames = json.loads((output / 'layout.json').read_text(encoding='utf-8-sig'))['frames']
    errors += validate_layout(frames, branding['placement'], branding.get('enabled', True))
    if not branding.get('enabled', True) and any(f['logo'] is not None for f in frames):
        errors.append('Logo element present despite disabled branding policy')
    columns = min(4, len(frames))
    ff(['-framerate', '1', '-start_number', '0', '-i', str(output / 'layout-%03d.png'), '-vf',
        f'scale=270:480,tile={columns}x{math.ceil(len(frames)/columns)}', '-frames:v', '1',
        '-update', '1', '-y', output / 'layout-contact.jpg'])
    if artifact_hash(manifest_path) != expected:
        errors.append('Inputs changed during evidence collection')
    result = dict(schema=1, tools=tool_versions(), step='pre', ok=not errors, errors=errors, artifact_hash=expected,
                  script=script, subtitles=subtitles, manifest=str(manifest_path),
                  sources=str(manifest_path.parent / 'pexels-sources.json'),
                  footage_contact=str(manifest_path.parent / 'pexels-review-contact-sheet.jpg'),
                  layout_contact=str(output / 'layout-contact.jpg'), frames=frames,
                  source_hashes={name: sha(Path(name)) for name in manifest['files']},
                  elapsed_seconds=round(time.monotonic() - start, 3),
                  limitations=['Browser still previews; independent semantic QA is required.'])
    save(output / 'evidence.json', result)
    return result


def pcm(path):
    values = array.array('h')
    values.frombytes(ff(['-i', path, '-vn', '-ac', '1', '-ar', '4000', '-f', 's16le', 'pipe:1']))
    if sys.byteorder != 'little':
        values.byteswap()
    return values


def correlation(a, b):
    xy = sum(x*y for x, y in zip(a, b))
    xx, yy = sum(x*x for x in a), sum(y*y for y in b)
    return xy / math.sqrt(xx*yy) if xx and yy else 0


def compare_audio(actual, source, offset):
    # Search only codec-sized delay, never a whole-scene offset that hides bad timing.
    best = (-1, 0)
    for shift in range(-240, 241, 4):
        lo = offset + shift
        trim = max(0, -lo)
        a = source[trim::4]
        b = actual[max(0, lo):lo+len(source):4]
        if len(a) != len(b) or not a:
            continue
        score = correlation(a, b)
        if score > best[0]:
            best = (score, shift)
    score, shift = best
    lo = offset + shift
    trim = max(0, -lo)
    pairs = list(zip(source[trim:], actual[max(0, lo):lo+len(source)]))
    # TTS commonly ends in digital silence. Compare the first/last voiced region,
    # not a silent tail whose correlation is undefined even when audio is perfect.
    threshold = max(80, max((abs(a) for a, b in pairs), default=0) * .01)
    voiced = [i for i, (a, b) in enumerate(pairs) if abs(a) >= threshold]
    first, last = (voiced[0], voiced[-1] + 1) if voiced else (0, 0)
    head = pairs[first:min(first+2000, last)]
    tail = pairs[max(first, last-2000):last]
    return dict(correlation=round(score, 5), lag_ms=shift/4,
                source_speech_end_seconds=(last+trim)/4000,
                head_correlation=round(correlation([a for a, b in head], [b for a, b in head]), 5),
                tail_correlation=round(correlation([a for a, b in tail], [b for a, b in tail]), 5))


def logo_evidence(video, logo, placement):
    size = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(logo)],
                                    capture_output=True, text=True, check=True, timeout=15).stdout)['streams'][0]
    width = placement['width_px']
    height = round(width * size['height'] / size['width'])
    small_h = max(1, round(height / 4))
    small_w = round(width / 4)
    reference = ff(['-i', logo, '-vf', f'scale={small_w}:{small_h}', '-frames:v', '1',
                    '-f', 'rawvideo', '-pix_fmt', 'rgba', 'pipe:1'])
    pixels = small_w * small_h
    indexes = [i for i in range(pixels) if reference[4*i+3] >= 250]
    actual = ff(['-i', video, '-vf', f"crop={width}:{height}:{placement['left_px']}:{placement['top_px']}:exact=1,scale={small_w}:{small_h}",
                 '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'])
    differences = [sum(abs(actual[start+3*i+c]-reference[4*i+c]) for i in indexes for c in range(3)) / (len(indexes)*3)
                   for start in range(0, len(actual), pixels*3)]
    return dict(frames_checked=len(differences), max_mean_rgb_error=round(max(differences), 3),
                suspicious_frames=sum(v > 45 for v in differences),
                method='Every encoded frame, approved logo region downsampled; QA reviews appearance separately.')


def build_post(script_path, workspace, manifest_path, output):
    start = time.monotonic()
    output.mkdir(parents=True, exist_ok=True)
    script = json.loads(script_path.read_text(encoding='utf-8-sig'))
    manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    script = effective_script(script, workspace, manifest)
    video = Path(manifest['outputs'][0])
    before = artifact_hash(manifest_path)
    technical = inspect_video(video, script['duration'], output / 'technical')
    errors = list(technical['errors'])
    frames = []
    for i, scene in enumerate(script['scenes']):
        at = scene['start'] + min(1.5, (scene['end']-scene['start'])/2)
        image = output / f'scene-{i+1:02d}.jpg'
        ff(['-ss', at, '-i', video, '-frames:v', '1', '-update', '1', '-y', image])
        frames.append(dict(time=at, image=str(image)))
    # One compact sheet of the per-scene frames (540x960 each) for the single AI QA pass.
    sheet = output / 'scenes-sheet.jpg'
    inputs = [x for f in frames for x in ('-i', f['image'])]
    chains = ''.join(f'[{i}:v]scale=540:960[s{i}];' for i in range(len(frames)))
    stack = ''.join(f'[s{i}]' for i in range(len(frames)))
    graph = chains + (stack + f'hstack=inputs={len(frames)}' if len(frames) > 1 else '[s0]null')
    ff([*inputs, '-filter_complex', graph, '-frames:v', '1', '-update', '1', '-q:v', '3', '-y', sheet])
    count = math.ceil(script['duration'] * 2)
    ff(['-i', video, '-vf', f'fps=2,scale=216:384,tile=6x{math.ceil(count/6)}',
        '-frames:v', '1', '-update', '1', '-y', output / 'timeline-contact.jpg'])
    actual = pcm(video)
    audio = []
    master = manifest.get('audio_mode') == 'audio-master-v1'
    audio_scenes = [dict(start=0)] if master else script['scenes']
    for i, scene in enumerate(audio_scenes, 1):
        source = workspace / ('input/voice-master.mp3' if master else f'input/voice-{i}.mp3')
        result = compare_audio(actual, pcm(source), round(scene['start']*4000))
        audio.append(dict(scene=i, **result))
        if result['correlation'] < .90 or result['head_correlation'] < .80 or result['tail_correlation'] < .80:
            errors.append(f'Scene {i}: encoded audio does not match full source at approved timing')
    branding = json.loads((ROOT / 'branding/default-logo.json').read_text(encoding='utf-8-sig'))
    if branding.get('enabled', True):
        logo = logo_evidence(video, workspace / 'assets/logo.png', branding['placement'])
        if logo['suspicious_frames'] or not logo['frames_checked']:
            errors.append('Logo region differs from approved image; inspect encoded frames')
        # Owner-approved Sheet logo gate (tools/video-logo, msg132): every-frame scan + receipt beside the video.
        # Sheet add-job refuses a video without this receipt, so issue it here and fail the job if it does not pass.
        guard = subprocess.run([sys.executable, r'C:\PhongBanAI\tools\video-logo\logo_guard.py', 'inspect', '--video', str(video)],
                               capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
        try:
            logo['sheet_gate'] = json.loads(guard.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            logo['sheet_gate'] = dict(status='FAIL', error=(guard.stderr or guard.stdout)[-300:])
        if guard.returncode or logo['sheet_gate'].get('status') != 'PASS':
            errors.append('Sheet logo gate failed: ' + str(logo['sheet_gate'].get('error'))[:200])
    else:
        logo = dict(required=False, policy_ref='telegram:-100000000:1')
    if artifact_hash(manifest_path) != before:
        errors.append('Inputs changed during evidence collection')
    ff(['-i', video, '-vn', '-ac', '1', '-ar', '16000', '-y', output / 'audio.wav'])
    result = dict(schema=1, tools=tool_versions(), step='post', ok=not errors, errors=errors, artifact_hash=before,
                  technical=technical, script=script, audio=audio, logo=logo, frames=frames,
                  video=str(video), video_sha256=technical['sha256'],
                  timeline_contact=str(output / 'timeline-contact.jpg'),
                  scenes_sheet=str(sheet),
                  audio_file=str(output / 'audio.wav'), elapsed_seconds=round(time.monotonic()-start, 3),
                  limitations=['Timeline sampled at 2 fps; individual scene screenshots supplied.',
                               'Audio correlation verifies encoded source/timing, not pronunciation or semantics.'])
    save(output / 'evidence.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--step', choices=['pre', 'post'], required=True)
    for flag in ['script', 'workspace', 'manifest', 'output']:
        parser.add_argument('--'+flag, type=Path, required=True)
    args = parser.parse_args()
    build = build_pre if args.step == 'pre' else build_post
    result = build(args.script.resolve(), args.workspace.resolve(), args.manifest.resolve(), args.output.resolve())
    print(json.dumps({'ok': result['ok'], 'errors': result['errors'], 'evidence': str(args.output/'evidence.json')}))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    from winlock import ensure_utf8_mode
    ensure_utf8_mode()
    raise SystemExit(main())
