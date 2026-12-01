# PhongBanAI dựng video quay thô

PhongBanAI hiện có hai đường chạy:

1. **Production/OpenClaw**: nhận brief, tạo nội dung, lấy cảnh, render và đăng
   theo queue hiện có.
2. **Raw Editor** (`raw-editor/`): nhận một video người nói, nhận transcript
   từng từ, đề xuất đoạn cắt, cho chỉnh tay rồi xuất MP4 dọc.

Raw Editor được tách riêng để video cá nhân vẫn dùng được khi không có tài
khoản, bot Telegram hay AutoSocial. Hai đường chạy chỉ chia sẻ các công cụ
local (FFmpeg và faster-whisper); việc đăng mạng xã hội không nằm trong editor.

## So với Video Edit Kit

| Khả năng | Video Edit Kit | PhongBanAI Raw Editor |
|---|---|---|
| Nhận transcript từng từ | Whisper.cpp b5454 với model large-v3-turbo Q5 | faster-whisper 1.2.1 trên CPU, mặc định model small |
| Chọn đoạn và cắt | Luồng talking-head dùng transcript và mẫu dựng | Gợi ý theo quy tắc; chọn trực tiếp trên lời nói hoặc sửa mốc |
| Phụ đề, chữ, zoom, motion | HyperFrames 0.9.6 + GSAP 3.14.2 | Cùng phiên bản; layout dọc cố định, đồ họa chữ chuyển động |
| Cảnh trám | Có công cụ tìm cảnh qua AutoSocial hoặc Pexels | Nhập ảnh/video từ máy rồi chọn mốc; CLI gợi ý mốc nếu cung cấp asset |
| Lệnh dựng | Có thể giao dự án theo mẫu cho AI | Ô lệnh tiếng Việt cho các thao tác dựng phổ biến, lưu trực tiếp vào dự án |
| Ghép người lên nền | Lớp `camera.matte` khi dùng mẫu cần tách người | Nhập clip người nói, đặt góc, tùy chọn tiếng và lớp VP9-alpha tạo bởi HyperFrames |
| Tạo người dẫn từ ảnh | Tích hợp các dịch vụ tạo video AI theo tài khoản người dùng | Tùy chọn HeyGen Avatar 6 từ ảnh và giọng đọc, có mô tả cử chỉ |
| Editor | Node.js ESM, HTML/CSS/JS thuần, project JSON | Python HTTP, HTML/CSS/JS thuần, schema riêng |
| Nhận diện gương mặt | MediaPipe Tasks Vision 0.10.21 | Chưa tích hợp MediaPipe; cắt khung 9:16 theo tâm |
| Tài khoản/cloud | Editor local; website, mẫu và các tích hợp có điều kiện riêng | Không cần tài khoản cho dựng và render |

Đối chiếu mã Video Edit Kit: `editor/lib/hf.mjs` chốt phiên bản HyperFrames;
`editor/lib/whisper.mjs` chốt engine và model Whisper; `editor/ui/face-scan.js`
gọi MediaPipe Face Landmarker từ thư viện vendored. `editor/package.json` còn
khai báo `@anthropic-ai/sdk` cho tích hợp AI tùy chọn. Cả hai bộ dùng FFmpeg
và ffprobe để xử lý và đọc thông tin media. PhongBanAI dùng cùng HyperFrames
với Kit nhưng giữ một engine nhận giọng là `faster-whisper`:

```json
{"words":[{"word":"xin","start":0.2,"end":0.45}]}
```

## Để agent OpenClaw gọi editor

Adapter đã có để agent `aid-video` gọi trên máy chạy Raw Editor:

```powershell
py -3.12 .\tools\production\raw_edit.py --video C:\input\raw.mp4 --language vi
```

Lệnh trả về `id`, `project`, `transcript` và URL editor trên chính máy đó.
Agent có thể đọc `project.json`, dùng lệnh `plan` để lưu thay đổi hoặc giao
URL cho người dùng sửa. Bản thư mục hiện tại không có `openclaw/`, nên chưa
đăng ký lệnh này với cấu hình `aid-video` hay bot Telegram. Để xuất qua CLI:

```powershell
.\raw-editor\.venv\Scripts\python.exe .\raw-editor\server.py render --project 'ID_DU_AN'
```

Kết quả được kiểm tra tự động: video H.264 1080x1920, audio AAC, khung hình
30 fps, thời lượng khớp timeline giữ lại và FFmpeg đọc lại không lỗi.

## Không phụ thuộc nền tảng

Để chia sẻ phần dựng video thô, sao chép `Mo-Dung-Video-Tho.bat`,
`raw-editor/` (mã nguồn và file lock) và tùy chọn `tools/production/raw_edit.py`.
Máy mới cần Python 3.12, Node.js 22+, FFmpeg/ffprobe và mạng để cài thư viện,
Chrome headless và tải model lần đầu. Nhận giọng và dựng sau khi cài chạy trên
máy. Xem [hướng dẫn cài và chuyển dự án](raw-editor/README.md).

Nếu muốn tạo người dẫn AI từ một bức ảnh, bật riêng [HeyGen Avatar 6](raw-editor/README.md#tạo-người-dẫn-từ-ảnh-và-giọng-đọc)
với khóa API của anh. Nếu đã có clip người dẫn, ghép và tách nền trực tiếp
trong editor mà không cần tài khoản dịch vụ.

Khóa `TOKEN_CODEX_API_KEY` hiện chỉ phù hợp với bước tạo ảnh qua máy chủ Codex
đang cấu hình; nó không phải khóa video/avatar. Bản thử từ mô tả dùng ảnh Codex
→ Piper → Ditto cục bộ để tạo khẩu hình và chuyển động đầu, sau đó Raw Editor
ghép MP4. Muốn cử chỉ tay/toàn thân như video tham chiếu cần một nhà cung cấp
avatar/video có API video (ví dụ HeyGen Avatar 6) hoặc một GPU/model lớn hơn.
