# Vườn Dâu Thông Minh

Hệ thống chăm sóc 4 cây dâu tây trồng trên giá thể xơ dừa trong nhà, dùng mạch **Yolo UNO (OhStem)**, giao tiếp qua **MQTT**, lưu dữ liệu trên **Supabase** và có webapp giám sát, điều khiển, nhận diện bệnh qua ảnh.

**Mở webapp:** https://phat0188.github.io/vuon-dau-thong-minh/

## Chức năng

- Theo dõi nhiệt độ, độ ẩm không khí (DHT20), độ ẩm xơ dừa, ánh sáng; biểu đồ 1 giờ, 24 giờ, 7 ngày; xuất CSV.
- Hồ sơ 4 cây: ngày trồng, giai đoạn hiện tại và sắp tới, bệnh cần chú ý theo giai đoạn, nhật ký ảnh.
- Chăm sóc tự động theo 6 giai đoạn: số giờ chiếu sáng, màu đèn, EC dinh dưỡng, lượng tưới.
- Pha và tưới tự động: bơm dinh dưỡng và nước vào bình pha theo đúng tỉ lệ EC, chờ trộn, rồi bơm tưới lên cây.
- Chụp ảnh bằng camera, nhận mã cây qua tem QR, nhận diện bệnh bằng mô hình Teachable Machine.
- Hẹn giờ kiểu đồng hồ báo thức: 3 giờ tưới mỗi ngày, giờ bật/tắt và màu đèn, ngưỡng tưới bù và bật quạt, tất cả cài từ web. Yolo UNO so với giờ module RTC và làm theo cho đến khi có cài đặt mới.
- Điều khiển tay đèn, quạt, 3 bơm; bơm bật tay tự tắt sau 60 giây.

## Phần cứng

| Linh kiện | Kết nối |
|---|---|
| Yolo UNO (ESP32-S3) | |
| DHT20, PCF8563 (RTC), Relay 4 kênh I2C | Cổng I2C |
| Relay 1 / 2 / 3 / 4 | Quạt / bơm nước vào bình pha / bơm dinh dưỡng / bơm tưới |
| Cảm biến ánh sáng | A0 |
| Cảm biến độ ẩm đất | A1 |
| LED Neopixel 60 bóng (đèn chiếu sáng) | D3 |

## Thư mục

| Đường dẫn | Nội dung |
|---|---|
| `index.html` | Webapp (một file, không cần cài đặt) |
| `yolo-uno/vuon_dau_thong_minh_v8_bluetooth.json` | **Chương trình v8, dùng với webapp hiện tại: như v7, thêm Bluetooth; không có WiFi mạch vẫn tự chạy.** Nhập project trên app.ohstem.vn |
| `yolo-uno/build_v8.py` | Script tạo file v8 |
| `yolo-uno/vuon_dau_thong_minh_v7.json` | Bản v7 (chỉ MQTT). Nhập project trên app.ohstem.vn. Cần thư viện PCF8563, Relay 4 kênh, NEOPIXEL |
| `yolo-uno/build_v7.py` | Script tạo file v7 |
| `yolo-uno/vuon_dau_thong_minh.json` | Bản v6 cũ (lịch dạng danh sách), giữ để tham khảo. Không dùng chung với webapp hiện tại |
| `yolo-uno/vuon_dau_thong_minh_ohstem_iot.json` | Bản dùng Bảng điều khiển IoT của OhStem (kênh V1–V20), không cần webapp |
| `supabase/supabase_vuon_dau.sql` | Tạo bảng cơ sở dữ liệu trên Supabase (dán vào SQL Editor) |

## Cài đặt nhanh

1. **Yolo UNO:** vào app.ohstem.vn, chọn Yolo UNO, Lập trình, Nhập project từ `yolo-uno/vuon_dau_thong_minh_v7.json`. Sửa `TEN_WIFI`, `MAT_KHAU_WIFI` trong khối kết nối, rồi lưu dự án vào thiết bị.
2. **Supabase:** chạy file SQL trong SQL Editor; nhập Project URL và khoá anon ở tab Kết nối MQTT của webapp.
3. **Webapp:** mở đường link ở trên, vào tab Chăm sóc tự động bấm “Áp dụng và gửi xuống Yolo UNO”, hoặc tự chỉnh ở tab Hẹn giờ & cài đặt rồi bấm “Gửi xuống Yolo UNO”. Bảng “Yolo UNO đang dùng” hiện dấu ✓ khi mạch đã nhận đúng.

## Lưu ý

- Máy chủ MQTT đang dùng là `broker.emqx.io` (công cộng). Mã vườn `dautay_0k1i15w2` là phần đầu của mọi topic.
- Khoá Supabase trong webapp là khoá **anon** (công khai được, đã bật Row Level Security). Không đưa khoá `service_role` vào kho này.
- Không đưa tên và mật khẩu WiFi lên kho.

## Bluetooth (bản v8)

Web dùng Web Bluetooth (Chrome trên Android, Windows) nối thẳng với Yolo UNO qua dịch vụ Nordic UART của OhStem, không cần WiFi. Web ghi byte `0x15` + `!` + `ten=gt` (ví dụ `!gio1=700`), mạch chuyển vào cùng hàm `xu_ly(ten, gt)` với MQTT. Mạch gửi lên các tin ngắn: `T:nhiệt,ẩm`, `E:đất,sáng`, `D:đèn,quạt,nước,dd,tưới,pha,giờ`, `C1`…`C5` (cài đặt đang dùng), `PONG`. Khi đã nối Bluetooth, web gửi lệnh qua Bluetooth; cài đặt gửi cả hai đường. `sw.js` lưu trang trên máy để mở được khi mất mạng.

## Giao tiếp MQTT (bản v7, v8)

| Chiều | Topic (sau `dautay_0k1i15w2/`) | Nội dung |
|---|---|---|
| Web → mạch, giữ lại | `caidat/gio1`, `gio2`, `gio3` | Giờ tưới dạng số giờ×100+phút (7:00 → `700`), `-1` = tắt |
| Web → mạch, giữ lại | `caidat/giay_dd`, `giay_nuoc`, `giay_tron`, `giay_tuoi` | Số giây mỗi bước pha và tưới |
| Web → mạch, giữ lại | `caidat/den_bat`, `den_tat`, `mau_lich` | Giờ bật, giờ tắt, màu đèn (v7 dùng `caidat/mau`) |
| Web → mạch, giữ lại | `caidat/dat_min`, `nhiet_max` | Ngưỡng tưới bù (%), ngưỡng bật quạt (°C) |
| Web → mạch (v8) | `lenh` = `ten=gt`; `caidat` = 12 giá trị cách nhau dấu phẩy (giữ lại) | Bản v8 chỉ nghe 2 kênh này, cho chương trình nhỏ gọn |
| Web → mạch | `lenh/den`, `lenh/quat` | `1` bật, `0` tắt, `2` về tự động |
| Web → mạch | `lenh/nuoc`, `lenh/dd`, `lenh/tuoi` | `1` bật (tự tắt sau 60 giây), `0` tắt |
| Web → mạch | `lenh/mau`, `lenh/phatuoi` | Màu đèn bật tay; `1` = pha và tưới ngay |
| Mạch → web | `trangthai` | JSON 4 số đo, trạng thái thiết bị, giờ của mạch. Mỗi 10 giây và sau mỗi lệnh |
| Mạch → web | `caidat_mach` | JSON cài đặt mạch đang dùng, gửi lại mỗi khi nhận cài đặt |
