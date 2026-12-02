# PhongBanAI Raw Editor

Lớp dựng video quay thô chạy **hoàn toàn trên máy**. Nó bổ sung cho pipeline
OpenClaw hiện có, không cần tài khoản AutoSocial, không tải video lên cloud và
không thay đổi các agent đăng bài.

## Quy trình

```text
video gốc
  -> faster-whisper word timestamps
  -> nhận diện từ đệm / câu lặp / khoảng lặng
  -> project.json với đoạn giữ-bỏ
  -> phụ đề, chữ nhấn, zoom, đồ họa, cảnh trám
  -> editor trình duyệt để sửa tay
  -> HyperFrames 0.9.6 + FFmpeg -> MP4 dọc 1080x1920
```

Editor lưu mốc theo **đồng hồ của video gốc**. Khi xuất, renderer ghép các
đoạn `keep: true` trước, sau đó tự đổi mốc phụ đề và hiệu ứng sang timeline mới.

## Cài đặt

Yêu cầu Windows: Node.js 22+, Python 3.12, FFmpeg/ffprobe trong `PATH`.
Nếu PhongBanAI đã có FFmpeg ở `tools/ffmpeg`, pipeline tự dùng bản đó.

Trên máy chưa có các công cụ, có thể cài bằng Windows Package Manager:

```powershell
winget install --id Python.Python.3.12 -e
winget install --id OpenJS.NodeJS.LTS -e
winget install --id Gyan.FFmpeg -e
```

Mở cửa sổ PowerShell mới sau khi cài. Dùng đường dẫn nơi đã giải nén:

```powershell
Set-Location C:\PhongBanAI\raw-editor
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Setup chuẩn bị Chrome headless cho HyperFrames. Lần nhận giọng đầu tiên tải
model `small` của `faster-whisper` vào `raw-editor/models`; lần sau dùng bản
đã tải. Có thể đặt `PBAI_WHISPER_MODEL` thành đường dẫn tới model CTranslate2
đã tải nếu cần chỉ định model khác.

Mở editor:

```powershell
..\Mo-Dung-Video-Tho.bat
```

Editor ở http://127.0.0.1:8183/ tự tạo bản dựng khi nhập video quay người nói.
Có thể xem mẫu hoặc bỏ qua và kéo thả video vào ô **Thả video quay thô**.
Video chính có thể không có tiếng, ví dụ clip quay sản phẩm.
Trong tab **Lời nói**, bấm từ đầu và từ cuối rồi chọn **Giữ phần chọn** hoặc
**Cắt phần chọn**. Các tab chính cho phép sửa đoạn cắt và phụ đề. Chữ nhấn,
zoom, đồ họa, cảnh trám, ghép người nói và **Tải project.json** nằm trong
**Công cụ nâng cao**. Chọn **Xuất MP4** khi xong.
Mỗi dự án nằm trong `raw-editor/jobs/<id>/`. Muốn chuyển để sửa tiếp trên máy
khác, chép cả thư mục dự án vào `jobs/`; JSON chứa mốc và tham chiếu tới media.

## Dựng bằng lệnh tiếng Việt

Nhập một việc trong ô **Trợ lý dựng** và bấm **Gửi lệnh**. Lệnh hợp lệ cập nhật
và lưu dự án. Mốc thời gian tính theo video gốc. Ví dụ:

- `Cắt từ 0 đến 0,5 giây` hoặc `Giữ từ 2 đến 7 giây`.
- `Thêm chữ nhấn "Xin chào" từ 0 đến 2 giây`.
- `Zoom 1,15x từ 1 đến 2 giây` hoặc `Chèn cảnh trám "ten-anh.jpg" từ 1 đến 2 giây`.
- `Tạo phụ đề`, `Cắt khoảng lặng` (làm bản cắt lời nói, gồm từ đệm và cụm lặp) hoặc `Xuất MP4`.

Ô lệnh xử lý các thao tác trên theo quy tắc tại máy; không cần tài khoản AI.
Lệnh tạo phụ đề và cắt theo lời dùng tiếng của video chính.

## Tạo video người dẫn từ mô tả

Ở màn hình đầu, nhập mô tả vào **Tạo video từ mô tả** rồi bấm **Tạo video**.
Ví dụ: `Lợi ích của học lập trình, 20 giây`.
Mở **Thêm ảnh, video hoặc kịch bản** để dùng ảnh người dẫn, thêm cảnh quay
hoặc dán lời thoại. Khi có **Kịch bản đọc nguyên văn**, hệ thống dùng lời anh
nhập; nếu không ghi thời lượng, video dài theo nhịp đọc của kịch bản.
Nếu đang mở một đoạn quay, nhập `Tạo video 30 giây có người dẫn giới thiệu sản phẩm này`
trong **Trợ lý dựng**. PhongBanAI sẽ mở một dự án mới có đoạn quay làm cảnh
minh họa, cùng lời đọc tiếng Việt, phụ đề chỉnh được và MP4 dọc để tải.
Có thể mở **Dùng ảnh hoặc kịch bản có sẵn** ngay trong Trợ lý dựng để chọn
ảnh người dẫn hoặc nhập lời thoại cho cùng đoạn quay đó.

- Độ dài 4–60 giây, mặc định 15 giây. Video dài cần vài phút để tạo.
- Video mới dùng [MC AI mặc định](assets/default-presenter.png) đi kèm app.
  Ảnh người dẫn đính kèm được ưu tiên. Ghi `tạo MC mới` rồi mô tả trang phục
  và bối cảnh để tạo chân dung khác. Viết kịch bản và tạo chân dung mới dùng
  `TOKEN_CODEX_API_KEY`. Anh có thể nhập lời thoại để dựng với MC mặc định
  mà không cần khóa Codex.
  Nếu cài qua EmTroLy, điền khóa Codex và Base URL tại mục **MC Video**. Các
  thiết lập được lưu cục bộ trong `raw-editor/.env`.
- Giọng mặc định là **Piper Quang Huy**, nam miền Bắc. Trình dựng tải model ở
  lần dùng đầu tiên và tổng hợp lời đọc tại máy. Để dùng GiongAI, đặt
  `PBAI_TTS_PROVIDER=giongai`, `GIONGAI_API_KEY` và
  `GIONGAI_BASE_URL=https://api.giongai.cloud/v1` trong `raw-editor/.env`.
  Ditto làm khẩu hình, chuyển động mặt và đầu trên máy.
  Chức năng này tạo video người dẫn trước máy quay; chưa tạo động tác toàn thân.
  Ghi `người dẫn nữ` để tạo chân dung nữ và chọn giọng nữ. Ghi `giọng nam`
  hoặc `giọng nữ` trong mô tả để chọn riêng giọng.
  Ảnh đính kèm dùng giọng mặc định hoặc giọng anh ghi trong mô tả.
