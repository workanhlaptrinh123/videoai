# PhongBanAI

PhongBanAI là bộ công cụ dựng video chạy trên Windows, gồm hai luồng:

- **Raw Editor**: nhập video thô, nhận transcript từng từ, cắt đoạn vấp/lặp/im
  lặng, tạo phụ đề, chữ nhấn, zoom, cảnh trám, chỉnh tay và xuất MP4 dọc.
- **Người dẫn ảo và Telegram**: nhận mô tả hoặc kịch bản tiếng Việt, tự chọn
  phong cách chữ/màu/chuyển cảnh, tạo chân dung hư cấu, Piper đọc lời và Ditto
  tạo khẩu hình cùng chuyển động đầu. Plugin Telegram đưa yêu cầu của chủ bot
  vào đúng luồng này; không cần gõ `/taovideo` nếu tin nhắn là một brief dựng
  video đủ chi tiết.

## Cấu trúc

```text
raw-editor/       máy chủ editor, renderer, pipeline transcript và avatar
openclaw-video/   plugin OpenClaw cho Telegram
video-factory/    các script HyperFrames/FFmpeg cho pipeline sản xuất
tools/            công cụ workflow, sheet và theo dõi job
uploaders/        tài liệu và dependency cho tích hợp Facebook/YouTube
setup/            công cụ di chuyển của gói OpenClaw cũ
```

## Chạy Raw Editor

Yêu cầu Python 3.12, Node.js 22+ và FFmpeg/ffprobe trong `PATH`. Từ thư mục
`raw-editor` chạy:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Sau đó từ thư mục gốc chạy `Mo-Dung-Video-Tho.bat`. Editor mở tại
`http://127.0.0.1:8183/`. Xem [raw-editor/README.md](raw-editor/README.md) để
biết cách nhập video, dùng lệnh tiếng Việt, tạo người dẫn và render.

Các script production và di chuyển gói OpenClaw cũ cần cấu hình bổ sung.
Xem [setup/README.md](setup/README.md) nếu anh đang chuyển một hệ thống cũ.

## Kết nối Telegram/OpenClaw

Xem [openclaw-video/README.md](openclaw-video/README.md). Plugin cần OpenClaw
2026.11.4+, một tài khoản Telegram và Raw Editor đã cài. Cấu hình đường dẫn
tuyệt đối tới `raw-editor` và `accountId` trong `plugins.entries`.

Ví dụ tin nhắn:

```text
Tạo video 30 giây có người dẫn ảo giới thiệu bánh nếp Bếp của Mẹ.
```

Hoặc dán thẳng một brief có cảnh, nền, chữ và hiệu ứng; plugin sẽ tự nhận diện
đây là yêu cầu dựng người dẫn ảo. Người dẫn hiện tại là nhân vật hư cấu, có
khẩu hình, mắt và chuyển động đầu; cử chỉ tay/toàn thân cần một provider avatar
video riêng như HeyGen.

## Khóa và dữ liệu riêng

Repo này không chứa khóa API, token Telegram, ảnh/video khách hàng, model,
virtualenv, job render hay MP4 mẫu. Đặt `PBAI_CODEX_API_KEY` trong môi trường
của tiến trình editor nếu muốn tạo lời thoại hoặc ảnh người dẫn từ mô tả.
Nếu dùng tính năng HeyGen tùy chọn, chép `raw-editor/.env.example` sang
`raw-editor/.env` rồi điền khóa của anh trên máy.

Các bước tạo ảnh/lời thoại dùng khóa Codex đã cấu hình cục bộ. Piper, Ditto,
FFmpeg và transcript được xử lý trên máy; không tự tải video khách hàng lên
cloud.

## Kiểm tra nhanh

```powershell
node --check .\openclaw-video\index.mjs
python -m py_compile .\raw-editor\server.py .\raw-editor\generate_video.py
```

Chi tiết về pipeline video thô nằm trong [VIDEO-EDIT-RAW.md](VIDEO-EDIT-RAW.md).
