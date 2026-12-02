# Video audio

Voiceover cho video được tạo qua `voice_ai_tts.py`. Helper hỗ trợ trực tiếp
GiongAI (`https://api.giongai.cloud/v1`, header `xi-api-key`) và vẫn tương
thích endpoint proxy Bearer cũ. Cấu hình nằm trong file `.env` của project và
không được đưa vào source, metadata hoặc HTML composition.

```bash
python3 scripts/voice_ai_tts.py \
  --input input/full-script.txt \
  --output input/voiceover_vi.mp3 \
  --metadata-output input/voiceover_vi_speech_meta.json \
  --env ../raw-editor/.env
```

Sau khi tạo audio, dùng Whisper/HyperFrames để tạo timestamp trước khi dựng
caption:

```bash
npx hyperframes transcribe input/voiceover_vi.mp3
```

`voice_ai_tts.py` chờ request bất đồng bộ hoàn tất, tải MP3 về máy và ghi
metadata đã loại temporary URL. Nếu API báo voice không tồn tại, cần chọn
`GIONGAI_VOICE_ID` có trong catalog của GiongAI.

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
  --env ../raw-editor/.env
```

Mặc định project dùng giọng ElevenLabs `pNInz6obpgDQGcFmaJgB` với model
`eleven_v3`, ngôn ngữ `Vietnamese` và biến `GIONGAI_API_KEY` cùng
`GIONGAI_BASE_URL` trong `.env`. Các biến `VOICE_API_*` cũ vẫn được đọc dự phòng.
Có thể ghi đè từng giá trị bằng tham số CLI tương ứng.
