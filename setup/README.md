# Phòng Ban AI – cài sang máy khác

Thư mục này chứa toàn bộ Phòng Ban AI: các agent `aid-*` của OpenClaw (cấu hình, luật, lịch sử), nhà máy video, 2 uploader, công cụ.
Giải nén **đúng vào `D:\PhongBanAI`** (cẩn thận đừng để lồng thành `D:\PhongBanAI\PhongBanAI`). Mọi đường dẫn đã sửa sẵn theo vị trí này.

**Chọn 1 trong 2 cách:**

| Máy đích | Dùng |
|---|---|
| Chưa cài OpenClaw | **Cách A** – `setup\A_cai_moi.ps1` |
| Đã có OpenClaw, đang chạy agent riêng, muốn **giữ nguyên** | **Cách B** – `setup\B_gop_vao_openclaw_co_san.ps1` |

Không chắc máy thuộc loại nào? Chạy `powershell -ExecutionPolicy Bypass -File D:\PhongBanAI\setup\A_cai_moi.ps1 -GuardOnly`. Lệnh này chỉ kiểm tra, không cài gì. Nếu máy đã có OpenClaw, nó báo dừng và chỉ sang Cách B.

## Cấu trúc
- `openclaw\` – thư mục OpenClaw (trước là `C:\Users\AnhLapTrinh\.openclaw`). Không có cache, tmp, tools.
- `video-factory\` – nhà máy video (trước là `D:\01.Project\04_Nha_May_San_Xuat_Video`), không mang video/job cũ.
- `uploaders\facebook`, `uploaders\youtube` – 2 project đăng bài.
- `tools\aid-sheet` (script Sheet + đăng bài), `tools\rclone` (rclone.exe), `tools\ffmpeg` (ffmpeg.exe, ffprobe.exe).
- `secrets\` – **để trống**. Trên máy mới anh tự đặt key Google Sheet và `rclone.conf` vào đây.
- `setup\` – `A_cai_moi.ps1`, `B_gop_vao_openclaw_co_san.ps1`, `install.ps1` (tên cũ, chạy Cách A), `approvals.json` (quyền chạy lệnh của agent), `lib\` (script phụ cho Cách B), danh sách gói Python.

## 🔒 Gói này KHÔNG chứa token/khóa
Em đã gỡ hết thông tin bí mật khỏi bản này: token bot Telegram, khóa API model, token gateway, key Google Sheet, Sheet ID cũ, `rclone.conf`, token và client secret YouTube, token Facebook, khóa Pexels/OpenAI/HeyGen/Voice, cùng khóa thiết bị và phiên ghép nối trong `openclaw\state\openclaw.sqlite`.
Các bản sao lưu `openclaw.json.bak*` có token cũng đã xóa. Lịch sử hội thoại vẫn giữ nguyên (đã quét, không có token).
Có thể nén bình thường, nhưng vẫn nên đặt mật khẩu vì trong gói còn lịch sử chat và nội dung kinh doanh.

> ⚠️ **Một bot Telegram chỉ được chạy trên 1 máy.** Nếu dùng lại @YOUR_TELEGRAM_BOT thì phải tắt nó ở máy cũ trước (`openclaw gateway stop` trên máy cũ), nếu không 2 máy sẽ giành tin nhắn của nhau. Cách khác là tạo bot mới ở @BotFather cho máy mới.

---

## Cách A – Máy chưa có OpenClaw
Cách này cài mới toàn bộ: Python, Node, OpenClaw, rồi dùng `D:\PhongBanAI\openclaw` làm thư mục OpenClaw của máy.

1. **Tắt OpenClaw trên máy cũ** (nếu dùng chung bot Telegram).
2. Giải nén vào `D:\PhongBanAI`.
3. Mở PowerShell (**Run as Administrator**) và chạy:
   ```
   powershell -ExecutionPolicy Bypass -File D:\PhongBanAI\setup\A_cai_moi.ps1
   ```
   (`setup\install.ps1` cũ vẫn chạy được, nó gọi sang file này.)

   Script sẽ:
   - **dừng lại ngay** nếu máy đã có `%USERPROFILE%\.openclaw` (hoặc `OPENCLAW_STATE_DIR`) không phải của PhongBanAI, và chỉ sang Cách B. Muốn cài đè thì thêm `-Force`; khi đó thư mục cũ được đổi tên thành `.openclaw.old-<ngày>`, không bị xóa, nhưng agent cũ sẽ không chạy nữa;
   - cài Python 3.12 và Node 24 nếu thiếu;
   - cài `openclaw@2026.10.3`, thư viện Python, `npm install` cho video-factory;
   - tạo lại `.venv_align`;
   - sửa đường dẫn `python.exe` theo máy mới;
   - tạo junction `%USERPROFILE%\.openclaw → D:\PhongBanAI\openclaw`;
   - liệt kê các token/khóa còn thiếu;
   - khi anh gõ YES: cài và bật gateway, rồi áp `approvals.json`.
4. Điền token/khóa theo mục **Điền lại thông tin bí mật** bên dưới. Có 2 bot Telegram: `etl-ceo-bot` và `default`.
5. Kiểm tra: `openclaw status`, `openclaw agents list`, rồi nhắn thử @YOUR_TELEGRAM_BOT.

---

## Cách B – Máy đã có OpenClaw, chỉ thêm PhongBanAI
Cách này giữ nguyên OpenClaw, Node, cấu hình và **mọi agent đang có** của máy đó. Script chỉ **thêm** 8 agent `aid-*` (aid-coordinator, aid-content, aid-visual, aid-video, aid-qa, aid-publisher, aid-cskh-zalo, aid-cskh-messenger). Không thêm `main`, không thêm `etl-*`.

**Không chạy Cách A trên máy này.**

1. Giải nén vào `D:\PhongBanAI`.
2. Mở PowerShell và **xem trước** (không ghi gì):
   ```
   powershell -ExecutionPolicy Bypass -File D:\PhongBanAI\setup\B_gop_vao_openclaw_co_san.ps1 -DryRun
   ```
   Lệnh này in danh sách agent đang có, những gì sẽ thêm, và kết quả kiểm tra hợp lệ (`openclaw config patch --dry-run`).
   - Nếu báo **trùng tên agent** thì script dừng và không ghi gì. Gửi màn hình cho em.
   - Nếu báo trùng tài khoản Telegram `etl-ceo-bot`, chạy lại với tên khác: `-TelegramAccountId phongbanai-bot`.
3. Gộp thật:
   ```
   powershell -ExecutionPolicy Bypass -File D:\PhongBanAI\setup\B_gop_vao_openclaw_co_san.ps1
   ```
   Script sẽ:
   - tìm OpenClaw của máy (`OPENCLAW_STATE_DIR` hoặc `%USERPROFILE%\.openclaw`). Nếu không có thì dừng và chỉ sang Cách A;
   - cảnh báo nếu OpenClaw khác bản `2026.10.3`. Script **không** tự nâng cấp;
   - **sao lưu** `openclaw.json` thành `openclaw.json.bak-truoc-phongbanai-<ngày-giờ>`, và lưu approvals thành `exec-approvals.bak-truoc-phongbanai-<ngày-giờ>.json` trong cùng thư mục;
   - cài thư viện Python, `npm install` video-factory, `.venv_align`. Không đụng Node/OpenClaw. Bỏ qua bước này bằng `-SkipDeps`;
   - thêm vào cấu hình, chỉ **thêm**, không sửa khóa cũ:
     - 8 agent `aid-*`, workspace `D:\PhongBanAI\openclaw\workspaces\<id>`, agentDir `D:\PhongBanAI\openclaw\agents\<id>\agent` (lịch sử hội thoại vẫn nằm trong PhongBanAI);
     - tài khoản Telegram `etl-ceo-bot` (token **trống**, đang **tắt**) và binding `etl-ceo-bot → aid-coordinator`;
     - provider model `9router` (khóa trống), nếu máy chưa có;
   - kiểm tra lại (`config validate` + so sánh danh sách agent trước/sau). Nếu agent cũ bị đổi gì thì **tự khôi phục** bản sao lưu;
   - thêm quyền chạy lệnh (exec approvals) cho `aid-video` (node, python, ffmpeg, ffprobe) và `aid-coordinator` (chỉ `aid_sheet.py add|list|get|set`). Agent cũ giữ nguyên quyền. Bỏ qua bằng `-SkipApprovals`;
   - hỏi **YES** rồi mới chạy `openclaw gateway restart`, sau đó in `openclaw agents list --bindings`.
4. Điền token theo mục **Điền lại thông tin bí mật**. Ở Cách B chỉ cần bot `etl-ceo-bot` và (nếu máy chưa có) khóa `9router`.
5. Kiểm tra: `openclaw agents list --bindings` phải thấy cả agent cũ và `aid-*`. Bot cũ của máy vẫn trả lời như trước, và @YOUR_TELEGRAM_BOT trả lời bằng aid-coordinator.

**Lưu ý Cách B:**
- OpenClaw sẽ tự thêm vài khóa để giữ agent cũ làm mặc định: `agents.ownership: explicit`, `agents.defaults.systemAgent`, `talk.agentId`, và binding `telegram *` cho agent cũ. Đây là cách nó "ghim" agent cũ, nên bot cũ vẫn trả lời như trước.
- Nếu máy đang dùng kiểu 1 bot (token đặt ở `channels.telegram.botToken`), script thêm `accounts.default` trống để bot cũ vẫn dùng token cũ.
- Nếu `openclaw.json` của máy có ghi chú (JSON5), OpenClaw ghi lại file qua `config patch` nên ghi chú có thể mất. Bản sao lưu vẫn còn nguyên.
- Kênh Zalo không gộp. `commands.ownerAllowFrom` và danh sách người được duyệt lệnh qua Telegram của máy đó cũng giữ nguyên.
- **Hoàn tác:** chép bản `openclaw.json.bak-truoc-phongbanai-*` đè lại `openclaw.json`, chạy `openclaw approvals set --file <exec-approvals.bak-truoc-phongbanai-...json>`, rồi `openclaw gateway restart`.

---
## Điền lại thông tin bí mật (dùng cho cả Cách A và Cách B)
Sau khi điền xong, chạy kiểm tra:
- Cách A: `python D:\PhongBanAI\setup\check_secrets.py`
- Cách B: `python D:\PhongBanAI\setup\check_secrets.py --config %USERPROFILE%\.openclaw\openclaw.json --tg-account etl-ceo-bot`

Các mục 3–7 (Google Sheet, rclone, YouTube, Facebook, video-factory) nằm trong `D:\PhongBanAI`, làm giống nhau cho cả 2 cách. Nếu gateway đang chạy thì khởi động lại: `openclaw gateway restart`.

### 1. Token bot Telegram

> **Cách B:** cấu hình nằm ở `openclaw.json` của máy đó (thường là `%USERPROFILE%\.openclaw\openclaw.json`), không phải trong `D:\PhongBanAI\openclaw`. Chỉ có **1** bot cần điền: tài khoản `etl-ceo-bot` (hoặc tên anh đặt bằng `-TelegramAccountId`). Tài khoản này đang **tắt** (`enabled=false`), điền token xong phải bật lên:
> ```
> openclaw config set channels.telegram.accounts.etl-ceo-bot.botToken "TOKEN_BOT_CEO"
> openclaw config set channels.telegram.accounts.etl-ceo-bot.enabled true --strict-json
> openclaw gateway restart
> ```
> Không đụng tới bot cũ của máy đó. Bot `default` bên dưới là của Cách A, Cách B bỏ qua.

**Cách A** – `D:\PhongBanAI\openclaw\openclaw.json`:
Có 2 tài khoản bot, lấy token ở @BotFather (`/mybots` → chọn bot → API Token, hoặc `/revoke` để cấp token mới):
- `channels.telegram.accounts.etl-ceo-bot.botToken`: bot "Em Tro Ly CEO" (@YOUR_TELEGRAM_BOT), nối với agent **aid-coordinator**.
- `channels.telegram.accounts.default.botToken`: bot mặc định, nối với agent **main** (nhiều khả năng là @YOUR_DEFAULT_BOT).

Điền bằng lệnh:
```
openclaw config set channels.telegram.accounts.etl-ceo-bot.botToken "TOKEN_BOT_CEO"
openclaw config set channels.telegram.accounts.default.botToken "TOKEN_BOT_MAC_DINH"
```

### 2. Khóa API model – `openclaw\openclaw.json`
- Chỉ có 1 nhà cung cấp: **9router** (`https://9router.anhlaptrinh.vn/v1`). Điền `models.providers.9router.apiKey`:
  `openclaw config set models.providers.9router.apiKey "KHOA_9ROUTER"`
