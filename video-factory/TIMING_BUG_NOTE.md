# Timing Bug Note

## Symptom

- Caption `THỨ NHẤT` hiện đúng từ khoảng `3s`.
- Nhưng visual bên trái của scene 1 (`01`, `NĂNG SUẤT SONG SONG`, 3 card agent) lại chỉ hiện rõ vào khoảng `5s-6s`.
- Kết quả là lời thoại và motion graphics bị lệch nhau trong bản render MP4.

## Root Cause

Bug không nằm ở phần parse caption.

Nguyên nhân thật là các scene motion bên trái đã có GSAP timing, nhưng trước đó chưa được khai báo theo đúng model timing của HyperFrames:

- Thiếu `class="clip"`
- Thiếu `data-start`
- Thiếu `data-duration`
- Thiếu `data-track-index`

Vì vậy:

- `captionsData` vẫn chạy đúng theo mốc `3.00s`
- GSAP timeline cũng đã gọi scene productivity ở mốc `3.00s`
- Nhưng khi render, HyperFrames không quản lifecycle của các scene trái như timed clips chuẩn, nên visual bị hiện trễ hơn caption

## Fix Applied

Đã chuyển các scene bên trái thành clip đúng chuẩn HyperFrames trong `index.html`:

- `#scene-hook`
- `#scene-productivity`
- `#scene-skills`
- `#scene-automation`
- `#scene-outro`

Mỗi scene hiện có:

- `class="scene clip"`
- `data-start`
- `data-duration`
- `data-track-index="10"`

## Result After Fix

- Caption scene 1 vẫn vào đúng từ khoảng `3s`
- Visual scene 1 đã xuất hiện từ khoảng `3.2s`
- Đến khoảng `4.0s` thì cụm 3 card của scene 1 đã lên đủ
- Không còn tình trạng chờ tới `5s-6s` mới thấy đúng scene

## Important Lesson

Trong HyperFrames, bất kỳ block HTML nào có timing riêng và cần đồng bộ ổn định khi render thì phải được khai báo như một `clip`, không nên chỉ dựa vào GSAP tween thuần.

Nói ngắn gọn:

`GSAP animation` != `HyperFrames timing ownership`

Nếu một scene cần xuất hiện theo mốc thời gian render, hãy luôn khai báo:

```html
class="clip"
data-start="..."
data-duration="..."
data-track-index="..."
```
