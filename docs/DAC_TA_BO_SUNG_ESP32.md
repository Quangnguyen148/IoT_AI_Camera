# ĐẶC TẢ TÍCH HỢP – NODE ESP32 (YOLOUNO) & WEB SERVER TRÊN THIẾT BỊ

## 1. Vai trò của Node ESP32

Mạch **YoloUNO (ESP32-S3)** là **thiết bị con thứ hai** của Edge Gateway `BTL_PC_GATEWAY`. Mạch hoạt động trong **cùng mạng Wi-Fi** với máy chạy Gateway và không cần kết nối USB khi vận hành (USB chỉ dùng để nạp firmware và theo dõi Serial Monitor).

- **Web Server trên thiết bị:** Mạch khởi động ở chế độ AP, nhận cấu hình Wi-Fi & IP Gateway qua trang `/settings`, chuyển sang chế độ STA, rồi dùng semaphore báo "Internet sẵn sàng". Trang dashboard trên ESP32 hiển thị số người, trạng thái an ninh, trạng thái báo động, form cấu hình nóng ngưỡng Edge AI, cùng nút tắt báo động và bật/tắt LED2.
- **Chấp hành báo động tại chỗ:** Nhấp nháy **LED1 + LED RGB** (và còi, nếu cấu hình `BUZZER_PIN`) khi có cảnh báo xâm nhập.
- **Điều phối qua Edge Gateway:** Gateway nhận lệnh RPC từ CoreIOT hoặc Local UI rồi phân phối xuống ESP32 qua HTTP trong mạng LAN.

```text
Webcam ─► vision_agent ─► gateway_main ══ MQTT ══► CoreIOT Cloud
                            │  ▲                     Camera_AI_01  (AI)
        HTTP trong LAN      │  │ /api/esp32/register ESP32_Node_01 (báo động)
/status /alarm /update (5s) ▼  │                     RuleChain: Alarm ─► RPC set_alarm
                       ESP32 YoloUNO  ◄── trình duyệt LAN: http://<IP-ESP32>/
                       (On-Device Web Server, LED1/RGB báo động, LED2)
```

| Thành phần | Giá trị |
|---|---|
| Tên thiết bị con trên CoreIOT | `ESP32_Node_01` |
| Firmware | PlatformIO, Arduino/FreeRTOS (`global.h/.cpp`, `mainserver.h/.cpp`, `main.cpp`) |
| Chân GPIO | LED1 = GPIO48 (đèn báo động), LED2 = GPIO47, NeoPixel RGB = GPIO45, BOOT = GPIO0, còi = `BUZZER_PIN` (mặc định `-1`) |
| AP mặc định của ESP32 | `ESP32-BTL-NHOM04` / `12345678`, IP `192.168.4.1` |

## 2. API HTTP trên ESP32 (cổng 80, HTTP GET)

| Route | Trả về | Bên gọi |
|---|---|---|
| `/` | Dashboard HTML (tự polling `/status` mỗi 3 s) | Trình duyệt |
| `/status[?src=gateway]` | JSON trạng thái. Có `src=gateway` thì ESP32 ghi nhận Gateway đang online. | Trình duyệt, Gateway (mỗi 5 s) |
| `/alarm?state=on\|off\|toggle&src=web\|gateway` | JSON trạng thái | Gateway (khi có RPC `set_alarm`), nút trên dashboard |
| `/toggle?led=1\|2` | JSON trạng thái (`led=1` đảo báo động, `led=2` đảo LED2) | Nút trên dashboard |
| `/update?people=2&anomaly=1&ai=1&conf=...&qframes=...&window=...` | JSON trạng thái | Gateway, sau mỗi chu kỳ AI 5 s hoặc khi đổi cấu hình |
| `/ai_config?conf=...&qframes=...&window=...` | JSON `{"ok":true}` sau khi chuyển tiếp tới PC Gateway `/api/ai/config` | Form ngưỡng Edge AI trên dashboard ESP32 |
| `/settings` | Form: SSID, mật khẩu router, **IP Gateway** | Trình duyệt |
| `/connect?ssid=…&pass=…&gw=…` | `Connecting....` | Form `/settings` |

Ví dụ JSON trạng thái:
```json
{"device":"ESP32_Node_01","alarm":false,"led2":false,"ack_count":0,
 "people":2,"anomaly":true,"ai":true,"conf":0.6,"qframes":15,"window":5.0,
 "gateway_ok":true,"mode":"STA","ip":"192.168.1.77","rssi":-55,"uptime":1234}
```
- `ack_count` tăng thêm 1 mỗi khi người dùng **tắt báo động ngay trên web của ESP32**. Gateway phát hiện tăng thì gửi `alarm_ack = true` lên CoreIOT.
- `gateway_ok` là `true` nếu Gateway đã liên lạc với ESP32 trong vòng 15 s gần nhất.

## 3. API trên Gateway dành cho ESP32

| Route | Mô tả |
|---|---|
| `GET http://<IP-PC>:8000/api/esp32/register?ip=<IP-ESP32>&name=ESP32_Node_01` | ESP32 gọi ngay khi có Wi-Fi và nhắc lại mỗi 60 s. Gateway cập nhật IP động trong bộ nhớ. |
| `POST http://localhost:8000/api/esp32/alarm` body `{"active": true}` | Bật/tắt đèn báo động trực tiếp trên ESP32. |
| `POST http://localhost:8000/api/esp32/alarm_enabled` body `{"enabled": true}` | Bật/tắt chức năng báo động ở tầng Gateway (idempotent, đồng bộ CoreIOT & ghi `rpc_logs`). |
| `POST http://localhost:8000/api/ai/config` | Nhận 3 ngưỡng Edge AI (`conf_threshold`, `quarantine_frames`, `causal_window_sec`) từ ESP32 để hot-reload. |

## 4. Hợp đồng dữ liệu CoreIOT cho `ESP32_Node_01`

**Telemetry** gửi qua `v1/gateway/telemetry`, mỗi 5 s và ngay khi trạng thái đổi:
```json
{ "ESP32_Node_01": [ { "ts": 1731420000000, "values": { "alarm_on": false } } ] }
```

| Key | Kiểu | Mô tả |
|---|---|---|
| `alarm_on` | bool | Đèn/còi báo động trên ESP32 đang bật |
| `alarm_ack` | bool | Chỉ gửi `true` khi người dùng tắt báo động trên web của ESP32 |

**RPC** (Gateway định tuyến theo trường `device`):

| Device | Method | Params | Phản hồi |
|---|---|---|---|
| `Camera_AI_01` | `set_ai_status` / `get_ai_status` | bool / null | bool |
| `ESP32_Node_01` | `set_alarm` / `get_alarm` | bool / null | trạng thái đèn thực tế (bool) |
| `ESP32_Node_01` | `set_alarm_enabled` / `get_alarm_enabled` | bool / null | trạng thái kích hoạt chức năng báo động (bool) |

## 5. Logic tự động trên Rule Chain

- Alarm `Xâm nhập ngoài giờ` **được tạo** trên `Camera_AI_01` → đổi originator sang `ESP32_Node_01` → gửi RPC `set_alarm(true)` → LED1/RGB nhấp nháy (nếu `alarm_enabled == true`).
- Alarm **được xóa** → gửi RPC `set_alarm(false)`.
- Tắt báo động trên web của ESP32 chỉ tắt đèn/còi tại chỗ, **không xóa Alarm** trên CoreIOT.
