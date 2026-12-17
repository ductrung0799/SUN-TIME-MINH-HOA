# SUN TIME 3.0 — Minh Hóa

Ứng dụng Windows 10/11 thay đổi hình nền theo vị trí Mặt Trời và thời tiết địa phương, kèm widget dự báo 3 ngày.

## Trạng thái
Mã nguồn đang trong giai đoạn đưa lên repository và chuẩn bị build trên Windows runner. Chưa phải bản phát hành đã kiểm thử.

## Tính năng dự kiến
- Tính vị trí Mặt Trời theo tọa độ và thời gian.
- Hiệu chỉnh hình nền theo ánh sáng, mùa khí hậu tham khảo và thời tiết.
- Widget thời tiết 3 ngày dùng Open-Meteo (cần Internet, không cần API key).
- Giao diện tiếng Việt, tùy chỉnh vị trí, chu kỳ, kích thước và độ trong suốt.
- Bộ cài Windows qua Inno Setup.

## Tọa độ mặc định
17.59, 105.93 là tọa độ đại diện gần đúng khu vực Minh Hóa, không phải GPS chính xác.

## Lưu ý ảnh
Ảnh nền 7680×4320 là ảnh được nâng cấp độ phân giải; kích thước 8K không bảo đảm chi tiết quang học gốc 8K.

## Build
Workflow GitHub Actions sẽ biên dịch bằng Windows runner. Khi workflow hoàn tất thành công, file cài đặt sẽ được cung cấp dưới dạng artifact `Setup_SUN_TIME`.
