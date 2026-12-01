# YouTube Auto Uploader

Project tự động đăng video lên YouTube, tách riêng khỏi các bot Fanpage/Facebook để dễ quản lý.

## Chức năng

- Đăng video lên YouTube bằng YouTube Data API v3.
- Đọc cấu hình OAuth từ `.env`.
- Lưu token OAuth trong `tokens/token_youtube_oauth.json`.
- Mặc định dùng queue CSV `data/queue.csv` với trạng thái `PD_YT`.
- Không phụ thuộc vào project `skill_post_fanpage_alt`.

## Cài đặt

```bash
cd /root/Automation/youtube/youtube_auto_uploader
bash scripts/setup_venv.sh
cp .env.example .env
```

Điền các biến `YOUTUBE_*` trong `.env`. Không commit `.env`, token hoặc credential thật.

## Queue CSV

Tạo `data/queue.csv` theo mẫu:

```bash
cp data/queue.example.csv data/queue.csv
```

Các trạng thái:

- `PD_YT`: chờ đăng YouTube.
- `UPLOADING`: đang đăng.
- `POSTED_YT`: đã đăng thành công.
- `ERROR_YT`: lỗi đăng.

## Chạy một lần

```bash
bash scripts/run_once.sh
```

Nếu `YOUTUBE_UPLOAD_ENABLED=false`, script chỉ báo đang tắt và không đăng thật.
