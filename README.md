# PhongBanAI

PhongBanAI là bộ công cụ dựng video chạy trên Windows, gồm hai luồng:

- **Raw Editor**: nhập video thô, nhận transcript từng từ, cắt đoạn vấp/lặp/im
  lặng, tạo phụ đề, chữ nhấn, zoom, cảnh trám, chỉnh tay và xuất MP4 dọc.
- **Người dẫn ảo và Telegram**: nhận mô tả hoặc kịch bản tiếng Việt, tự chọn
  phong cách chữ/màu/chuyển cảnh, dùng MC AI đi kèm app, mặc định đọc lời bằng
  Piper Quang Huy và dùng Ditto tạo khẩu hình cùng chuyển động đầu. MC ảo mở đầu và chốt, xen một
  cảnh minh họa toàn khung ở giữa với lời dẫn và phụ đề liên tục. Plugin Telegram đưa yêu cầu của chủ bot
  vào đúng luồng này; không cần gõ `/taovideo` nếu tin nhắn là một brief dựng
  video đủ chi tiết.

## Cấu trúc

Giao diện và chữ trong video dùng **Be Vietnam Pro SemiBold**. Font được
đóng gói cùng app tại [assets/fonts](assets/fonts) và dùng được khi dựng offline.

```text
raw-editor/       máy chủ editor, renderer, pipeline transcript và avatar
openclaw-video/   plugin OpenClaw cho Telegram
video-factory/    các script HyperFrames/FFmpeg cho pipeline sản xuất
tools/            công cụ workflow, sheet và theo dõi job
uploaders/        uploader Facebook/YouTube tùy chọn
setup/            script cài dependency trên Windows
```

## Đóng gói MC Video

MC Video được phát hành độc lập để EmTroLy ghim theo phiên bản và checksum.
Tạo source archive bằng lệnh sau:

```powershell
python .\tools\package_mc_video.py --version 0.1.0 --output .\mc-video-0.1.0.zip
```

Workflow `MC Video Runtime Release` phát hành các tag dạng `mc-video-v*`.
Resource local, job render và credential không được đưa vào archive.

## Chạy Raw Editor

Yêu cầu Python 3.12, Node.js 22+ và FFmpeg/ffprobe trong `PATH`. Từ thư mục
`raw-editor` chạy:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Sau đó từ thư mục gốc chạy `Mo-Dung-Video-Tho.bat`. Editor mở tại
`http://127.0.0.1:8183/`. Xem [raw-editor/README.md](raw-editor/README.md) để
biết cách nhập video, dùng lệnh tiếng Việt, tạo người dẫn và render.

## Kết nối Telegram/OpenClaw

Xem [openclaw-video/README.md](openclaw-video/README.md). Plugin cần OpenClaw
2026.11.4+, một tài khoản Telegram và Raw Editor đang chạy. Cấu hình đường dẫn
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
virtualenv, job render hay MP4 mẫu. Tạo `raw-editor/.env` từ
`raw-editor/.env.example` trên máy chạy và đặt khóa qua biến môi trường; không
commit file `.env`.

Viết lời thoại hoặc tạo ảnh MC mới dùng khóa Codex đã cấu hình cục bộ. Piper, Ditto,
FFmpeg và transcript được xử lý trên máy; không tự tải video khách hàng lên
cloud.

## Kiểm tra nhanh

```powershell
node --check .\openclaw-video\index.mjs
python -m py_compile .\raw-editor\server.py .\raw-editor\generate_video.py
```

Chi tiết về pipeline video thô nằm trong [VIDEO-EDIT-RAW.md](VIDEO-EDIT-RAW.md).
