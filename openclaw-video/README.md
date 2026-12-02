# Tạo video PhongBanAI trong Telegram

Trong chat riêng với bot OpenClaw, nhắn yêu cầu tạo video bằng tiếng Việt:

```text
Tạo video 30 giây về cách tự học, có người dẫn nói tiếng Việt.
```

Bot báo khi bắt đầu dựng và tự gửi MP4 vào chính cuộc trò chuyện khi xong.
Có thể hỏi `Video xong chưa?` để xem tiến độ hoặc nhắn `Gửi lại video` để nhận lại MP4.

Anh cũng có thể gửi thẳng một bản mô tả dài về giao diện, cảnh, chữ, hiệu ứng
hoặc người dẫn mà không cần mở đầu bằng `Tạo video`. Khi mô tả có đủ chi tiết
dựng video, bot tự đưa vào nhánh người dẫn ảo; ví dụ: `Hướng dẫn chọn size…
người dẫn ảo… bảng S–M–L… phụ đề… chuyển cảnh…`.

Nếu muốn lấy kịch bản trước, nhắn `Viết kịch bản video 20 giây về cách tự học`.
Bot gửi lời đọc, font, bảng màu, nhịp chữ, kiểu chuyển cảnh và cảnh trám gợi ý.
Nhắn `Dựng video theo kịch bản này` để dựng từ bản gần nhất với cùng lời và
phong cách. Có thể gửi ảnh người dẫn hoặc clip minh họa trước bước dựng; bot
chỉ chèn tư liệu phù hợp do anh gửi, không tải clip theo gợi ý.

Để dùng lời thoại có sẵn, gửi:

```text
Làm video 15 giây với MC mặc định.
Kịch bản đọc nguyên văn:
“Xin chào mọi người. Rất vui được gặp các bạn hôm nay.”

Dựng theo phong cách video mẫu:
Chữ nhấn xanh ngọc, phụ đề rõ và chuyển cảnh nhẹ.
```

Có thể chỉ gửi `Kịch bản: ...` nếu không cần tả khung cảnh. Bot giữ phần
lời đọc riêng với phần chỉ dẫn dựng. Mô tả và chỉ dẫn tối đa 4.096 ký tự,
lời đọc tối đa 3.500 ký tự, trong giới hạn một tin nhắn Telegram.
Có thể gửi ảnh với chú thích `Ảnh người dẫn` và clip với chú thích `Video thô`
trước khi nhắn yêu cầu. Gửi mỗi tệp một tin nhắn. Ảnh và clip được dùng một lần
trong 30 phút; nhắn `Bỏ tệp đính kèm` để bỏ tệp đang chờ. Clip minh họa xuất
hiện giữa các ý chính trong một ô cạnh người dẫn; giọng và phụ đề vẫn chạy.
Ghi `cảnh trám toàn màn hình` nếu muốn đoạn minh họa lấp hết khung.

Để dựng chính người nói và giọng trong clip, gửi `Video thô` rồi nhắn:

```text
Dựng clip này, giữ giọng gốc.
```

Bot dựng theo nhịp lời, thêm chữ mở, chữ nhấn và đổi góc cận. Anh có thể
ghi thêm `nhịp nhẹ` để bớt chuyển động và tắt tiếng hiệu ứng. Luồng giữ
giọng gốc không cần khóa Codex hoặc runtime tạo avatar.

Các yêu cầu này chỉ chạy trong chat riêng của chủ bot có ID trong `commands.ownerAllowFrom`.
Clip Telegram tối đa 20 MB, ảnh tối đa 8 MB, MP4 gửi về tối đa 49 MB. Máy chạy
OpenClaw cần bật trong lúc dựng. Bot dùng MC AI mặc định của Raw Editor, giọng
Piper Quang Huy và Ditto trên máy. Gửi ảnh người dẫn hoặc ghi `tạo MC mới` trong
mô tả để đổi MC. Ảnh, clip và kịch bản có sẵn được chuyển đến trình dựng. Xem
[hướng dẫn cài Raw Editor](../raw-editor/README.md). Để dùng GiongAI, đặt
`PBAI_TTS_PROVIDER=giongai` cùng `GIONGAI_API_KEY` trong `raw-editor/.env`. Nếu
cần tạo ảnh hoặc lời thoại, Raw Editor dùng khóa Codex đã cấu hình trên máy.

## Gắn vào OpenClaw khác

Yêu cầu OpenClaw 2026.11.4 trở lên, một tài khoản Telegram đã kết nối và Raw
Editor đã cài. Thêm đường dẫn tuyệt đối đến thư mục này vào mảng
`plugins.load.paths`, giữ các đường dẫn hiện có. Thêm cấu hình bên dưới vào
`plugins.entries`, dùng đúng `accountId` và thay đường dẫn cho máy đó:

```json
{
  "phongbanai-video": {
    "enabled": true,
    "hooks": { "allowPromptInjection": false },
    "config": {
      "accountId": "emtroly",
      "rawEditorDir": "C:/PhongBanAI/raw-editor"
    }
  }
}
```

Áp dụng bằng `openclaw config patch --file <bản-vá.json> --dry-run`, sau đó bỏ
`--dry-run` khi đã kiểm tra. Xem trạng thái với
`openclaw plugins inspect phongbanai-video --runtime`. Plugin khởi động Raw
Editor trên cổng 8183 khi cần. Có thể đặt `config.editorPort` nếu cần chạy ở
cổng cục bộ khác, ví dụ `8184`. Nếu muốn tắt, chạy
`openclaw plugins disable phongbanai-video`.
