"""Explicit owner-approved Piper master; one synthesis invocation, native measured sentence chunks."""
import json,re,wave,subprocess,hashlib,os
from pathlib import Path

def prepare_piper_master(script,cache,folder,output):
 from piper import PiperVoice
 from production_cache import ROOT,sha,copy_asset
 from audio_master import align,write_srt
 from prepare_video import duration
 from aid_production import approval_receipt
 outbox=ROOT.parent/'openclaw/workspaces/aid-coordinator/outbox'
 source=outbox/f"{script['job_id']}-{script['version']}-script.json"
 if not source.is_file():
  prior=sorted(outbox.glob(f"{script['job_id']}-v*-script.json"), key=lambda path: path.name)
  source=prior[-1] if prior else source
 if not source.is_file():
  raise ValueError('Coordinator script snapshot missing for Piper voice authorization')
 owner_id = os.environ.get('PBAI_APPROVAL_OWNER_ID', '').strip()
 message_id = os.environ.get('PBAI_APPROVAL_MESSAGE_ID', '').strip()
 if not owner_id or not message_id:
  raise ValueError('PBAI_APPROVAL_OWNER_ID and PBAI_APPROVAL_MESSAGE_ID are required')
 auth=approval_receipt(source,owner_id,message_id)
 if not auth['text'].startswith('chốt giọng này'):
  raise ValueError('Piper master requires genuine voice authorization msg559')
 if not script['job_id'].startswith('cat-tuong-yen-phong-20261114-'):
  raise ValueError('Piper rollout scoped to approved campaign')
 text=' '.join(s['voice'].strip() for s in script['scenes'])
 model=ROOT/'models/piper/vi_VN-vais1000-medium.onnx'
 def build(work):
  voice=PiperVoice.load(str(model))
  chunks=list(voice.synthesize(text))
  sentences=re.split(r'(?<=[.!?])\s+',text)
  if len(chunks)!=len(sentences):
   raise ValueError('Native Piper chunk/sentence mapping ambiguous; refusing guessed timing')
  cues=[];cursor=0
  with wave.open(str(work/'master.wav'),'wb') as wav:
   wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(chunks[0].sample_rate)
   for chunk,sentence in zip(chunks,sentences):
    end=cursor+len(chunk.audio_int16_bytes)/(chunk.sample_rate*2)
    wav.writeframes(chunk.audio_int16_bytes);cues.append((cursor,end,sentence));cursor=end
  subprocess.run(['ffmpeg','-v','error','-y','-i',str(work/'master.wav'),'-c:a','libmp3lame','-b:a','96k',str(work/'voice.mp3')],check=True,capture_output=True,timeout=60)
  write_srt(work/'voice.srt',cues)
  (work/'sentence-timing.json').write_text(json.dumps(cues,ensure_ascii=False),encoding='utf-8')
  return {'duration':duration(work/'voice.mp3'),'alignment':'Piper native sentence sample counts; no estimated distribution','model_sha256':sha(model)}
 work,meta,hit=cache.get('piper-approved-master-v1',[text,sha(model)],build)
 dest=folder/'input/voice-master.mp3'
 copy_asset(work/'voice.mp3',dest);copy_asset(work/'voice.srt',folder/'input/voice-master.srt')
 cues=json.loads((work/'sentence-timing.json').read_text(encoding='utf-8'))
 seconds=duration(dest);effective,local=align(script,cues,seconds)
 receipts=[]
 for i,(scene,scues) in enumerate(zip(effective['scenes'],local),1):
  write_srt(folder/f'input/voice-{i}.srt',scues)
  receipts.append(dict(scene=i,engine='piper',tts_engine='piper',voice='piper:vi_VN-vais1000-medium',rate='native',duration=scene['end']-scene['start'],audio_mode='audio-master-v1',master_sha256=sha(dest),tempo=1,fallback=True,subtitle_timing=meta['alignment'],voice_authorization=auth))
 receipt=dict(schema=1,audio_mode='audio-master-v1',engine='piper',voice='piper:vi_VN-vais1000-medium',rate='native',raw_audio=str(dest),raw_sha256=sha(dest),duration_seconds=seconds,approved_voice_sha256=hashlib.sha256(text.encode()).hexdigest(),cache_hit=hit,audio_processing='Single master; MP3 encoding only; no padding/tempo changes',alignment=meta['alignment'],model_sha256=sha(model),voice_authorization=auth,original_content_approval_message='548',commercial_usage_terms='APPROVED_BY_OWNER 23/10/2026')
 (output/'audio-master-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf-8')
 (folder/'effective-script.json').write_text(json.dumps(effective,ensure_ascii=False,indent=2),encoding='utf-8')
 return effective,receipts