- Cách B: nếu máy đó đã có sẵn provider `9router` thì script giữ nguyên, không cần điền lại.
- Token gateway (chỉ Cách A) đang để trống. Tạo mới bằng: `openclaw doctor --generate-gateway-token`. Cách B dùng token gateway sẵn có của máy đó.

### 3. Google Sheet (sổ duyệt video) – tạo mới
1. Tạo Google Sheet mới, đặt tên tab là **`aid_video`**. Dòng 1 là tiêu đề cột: `Tiêu đề | Caption | Link video | Facebook | YouTube | Link bài | Ghi chú`.
2. Trong Google Cloud Console: bật **Google Sheets API**, tạo **Service Account**, tạo khóa JSON. Lưu file thành `D:\PhongBanAI\secrets\googlesheetcn.json`.
3. Bấm **Share** trên Sheet và thêm email của service account (dạng `...@...iam.gserviceaccount.com`) với quyền **Editor**.
4. Copy Sheet ID (đoạn giữa `/d/` và `/edit` trong link) vào `D:\PhongBanAI\tools\aid-sheet\aid_sheet.config.json`, mục `"sheet_id"`. Chỉ cần sửa ở đúng chỗ này, script và agent đều đọc từ đây.
5. Thử: `python D:\PhongBanAI\tools\aid-sheet\aid_sheet.py list`.

