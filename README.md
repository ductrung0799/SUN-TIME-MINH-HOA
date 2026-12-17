# SUN TIME 3.2 — Ảnh thiên nhiên 8K

Bản 3.2 làm lại ứng dụng Windows theo ảnh phong cảnh hồ, núi rừng và bầu trời do chủ dự án cung cấp.

- Dùng ảnh gốc ở 7680 × 4320 pixel làm nền ban ngày.
- Tính vị trí Mặt Trời theo ngày, giờ và tọa độ Minh Hóa.
- Chỉ điều chỉnh sắc độ rất nhẹ ở vùng trời vào bình minh/hoàng hôn; không vẽ đĩa Mặt Trời giả, mây giả, sao giả hoặc vệt mưa.
- Hỗ trợ chọn ảnh riêng cho bình minh, ban ngày, hoàng hôn và ban đêm.
- Widget thời tiết Open-Meteo với dự báo 3 ngày.
- Giao diện tiếng Việt, tùy chỉnh địa phương, widget, độ trong suốt, kích thước và tự khởi động Windows.

## Build

GitHub Actions sẽ build khi ảnh 8K `wallpapers/landscape_8k.webp` được đưa vào repository, hoặc khi chạy thủ công workflow. Ảnh đầu vào giữ tỷ lệ 16:9 và kích thước 7680 × 4320. Bộ cài dự kiến: `Setup_SUN_TIME_3_2.exe`.

**Trạng thái:** mã nguồn 3.2 đã đưa lên repository; chưa phát hành installer 3.2 cho đến khi asset ảnh 8K được xác nhận nằm trong repository và workflow hoàn tất thành công.
