# Video audio

Voiceover cho video được tạo qua `voice_ai_tts.py`. Helper hỗ trợ trực tiếp
TạoGiọngAI (`https://api.taogiongai.com/v1`, header `xi-api-key`) và vẫn tương
thích endpoint proxy Bearer cũ. Cấu hình nằm trong file `.env` của project và
không được đưa vào source, metadata hoặc HTML composition.

```bash
python3 scripts/voice_ai_tts.py \
  --input input/full-script.txt \
  --output input/voiceover_vi.mp3 \
  --metadata-output input/voiceover_vi_speech_meta.json \
  --env .env
```

Sau khi tạo audio, dùng Whisper/HyperFrames để tạo timestamp trước khi dựng
caption:

```bash
npx hyperframes transcribe input/voiceover_vi.mp3
```

`voice_ai_tts.py` chờ request bất đồng bộ hoàn tất, tải MP3 về máy và ghi
metadata đã loại temporary URL. Nếu API báo voice không tồn tại, cần chọn
`VOICE_API_VOICE_ID` có trong catalog của Voice AI.

## Chọn provider audio cho helper avatar

`heygen_intro_avatar_plus_audio.py` mặc định dùng Voice AI theo cấu hình project.
Lệnh dưới đây ghi rõ `--audio-provider voice-ai`; nếu cần dùng lại audio HeyGen,
đổi giá trị này thành `--audio-provider heygen`:

```bash
python3 scripts/heygen_intro_avatar_plus_audio.py \
  --audio-provider voice-ai \
  --skip-avatar \
  --slug demo \
  --transcript input/script.txt \
  --intro-script input/intro.txt \
  --audio-out input/voiceover_vi.mp3 \
  --audio-meta-out input/voiceover_vi_meta.json \
  --avatar-out /tmp/demo-avatar.mp4 \
  --avatar-meta-out /tmp/demo-avatar.json \
  --env .env
```

Mặc định project dùng voice clone MiniMax `b2d15d82-ec3b-4e8d-bca7-0afa39c69c56`
với model `speech-2.8-turbo`, ngôn ngữ `Vietnamese` và các biến `VOICE_API_*`
trong `.env`. Có thể ghi đè từng giá trị bằng tham số CLI tương ứng.