- Mặc định video tạo bằng MC ảo dùng bố cục **MC mở đầu → cảnh minh họa toàn
  khung → MC chốt**. Lời dẫn và phụ đề chạy qua cả cảnh minh họa. Cảnh quay
  đính kèm được ưu tiên. Nếu có `PEXELS_API_KEY`, trình dựng tìm một cảnh dọc
  theo lời dẫn và ghi nguồn trong kịch bản dựng. Khi thiếu cảnh phù hợp, trình
  dựng tự vẽ đồ họa tại máy.
  Kế hoạch và cảnh minh họa được lưu trong dự án, có thể sửa ở mục **Cảnh trám**.
  Ghi `cảnh minh họa trong ô` nếu muốn hiện cảnh quay đính kèm ở góc,
  hoặc `không cảnh minh họa` nếu muốn chỉ hiện MC.
  Có thể ghi `nhịp nhẹ`, `không zoom`, `không chữ nhấn` hoặc `không tiếng hiệu ứng`.
- Muốn giữ cử chỉ và giọng trong clip, nhập clip để editor tự dựng. Trên
  Telegram, gửi clip với chú thích `Video thô` rồi nhắn `Dựng clip này, giữ giọng gốc`.
  Luồng này nhận giọng, cắt khoảng lặng và dựng từ clip nguồn; không cần khóa AI.
