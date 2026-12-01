# Quy ước phiên bản

Mỗi lần có commit mới vào nhánh `main`, GitHub Actions tự tạo một tag và một
GitHub Release theo ngày Việt Nam:

- Bản đầu tiên trong ngày: `vYYYY.MM.DD`
- Bản thứ hai: `vYYYY.MM.DD.1`
- Bản thứ ba: `vYYYY.MM.DD.2`

Ví dụ ngày 1 tháng 12 năm 2026 sẽ lần lượt là `v2026.12.01`,
`v2026.12.01.1`, `v2026.12.01.2`. Workflow nằm tại
`.github/workflows/date-release.yml` và chỉ phát hành các commit vào `main`.
