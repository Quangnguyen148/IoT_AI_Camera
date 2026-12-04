# BỔ SUNG ĐẶC TẢ HỆ THỐNG – NODE ESP32 (YOLOUNO) & WEB SERVER TRÊN THIẾT BỊ

*(Nối tiếp "Tài liệu đặc tả hệ thống & Hợp đồng dữ liệu", mục 1–5 giữ nguyên. Tài liệu này **thay thế** bản bổ sung Yolo:Bit/USB Serial trước đó. Cả 3 thành viên dùng làm chuẩn chung.)*

## 6. Vai trò của Node ESP32

Mạch **YoloUNO (ESP32-S3)** của môn học là **thiết bị con thứ hai** của Gateway `BTL_PC_GATEWAY`. Mạch nằm trong **cùng mạng Wi-Fi** với laptop và không cắm USB khi chạy (USB chỉ dùng để nạp code và xem Serial Monitor).

- **Web Server trên thiết bị (T07):** firmware theo khung **LAB4 – Web Server cấu hình ESP32-S3**. Mạch khởi động ở chế độ AP, nhận cấu hình qua trang `/settings`, chuyển sang STA, rồi dùng semaphore báo "Internet sẵn sàng". Trang dashboard trên ESP32 hiển thị số người, trạng thái an ninh, trạng thái báo động; có nút tắt báo động và bật/tắt LED2.
- **Chấp hành:** **LED1 nhấp nháy** (và còi, nếu có module còi) khi CoreIOT phát hiện xâm nhập ngoài giờ.
- **Được Gateway điều phối (T08):** Gateway nhận lệnh từ CoreIOT rồi phân phối xuống ESP32 qua HTTP trong mạng LAN.

```text
Webcam ─► vision_agent (TV1) ─► gateway_main (TV2) ══ MQTT ══► CoreIOT (TV3)
                                   │  ▲                          Camera_AI_01  (AI)
               HTTP trong LAN      │  │ /api/esp32/register      ESP32_Node_01 (báo động)
   /status /alarm /update (5 s)    ▼  │                          RuleChain: Alarm ─► RPC set_alarm
                              ESP32 YoloUNO  ◄── trình duyệt điện thoại / laptop: http://<IP-ESP32>/
                              (Web Server LAB4, LED1 báo động, LED2)
```

| Thành phần | Giá trị |
|---|---|
| Tên thiết bị con trên CoreIOT | `ESP32_Node_01` |
| Firmware | PlatformIO, Arduino/FreeRTOS, cấu trúc `global.h/.cpp`, `mainserver.h/.cpp`, `main.cpp` như LAB4 |
| Chân | LED1 = GPIO48 (đèn báo động), LED2 = GPIO41, BOOT = GPIO0, còi = `BUZZER_PIN` (mặc định -1, không dùng) |
| AP của ESP32 | `ESP32-BTL-TEAMxx` / `12345678`, IP `192.168.4.1` |

## 7. API HTTP trên ESP32 (cổng 80, tất cả là GET)

| Route | Trả về | Ai gọi |
|---|---|---|
| `/` | Dashboard HTML (tự hỏi `/status` mỗi 3 s) | Trình duyệt |
| `/status[?src=gateway]` | JSON trạng thái (xem dưới). Có `src=gateway` thì ESP32 ghi nhận Gateway còn sống. | Trình duyệt, Gateway (mỗi 5 s) |
| `/alarm?state=on\|off\|toggle&src=web\|gateway` | JSON trạng thái | Gateway (khi có RPC `set_alarm`), nút trên dashboard |
| `/toggle?led=1\|2` | JSON trạng thái. `led=1` đảo báo động, `led=2` đảo LED2 (nhiệm vụ B6 của LAB4). | Nút trên dashboard |
| `/update?people=2&anomaly=1&ai=1` | JSON trạng thái | Gateway, sau mỗi chu kỳ AI 5 s |
| `/settings` | Form: SSID, mật khẩu router, **IP Gateway** | Trình duyệt |
| `/connect?ssid=…&pass=…&gw=…` | `Connecting....` | Form `/settings` |

JSON trạng thái:
```json
{"device":"ESP32_Node_01","alarm":false,"led2":false,"ack_count":0,
 "people":2,"anomaly":true,"ai":true,"gateway_ok":true,
 "mode":"STA","ip":"192.168.1.77","rssi":-55,"uptime":1234}
```
- `ack_count` tăng thêm 1 mỗi khi người dùng **tắt báo động ngay trên web của ESP32**. Gateway thấy giá trị tăng thì gửi `alarm_ack = true` lên CoreIOT.
- `gateway_ok` là `true` nếu Gateway đã liên lạc với ESP32 trong vòng 15 s gần nhất.

## 8. API trên Gateway dành cho ESP32

| Route | Mô tả |
|---|---|
| `GET http://<IP-laptop>:8000/api/esp32/register?ip=<IP-ESP32>&name=ESP32_Node_01` | ESP32 gọi ngay sau khi nhận semaphore "Internet sẵn sàng", sau đó **nhắc lại mỗi 60 s**. Gateway lưu IP vào cấu hình, nên không cần gõ IP bằng tay. |
| `POST http://localhost:8000/api/esp32/alarm` body `{"status": true}` | Streamlit (T10) bật/tắt báo động. |

Cách khác: đặt cố định `ESP32_HOST=192.168.1.77` trong `.env` của Gateway.

## 9. Hợp đồng dữ liệu CoreIOT cho `ESP32_Node_01`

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
| `Camera_AI_01` | `set_ai_status` / `get_ai_status` | bool / null | bool (như cũ) |
| `ESP32_Node_01` | `set_alarm` | `true` / `false` | trạng thái báo động thực tế (bool) |
| `ESP32_Node_01` | `get_alarm` | `null` | trạng thái báo động hiện tại (bool) |

## 10. Logic tự động (RuleChain – TV3)

- Alarm "Xâm nhập ngoài giờ" **được tạo** trên `Camera_AI_01` → đổi originator sang `ESP32_Node_01` → RPC `set_alarm(true)` → LED1 nhấp nháy.
- Alarm **được xoá** → RPC `set_alarm(false)`.
- Tắt báo động trên web của ESP32 chỉ tắt đèn/còi tại chỗ, **không xoá Alarm** trên CoreIOT.

## 11. Phân công và ánh xạ vào bảng chấm điểm

| Mục | Nội dung | Thành viên |
|---|---|---|
| **T07** Webserver trên thiết bị | Firmware ESP32 theo LAB4: AP→STA→AP, semaphore, dashboard + `/settings` | TV2 (phần cứng) |
| **T08** IoT Gateway trên PC | `esp32_node.py`: nhận đăng ký, hỏi vòng, **phân phối lệnh RPC xuống thiết bị trong mạng local** | TV2 |
| **T10** Giao diện Gateway | Khung Node ESP32 trên Streamlit, có link mở Web Server của ESP32 | TV2 |
| **T15** Đồng bộ CoreIOT | 2 thiết bị con tự sinh: `Camera_AI_01`, `ESP32_Node_01` | TV3 |
| **T11** Dashboard | Thẻ trạng thái báo động và công tắc RPC `set_alarm` | TV3 |
| **T12** RuleChain | Nhánh Alarm → `set_alarm` | TV3 |
| T09, N01 | Không đổi | TV1 |

Trang cấu hình FastAPI trên laptop (trước đây khai báo cho T07) vẫn giữ nguyên, nhưng trong báo cáo nên đưa vào **T08/T10** như giao diện cấu hình của Gateway.