- Trên Windows, cài runtime vào `%LOCALAPPDATA%\PhongBanAI\presenter-runtime`,
  hoặc đặt `PBAI_PRESENTER_RUNTIME` tới thư mục runtime. Cần checkout
  [Ditto](https://github.com/antgroup/ditto-talkinghead) trong `ditto/` với
  checkpoint PyTorch trong `ditto/checkpoints/`, môi trường Python của Ditto
  trong `ditto-env/`. `setup.ps1` cài thư viện Piper cho Raw Editor. Máy dùng
  bản cũ có thể chạy lại setup để nhận thư viện. Muốn tải sẵn model giọng nam,
  chạy `python install_male_voice.py` trong `raw-editor`. Model
  [Quang Huy của Cake by VPBank](https://huggingface.co/CakeByVPBank/piper-pgl-v4-vi_VN-version39_epoch39)
  phát hành theo MIT. Sau khi tải, giọng đọc chạy offline và không cần API key.
  Nếu muốn dùng giọng nữ Piper, đặt `vi_VN-vais1000-medium.onnx` và
  `vi_VN-vais1000-medium.onnx.json` vào thư mục gốc runtime.

## Ghép người nói lên cảnh chính

Mở **Ghép người nói lên video**, bấm **Nhập video người nói** và chọn clip thứ hai.
Editor đặt clip đó vào góc và có thể lấy tiếng của clip này. Chỉnh góc, mốc và
tiếng bằng các ô bên dưới hoặc gõ `Đặt người nói ở góc trái`. Gõ
`Tách nền người nói` hoặc bấm **Tách nền** để ghép lớp người trong suốt.
Nút **Nền trong suốt** cho phép chuyển lại khung gốc.

Tách nền dùng HyperFrames và model U²-Net Human Segmentation qua ONNX Runtime
trên máy. Lần đầu cần mạng để tải model công khai; clip dài có thể mất vài
phút. Video người nói được giữ tối đa 90 giây mỗi tệp, không tự lặp khi hết.

Khóa `TOKEN_CODEX_API_KEY` của đường production trong PhongBanAI chỉ được
dùng ở `tools/production/make_video.py` để gọi máy chủ Codex tạo ảnh
`cx/gpt-image-2`. Trên tài khoản đã thử, `GET /v1/models` hoạt động,
API tạo ảnh trả kết quả, còn `POST /v1/videos` trả 404.

Luồng **Tạo video từ mô tả** dùng GiongAI hoặc Piper đọc tiếng Việt
và [Ditto](https://github.com/antgroup/ditto-talkinghead) tạo khẩu hình
và chuyển động đầu. Ditto không tạo cử chỉ tay hay chuyển động toàn thân.

## Dùng bộ khung cho nhiều chủ đề

Với video tạo từ mô tả, Codex chọn lời thoại, màu nhấn đủ tương phản, kiểu
chữ xuất hiện, chuyển cảnh và điểm chèn tư liệu theo đề tài. Phụ đề, tiêu đề
và đồ họa dùng **Be Vietnam Pro SemiBold** đi kèm app. Ví dụ, clip pha chế
có thể dùng cam ấm và chữ bật nhẹ, còn clip giới thiệu căn hộ có thể nhấn vàng
và dùng chuyển cảnh mở màn. Chọn **Tải kịch bản
dựng** trong dự án để lấy lời thoại và kế hoạch hình ảnh. Nút **Tải project.json**
lưu cả kiểu dựng đã áp dụng để sửa tiếp.
Ảnh chân dung, giọng đọc và video khẩu hình Ditto đã tạo được cache cục bộ
theo nội dung ở `%LOCALAPPDATA%\PhongBanAI\cache`, nên lần tạo lại cùng người
dẫn và cùng lời thoại không phải chạy lại bước Ditto mất vài phút. Xóa thư mục
này để xóa cache; đặt
`PBAI_DISABLE_CACHE=1` nếu cần chạy không dùng cache.

Nhập chủ đề, thời lượng và điều người xem nên nhớ. Nếu là nội dung cho khách
hàng, thêm các thông tin được phép công bố. Có thể gửi một clip minh họa đúng
ngành. Logo, màu thương hiệu, video quay của công ty và nhạc anh có quyền sử
dụng là tư liệu tùy chọn để phát triển bộ nhận diện; không cần để tạo ngay.
Khi thiếu cảnh quay minh họa, bản dựng dùng đồ họa tạo tại máy. Bước này
không cần API bổ sung. Hiệu ứng âm thanh ngắn cũng được tổng hợp trên máy.

Quy tắc dựng nằm trong [cấu hình nhịp](templates/social-talking-head.json)
và [kiểu chữ/bố cục](templates/social-talking-head.css). Công cụ dựng dùng
cùng HyperFrames, GSAP và FFmpeg sẵn có, không cần tải mẫu hay đăng nhập AutoSocial.

## Tạo người dẫn từ ảnh và giọng đọc

Tính năng tùy chọn dùng [HeyGen Avatar 6](https://developers.heygen.com/docs/models/avatar-6)
để tạo khẩu hình, biểu cảm và cử chỉ theo giọng đọc. Cần **API key HeyGen của
chính anh** và gói API có credit. Không cần avatar ID hay API giọng nói nếu
dùng file giọng đã thu hoặc tổng hợp sẵn. Sao chép `.env.example` thành
`.env` trong `raw-editor` và điền `HEYGEN_API_KEY` tại máy; không gửi khóa
qua chat hoặc đóng gói `.env` khi chia sẻ.

1. Mở dự án → **Tạo người dẫn từ ảnh**. Chọn ảnh PNG/JPG nhìn rõ mặt, vai
   và tay nếu muốn thấy động tác tay; chọn giọng đọc WAV/MP3 vừa thời lượng
   dự án, tối đa 60 giây. Mỗi tệp tối đa 8 MB.
2. Chọn phong cách sản phẩm, bất động sản, ẩm thực, dịch vụ hoặc công nghệ.
   Có thể nhập một cử chỉ riêng, ví dụ “mỉm cười, mở nhẹ một bàn tay”.
3. Xác nhận anh có quyền dùng ảnh và đồng ý gửi ảnh cùng giọng sang HeyGen,
   sau đó bấm **Tạo và ghép người dẫn**. Video trả về được thêm vào dự án.
4. Xem thử để kiểm tra khuôn mặt, tay và khẩu hình. Cử chỉ AI có thể khác
   lời mô tả; nếu cần động tác chính xác, quay và nhập video thật.

Chỉ ảnh và giọng phát biểu của lần tạo avatar được gửi tới HeyGen, cùng
mô tả cử chỉ. Cảnh chính, cảnh trám, phụ đề và bước xuất MP4 chạy trên máy.
Với video khách hàng, chọn ảnh và giọng đã được người đó cho phép. Có thể
dùng **Nhập video người nói** để làm hoàn toàn trên máy và không cần khóa.

## CLI và hợp đồng cho agent

Tạo dự án và nhận giọng không cần mở server:

```powershell
.\.venv\Scripts\python.exe .\server.py prepare `
  --video C:\input\raw.mp4 --language vi --broll C:\assets\scene.jpg
```

Lưu kế hoạch của agent và xuất lại. Tệp kế hoạch có thể chỉ chứa một lớp cần
thay, ví dụ `{"titles":[{"start":0.5,"end":2.5,"text":"Chữ mở đầu"}]}`:

```powershell
.\.venv\Scripts\python.exe .\server.py plan --project 'ID_DU_AN' --file C:\input\plan.json
.\.venv\Scripts\python.exe .\server.py render --project 'ID_DU_AN'
```

OpenClaw có thể gọi wrapper ổn định:

```powershell
py -3.12 ..\tools\production\raw_edit.py `
  --video C:\input\raw.mp4 --language vi
```

Wrapper in một JSON object gồm `id`, đường dẫn `project.json`, transcript và
URL editor. Thêm `--render` để xuất MP4 ngay; mặc định nên để người dùng xem
và sửa đoạn cắt trước.

## Cấu trúc project.json

Các lớp chỉnh sửa dùng chung dạng `{start, end}` theo giây:

- `segments`: `{keep, reason}` — đoạn được giữ hoặc cắt.
- `captions`, `titles`, `graphics`: thêm `text`.
- `zooms`: thêm `scale` từ `1` đến `1.35`, tùy chọn `mode: "cut"` để đổi cận ngay.
- `brolls`: thêm `asset` trỏ tới một phần tử trong `assets`, tùy chọn `mode: "inset"`.
- Với `style: "social-talking-head"`, `graphics[].mode` chọn `point` hoặc
  `takeaway`; `socialSound` bật tiếng nhấn khi xuất.
- `presenter` (tùy chọn): `{asset,start,end,position,voice,transparent}`.
  Asset người nói có bản video gốc và có thể có thêm `matte` WebM trong suốt.
- `source`: file chuẩn hóa và thời lượng; `revision` chống ghi đè bản cũ.

Lệnh `plan` kiểm tra mốc, chống chồng thời gian ở các lớp chỉ hiển thị một mục
và yêu cầu còn ít nhất một đoạn giữ. File kế hoạch có thể kèm `revision` đang
đọc để phát hiện dự án đã thay đổi. Khi dùng CLI, đợi tác vụ của dự án đó trong
editor hoàn thành trước khi sửa hoặc xuất cùng dự án.

## Công nghệ và lý do chọn

- **Python 3.12 + faster-whisper 1.2.1**: dùng chung nhận giọng đã có trong
  PhongBanAI, có timestamp từng từ và chạy CPU; `av 18.1.1` là backend media.
- **HyperFrames 0.9.6 + GSAP 3.14.2**: cùng engine và cách timeline với Video
  Edit Kit, tạo motion graphic từ HTML/CSS/GSAP.
- **FFmpeg/ffprobe**: chuẩn hóa đầu vào, cắt theo frame, ghép audio, kiểm tra
  codec/thời lượng và tạo MP4 H.264/AAC.
- **Python stdlib HTTP server + HTML/CSS/JS thuần**: editor local nhẹ, không
  có tài khoản hay dịch vụ web bắt buộc.

Video Edit Kit vẫn có thể dùng Whisper.cpp và MediaPipe cho các tính năng riêng
của nó. Raw Editor không sao chép các phần AutoSocial/cloud đó; nếu cần tracking
gương mặt hoặc nền tự động, có thể thêm một layer MediaPipe sau này mà không đổi
schema timeline.
