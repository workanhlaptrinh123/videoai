from pathlib import Path
import subprocess,json,hashlib,wave
base=Path(r'C:\PhongBanAI\video-factory');out=base/'output/ai-course-20261023-184131-v2';mp4=out/'ai-course-20261023-184131-v2.mp4';ff=r'C:\PhongBanAI\tools\ffmpeg\ffmpeg.exe';probe=r'C:\PhongBanAI\tools\ffmpeg\ffprobe.exe'
def run(args):
 r=subprocess.run(args,capture_output=True,text=True,encoding='utf8',errors='replace');
 if r.returncode:raise RuntimeError(r.stderr)
 return r
p=json.loads(run([probe,'-v','error','-show_format','-show_streams','-of','json',str(mp4)]).stdout);(out/'ffprobe.json').write_text(json.dumps(p,indent=2),encoding='utf8')
d=run([ff,'-v','error','-i',str(mp4),'-f','null','-']);(out/'full-decode-check.txt').write_text('PASS exit 0\n'+d.stderr,encoding='utf8')
run([ff,'-y','-v','error','-i',str(mp4),'-vn','-ac','1','-ar','24000',str(out/'audio-evidence.wav')])
a=run([ff,'-hide_banner','-i',str(mp4),'-af','silencedetect=noise=-40dB:d=0.15,volumedetect','-vn','-f','null','-']);(out/'audio-analysis.txt').write_text(a.stderr,encoding='utf8')
times=[0,1.5,2.966667,3,4.5,5.966667,6,8,9.966667];frames=out/'frames';frames.mkdir(exist_ok=True)
for i,t in enumerate(times):
 f=frames/f'frame-{i+1:02d}-{t:.3f}s.jpg';run([ff,'-y','-v','error','-ss',str(t),'-i',str(mp4),'-frames:v','1','-q:v','2',str(f)])
args=[ff,'-y','-v','error']
for i,t in enumerate(times):args+=['-i',str(frames/f'frame-{i+1:02d}-{t:.3f}s.jpg')]
filt=';'.join(f'[{i}:v]scale=324:576[v{i}]' for i in range(9))+';'+''.join(f'[v{i}]' for i in range(9))+'xstack=inputs=9:layout=0_0|324_0|648_0|0_576|324_576|648_576|0_1152|324_1152|648_1152[v]'
run(args+['-filter_complex',filt,'-map','[v]','-frames:v','1','-q:v','2',str(out/'contact-sheet.jpg')])
run([ff,'-y','-v','error','-i',str(mp4),'-frames:v','1',str(out/'thumbnail.png')])
(out/'contact-sheet-times.txt').write_text('Row-major timestamps (seconds): '+str(times),encoding='utf8')
sha=hashlib.sha256(mp4.read_bytes()).hexdigest();(out/'SHA256.txt').write_text(sha+'  '+mp4.name+'\n',encoding='utf8')
v=next(s for s in p['streams'] if s['codec_type']=='video');aud=next(s for s in p['streams'] if s['codec_type']=='audio');assert (v['width'],v['height'])==(1080,1920);assert abs(float(p['format']['duration'])-10)<.1;assert int(v['nb_frames'])==300
summary={'job_id':'ai-course-20261023-184131','version':'v2','state':'RENDERED_AWAITING_POST_RENDER_QA','mp4':str(mp4),'sha256':sha,'bytes':mp4.stat().st_size,'duration':float(p['format']['duration']),'width':v['width'],'height':v['height'],'fps':v['r_frame_rate'],'video_frames':v['nb_frames'],'video_codec':v['codec_name'],'audio_codec':aud['codec_name'],'audio_duration':aud.get('duration'),'audio_channels':aud['channels'],'full_decode':'PASS','hyperframes_check':'PASS: 0 errors, 0 warnings; no console errors; 0 layout issues / 9 samples','timeline':'0-3 / 3-6 / 6-10','post_render_qa':'PENDING_AID_QA','contact_sheet':str(out/'contact-sheet.jpg'),'credits_used':0,'notes':['Exact named revision4 prepared assets pinned; mutable upstream manifest had advanced to revision5, not used.','HyperFrames extracted 300/300 source video frames; keyframe warnings did not reduce coverage.','One bottom uppercase text pill; no duplicate subtitles; authentic approved logo.']}
(out/'verification-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(summary,ensure_ascii=False,indent=2))