### 4. Google Drive (rclone) – nơi tải video lên
```
D:\PhongBanAI\tools\rclone\rclone.exe config --config D:\PhongBanAI\secrets\rclone.conf
```
Chọn `n` (new remote), đặt tên **`gdrive`**, loại `drive`, scope `drive`, rồi đăng nhập Google trên trình duyệt. Thư mục video trên Drive là `PhongBanAI-Video`.
Thử: `D:\PhongBanAI\tools\rclone\rclone.exe --config D:\PhongBanAI\secrets\rclone.conf lsd gdrive:`

### 5. YouTube – `uploaders\youtube\.env`
1. Google Cloud Console → bật **YouTube Data API v3** → tạo OAuth Client ID loại **Desktop app** (hoặc Web, redirect `http://localhost:8080/`).
2. Điền `YOUTUBE_CLIENT_ID=` và `YOUTUBE_CLIENT_SECRET=` trong `uploaders\youtube\.env`.
3. Trong thư mục `D:\PhongBanAI\uploaders\youtube`, chạy `python scripts\dang_nhap_youtube.py`. Script in ra link cấp quyền; mở link và đăng nhập đúng kênh. Sau đó copy giá trị `code=` trên thanh địa chỉ, dán vào `YOUTUBE_OAUTH_CODE=` và chạy lại lệnh. Khi xong sẽ có `tokens\token_youtube_oauth.json`; lúc đó xóa giá trị `YOUTUBE_OAUTH_CODE`.

