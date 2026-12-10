# Hướng dẫn Triển khai Node ESP32 (YoloUNO): On-Device Web Server & Báo động tại chỗ

Tài liệu hướng dẫn nạp firmware, kết nối mạng LAN và kiểm thử tích hợp mạch **YoloUNO (ESP32-S3)** với PC Edge Gateway và CoreIOT Cloud. Tham khảo thêm đặc tả giao tiếp tại `docs/DAC_TA_BO_SUNG_ESP32.md`.

## 1. Cấu trúc thành phần liên quan

```text
├── firmware/BTL_ESP32_Node/     # Project PlatformIO cho ESP32-S3 (YoloUNO)
│   ├── platformio.ini
│   ├── include/global.h, mainserver.h
│   └── src/global.cpp, mainserver.cpp, main.cpp
├── esp32_node.py                # Cầu nối HTTP/LAN giữa Gateway và ESP32
└── tests/test_esp32_node.py     # Bộ kiểm thử tự động với ESP32 giả lập
```

## 2. Yêu cầu phần cứng & mạng

| Mục | Ghi chú |
|---|---|
| YoloUNO (ESP32-S3) + cáp USB-C | Bo mạch vi điều khiển chạy firmware |
| LED1 (báo động) & LED2 | **LED1 → GPIO48**, **LED2 → GPIO47**, **LED RGB tích hợp → GPIO45** |
| Module còi (tuỳ chọn) | Đặt `-DBUZZER_PIN=<chân>` trong `platformio.ini`, mặc định `-1` |
| Mạng Wi-Fi **2,4 GHz** | PC Gateway và ESP32 phải ở **cùng một mạng LAN** (nên dùng hotspot điện thoại hoặc router riêng không chặn giao tiếp client-to-client). |

## 3. Luồng hoạt động tổng quát

1. ESP32 khởi động ở **chế độ AP** (`ESP32-BTL-NHOM04`). Mở `http://192.168.4.1/settings` để nhập SSID, mật khẩu router và **IP máy chạy Gateway**.
2. ESP32 chuyển sang **STA**, nhận IP và giải phóng semaphore `xBinarySemaphoreInternet`.
3. `internet_task` gọi `GET http://<IP-Gateway>:8000/api/esp32/register?ip=...` để đăng ký IP động với Gateway, sau đó nhắc lại mỗi 60 giây.
4. Gateway polling `/status` mỗi 5 giây để đồng bộ `alarm_on` lên CoreIOT và đẩy kết quả AI + ngưỡng cấu hình xuống `/update`.
5. Khi CoreIOT tạo Alarm xâm nhập, Rule Chain gửi RPC `set_alarm(true)` → Gateway gọi `/alarm?state=on` → **LED1 + LED RGB nhấp nháy**.
6. Nhấn nút **BOOT** (GPIO0) trên mạch để đưa ESP32 quay lại chế độ AP khi cần đổi Wi-Fi.

---

## Phần A – Nạp firmware bằng PlatformIO

1. Mở thư mục `firmware/BTL_ESP32_Node` trong VS Code với extension **PlatformIO**.
2. Kiểm tra `platformio.ini` (`monitor_speed = 115200`) và sơ đồ chân trong `include/mainserver.h`.
3. Thực hiện **Build** → **Upload** → mở **Serial Monitor** (115200 baud).
4. Kiểm tra đầu ra Serial hiện `AP IP address: 192.168.4.1` và `HTTP server started`.

## Phần B – Kiểm tra Web Server trên ESP32

| Bước | Thao tác | Kết quả mong đợi |
|---|---|---|
| 1 | Kết nối Wi-Fi `ESP32-BTL-NHOM04` (mật khẩu `12345678`), mở `http://192.168.4.1` | Trang "Edge Security – Node ESP32" hiển thị; Gateway **OFFLINE**. |
| 2 | Bấm **Bật thử** rồi **Tắt báo động** | LED1 + LED RGB nhấp nháy rồi tắt; "Số lần tắt tại chỗ" tăng 1. |
| 3 | Bấm **Bật / Tắt** ở thẻ LED2 | LED2 sáng/tắt tương ứng. |
| 4 | Xem IPv4 của PC chạy Gateway (`ipconfig`), mở `/settings` trên ESP32 nhập Wi-Fi 2.4 GHz + IP Gateway → **Kết nối** | ESP32 chuyển sang STA và in `STA IP address: ...`, `[NET] Internet ready` trên Serial. |
| 5 | Truy cập lại `http://<STA-IP>` từ thiết bị cùng mạng | Mở được dashboard ESP32 qua IP LAN mới. |
| 6 | Nhấn nút **BOOT** trên mạch | ESP32 quay lại chế độ AP (`192.168.4.1`). |

*(Nếu nhập sai mật khẩu Wi-Fi, sau 10 giây Serial sẽ in `WiFi connect failed! Back to AP.` và tự trở về AP.)*

## Phần C – Kết nối với PC Gateway

1. Chạy bộ kiểm thử tự động (không cần mạch thật):
   ```bash
   python -m unittest discover -s tests -v
   ```
2. Khởi chạy hệ thống Gateway (lần đầu nhớ cho phép Python qua Windows Firewall ở mạng *Private*):
   ```bash
   python run_all.py
   # Hoặc chạy giả lập không cần webcam và mạch ESP32:
   python run_all.py --mock --mock-esp32
   ```
3. Sau khi ESP32 vào chế độ STA, trong vòng 5 giây:
   - Serial Monitor in `[NET] Registered with Gateway <IP>`.
   - Log Gateway ghi nhận `ESP32_Node_01 -> ONLINE`.
   - Giao diện Streamlit (`http://localhost:8501`) hiển thị trạng thái **ONLINE** kèm liên kết mở Web Server của ESP32.

## Phần D – Kiểm thử độc lập với CoreIOT Cloud

Có thể giả lập Gateway + Node ESP32 bằng simulator (chỉ chạy một tiến trình Gateway tại một thời điểm):

```bash
python tools/gateway_simulator.py --token <GATEWAY_ACCESS_TOKEN> --esp32
```

- **Devices:** `ESP32_Node_01` tự động xuất hiện dưới `BTL_PC_GATEWAY` với telemetry `alarm_on`.
- **Rule Chain:** `BTL Camera AI Security` định tuyến Alarm `Created`/`Cleared` sang `ESP32_Node_01` với RPC `set_alarm(true/false)`.
- **Dashboard:** Hỗ trợ hiển thị trạng thái `alarm_on` và điều khiển công tắc RPC.

## Xử lý sự cố

| Hiện tượng | Nguyên nhân / Cách xử lý |
|---|---|
| `[NET] Register failed, HTTP code -1` lặp lại | Kiểm tra: (1) đúng IP Gateway ở `/settings`; (2) Windows Firewall đã cho phép cổng `8000` trên *Private network*; (3) PC và ESP32 cùng mạng Wi-Fi 2.4 GHz không chặn giao tiếp nội bộ. |
| Gateway báo ESP32 OFFLINE dù web ESP32 vẫn mở được | IP DHCP của ESP32 vừa đổi; chờ tối đa 60 s để mạch tự đăng ký lại hoặc nhấn BOOT kết nối lại. |
| Không thấy Wi-Fi AP của ESP32 | Mật khẩu AP dưới 8 ký tự hoặc chưa nạp firmware; kiểm tra Serial Monitor xem có dòng `softAP failed`. |
| Serial Monitor không hiện log | Giữ cờ `-DARDUINO_USB_CDC_ON_BOOT=1` trong `platformio.ini` khi dùng cổng USB-C trực tiếp của ESP32-S3. |
