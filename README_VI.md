# SUN TIME 3.2 – Bản làm lại theo ảnh thiên nhiên 8K

## Ảnh được sử dụng

Ứng dụng đóng gói trực tiếp ảnh `wallpapers/landscape_8k.webp` lấy từ tệp ZIP người dùng đã gửi. Kích thước ảnh gốc: **7680 × 4320 pixel**. Trong bộ cài, ảnh được mã hóa lại bằng WebP chất lượng cao để giảm dung lượng nhưng giữ nguyên kích thước 8K. Đây là ảnh mặc định cho cảnh ban ngày; chương trình không thay bằng phong cảnh vẽ theo thuật toán.

### Xử lý bộ ảnh q45–q92

Các tệp `q45.jpg` đến `q92.jpg` đều có cùng kích thước 7680 × 4320 và cùng bố cục, ánh sáng, vị trí mặt trời, núi, cây và mặt hồ. Đối chiếu điểm ảnh với ảnh gốc cho thấy đây là các lần lưu lại cùng một ảnh ở các mức nén JPEG khác nhau: tệp có số q lớn hơn thường lớn hơn và ít sai khác hơn. Chúng **không phải** các ảnh bình minh, ban ngày, hoàng hôn hay ban đêm khác nhau.

Vì vậy SUN TIME 3.2 không dùng q45–q92 như chuỗi ảnh theo giờ. Cách đó chỉ làm chất lượng ảnh giảm/tăng mà cảnh không đổi. Ứng dụng dùng ảnh gốc 8K (tệp 7,35 MB) làm ảnh chủ, tránh nén lại ở các mức q thấp.

## Cách ứng dụng thay đổi hình nền

- Vị trí Mặt Trời được tính từ ngày, giờ và tọa độ đã cấu hình (mặc định tọa độ đại diện gần đúng Minh Hóa: 17.59, 105.93).
- Ban ngày: giữ nguyên ảnh gốc, chỉ lưu JPEG chất lượng cao để Windows sử dụng làm hình nền.
- Bình minh/hoàng hôn: chỉ phủ sắc độ rất nhẹ trên phần trời và thay đổi sáng nhẹ.
- Ban đêm: giảm sáng và thêm sắc xanh rất nhẹ. Đây là mô phỏng ánh sáng trên một ảnh ban ngày, **không phải ảnh đêm chụp thật**; mặt trời trong ảnh gốc vẫn nằm tại vị trí cố định.
- Có thể chọn ảnh riêng cho Bình minh, Ban ngày, Hoàng hôn và Ban đêm. Khi đã chọn ảnh riêng cho một giai đoạn, SUN TIME dùng ảnh đó mà không phủ thêm hiệu ứng ánh sáng giả.
- Hiệu ứng thời tiết tắt mặc định; khi bật chỉ điều chỉnh sắc độ nhẹ. Không vẽ vệt mưa, tia sét hoặc mây giả lên cảnh.

## Chức năng

- Hình nền Windows tự động theo các giai đoạn Mặt Trời.
- Widget nổi có nhiệt độ hiện tại, cảm giác nhiệt, độ ẩm, gió và dự báo 3 ngày.
- Widget kéo thả, đổi kích thước, điều chỉnh độ trong suốt và luôn nổi trên cửa sổ khác.
- Cấu hình địa phương, tọa độ, chu kỳ cập nhật.
- Tùy chọn khởi động cùng Windows.
- Giao diện tiếng Việt.

## Yêu cầu và build

- Windows 10/11 64-bit.
- Dữ liệu thời tiết dùng Open-Meteo: cần Internet, không cần API key.
- Tạo bộ cài trên Windows bằng `build_windows.bat` (cần Python 3.11+ và Inno Setup 6) hoặc GitHub Actions.
- File cài tạo ra: `dist_installer/Setup_SUN_TIME_3_2.exe`.

## Cài đặt

Người dùng cuối chỉ cần chạy `Setup_SUN_TIME_3_2.exe` và làm theo trình cài đặt. Không cần cài Python trên máy sử dụng.

## Lưu ý

Bản mã nguồn này đã qua kiểm tra cú pháp Python và kiểm tra bộ xử lý ảnh ở độ phân giải 7680 × 4320 trong môi trường phát triển. Việc biên dịch và chạy thử giao diện Windows cần thực hiện trên Windows 10/11; không tuyên bố bản cài đã được kiểm thử trên máy Windows thực tế khi chưa thực hiện bước đó.