### 6. Facebook – `uploaders\facebook\.env`
- `PAGE_ACCESS_TOKEN=`: Page Access Token của fanpage (`PAGE_ID` đã có sẵn). App Facebook cũ đã bị xóa, nên cần tạo app mới và cấp các quyền `pages_manage_posts`, `pages_read_engagement`.
- `TELEGRAM_BOT_TOKEN=`: token bot dùng để báo kết quả đăng Facebook (có thể dùng lại token bot ở mục 1).

### 7. Nhà máy video – `video-factory\.env`
- `PEXELS_API_KEY=` (bắt buộc, dùng để lấy video nền). Lấy ở https://www.pexels.com/api/.
- Không bắt buộc, chỉ cần khi dùng: `OPENAI_API_KEY=` (giọng OpenAI TTS), `HEYGEN_API_KEY=` (avatar HeyGen), `VOICE_API_KEY=` (Voice AI). Giọng mặc định hiện nay là edge-tts miễn phí, không cần khóa.

### 8. Zalo (agent aid-cskh-zalo)
**Cách B không gộp kênh Zalo** (cần cài plugin zalouser và đăng nhập QR). Agent aid-cskh-zalo vẫn được thêm nhưng chưa nối kênh nào; kênh này đang ở trạng thái PENDING, khi cần thì báo em làm riêng.
Cách A: phiên đăng nhập Zalo không mang theo. Nếu cần dùng thì đăng nhập lại: `openclaw channels login --channel zalouser --account zalo-1` (làm tương tự với `zalo-2`) rồi quét QR.

## Ghi chú
- Cách A: OpenClaw dùng thư mục `%USERPROFILE%\.openclaw`; ở đây nó là junction trỏ sang `D:\PhongBanAI\openclaw`. Em không dùng biến `OPENCLAW_STATE_DIR`: theo tài liệu OpenClaw, state đặt ngoài thư mục home bị coi là "isolated state" và không quản lý được dịch vụ gateway.
- `openclaw\backups`, `openclaw\logs`, file `*.bak*` và lịch sử hội thoại (SQLite) vẫn giữ đường dẫn cũ. Đó là lịch sử, không ảnh hưởng việc chạy.
- Các agent `etl-*` được chép nguyên trạng, nhưng `tools\etl-video-runner` không mang theo, nên etl-video sẽ không render được ở máy mới.
- Skill cũ trong `openclaw\workspace\skills` còn nhắc `/root/Apps/...` và `.venv_align/bin/python` (đường dẫn VPS Linux). Trên Windows, venv nằm ở `.venv_align\Scripts\python.exe`.
