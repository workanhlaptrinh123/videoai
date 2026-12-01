# Viết brief để tạo cảnh đồ họa

Trong brief, danh từ chỉ vật thể được hiểu là **đối tượng hình ảnh** nếu anh
viết rõ kiểu dựng. Ví dụ:

```text
Giao diện trắng sạch, xanh dương, nhãn đen.
Người dẫn ngồi trong shop quần áo trẻ em.
Nhãn tô xanh lau ngang, thẻ video có ô vuông điểm ảnh,
thẻ đánh giá sao, giá xanh đếm tăng, biểu đồ cột mọc,
biểu đồ 3D kiểu Blender và nút đen có mũi tên.
```

Các cụm trên được chuyển thành các object riêng trong `project.json`:

- `highlight-strip`: nhãn xanh lau ngang;
- `video-card`: thẻ video và ô pixel;
- `rating`: sao đánh giá;
- `price-counter`: khối giá xanh;
- `bar-chart` hoặc `bar-chart-3d`: biểu đồ cột có chuyển động mọc;
- `cta-button`: nút đen có mũi tên.

Vì vậy chúng không bị đưa hết vào lớp chữ `graphics`. Nếu brief có số thật,
hãy viết rõ, chẳng hạn `đánh giá 4,9/5` hoặc `giá 129.000đ`; nếu không có số,
hệ thống chỉ dựng đồ họa minh họa và không tự bịa giá hay đánh giá.
