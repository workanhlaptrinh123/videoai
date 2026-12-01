# Facebook Auto Uploader

Project đăng Fanpage/Facebook độc lập bằng Graph API, dùng queue riêng và không phụ thuộc Google Sheet cũ của `skill_post_fanpage_ocp`.

## Chức năng

- Đăng text, ảnh hoặc video lên Fanpage.
- Đọc queue CSV `data/queue.csv` với trạng thái `PD_FB`.
- Mặc định `FACEBOOK_UPLOAD_ENABLED=false` để tránh đăng thật ngoài ý muốn.
- Có thể được gọi bởi `/root/Automation/social_publisher/social_publish_orchestrator`.

## Cài đặt

```bash
cd /root/Automation/facebook/facebook_auto_uploader
bash scripts/setup_venv.sh
cp .env.example .env
```

Điền `PAGE_ID` và `PAGE_ACCESS_TOKEN` trong `.env`. Không commit `.env`.

## Chạy một lần

```bash
bash scripts/run_once.sh
```
