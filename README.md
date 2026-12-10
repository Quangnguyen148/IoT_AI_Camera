# Hệ thống Giám sát An ninh Camera Edge AI & CoreIOT Cloud

**Edge AI Camera Security System** là hệ thống giám sát an ninh thời gian thực tích hợp thị giác máy tính tại biên (Edge AI), dịch vụ Gateway cục bộ, node báo động phần cứng ESP32 (YoloUNO) qua mạng LAN và nền tảng đám mây **CoreIOT Cloud (ThingsBoard)**:

- **Edge AI Engine (`vision_agent.py`):** Nhận diện người theo thời gian thực bằng YOLOv8n + BoT-SORT tracking, áp dụng cơ chế chống nhiễu kép (Quarantine Isolation + Causal Windowing 5 giây), tách luồng đọc camera độc lập chống đứng hình và tạo cảnh báo ngữ nghĩa tiếng Việt qua Google Gemini LLM (có cache & cooldown).
- **Edge Gateway & Local Services (`gateway_main.py`, `mqtt_gateway.py`, `web_server.py`, `streamlit_app.py`, `esp32_node.py`):** Cầu nối MQTT theo chuẩn CoreIOT Gateway API, Local Webserver FastAPI hỗ trợ cấu hình nóng (hot-reload) và phát luồng video MJPEG, giao diện giám sát Streamlit thời gian thực (`@st.fragment`), cùng cầu nối HTTP/LAN điều phối Node ESP32.
- **Node Báo động ESP32 (`firmware/BTL_ESP32_Node/`):** Firmware PlatformIO (ESP32-S3 / YoloUNO) tích hợp Web Server trên thiết bị, cơ chế chuyển đổi AP/STA, báo động LED/còi tại chỗ và đồng bộ hai chiều cấu hình ngưỡng Edge AI với PC Gateway.
- **CoreIOT Cloud & Automation (`coreiot/`, `tools/`):** Tự động hóa triển khai Gateway `BTL_PC_GATEWAY`, thiết bị con `Camera_AI_01` và `ESP32_Node_01`, Rule Chain `BTL Camera AI Security` lọc khung giờ cấm, tạo/xóa Alarm, gửi Notification và phát lệnh RPC điều khiển hai chiều.

---

## 1. Tổng quan & Kiến trúc hệ thống

### 1.1 Sơ đồ kiến trúc luồng dữ liệu

```text
       ┌────────────────────────────────────────────────────────┐
       │                    EDGE AI LAYER                       │
       │  Webcam ──► YOLOv8n (conf > 0.6, Quarantine 15 frames) │
       │                │                                       │
       │                ▼ Causal Window (5s)                    │
       │         Gemini 2.0 Flash LLM (20s cache/cooldown)      │
       │  {people_count, anomaly_detected, llm_alert}           │
       └────────────────────────┬───────────────────────────────┘
                                │
                                ▼
       ┌────────────────────────────────────────────────────────┐
       │                 LOCAL GATEWAY LAYER                    │
       │  • gateway_main.py : Tiến trình điều phối trung tâm    │
       │  • state_store.py  : SQLite & Cache đồng bộ luồng      │
       │  • web_server.py   : FastAPI (Port 8000) MJPEG + API   │
       │  • streamlit_app.py: Giám sát & Điều khiển (Port 8501) │
       │  • esp32_node.py   : Cầu nối HTTP/LAN tới Node ESP32   │
       │  • mqtt_gateway.py : MQTT Client (paho-mqtt)           │
       └──────────┬─────────────────────────────┬───────────────┘
                  │ HTTP/LAN                    │ MQTT (Port 1883)
                  │ /status /alarm /update      │ v1/gateway/connect
                  │ /api/esp32/register         │ v1/gateway/telemetry
                  │ /api/ai/config              │ v1/gateway/attributes
                  ▼                             │ v1/gateway/rpc
       ┌─────────────────────────┐              ▼
       │   ESP32 NODE (LAN)      │   ┌──────────────────────────────────┐
       │ • On-device Web Server  │   │       COREIOT CLOUD LAYER        │
       │ • LED1 / RGB / Buzzer   │   │ • Gateway : BTL_PC_GATEWAY       │
       │ • AP/STA Wi-Fi Config   │   │ • Devices : Camera_AI_01,        │
       └─────────────────────────┘   │             ESP32_Node_01        │
                                     │ • Rule Chain: BTL Camera AI      │
                                     │   Security (Alarm, Notify, RPC)  │
                                     │ • Cloud Dashboard & RPC Switches │
                                     └──────────────────────────────────┘
```

### 1.2 Hợp đồng dữ liệu (Data Contract)

Hệ thống tuân thủ chuẩn **CoreIOT MQTT Gateway API**:

1. **Đăng ký thiết bị con (`v1/gateway/connect`):**
   ```json
   {"device": "Camera_AI_01", "type": "Camera_AI"}
   ```
   *(Trường `"type": "Camera_AI"` giúp CoreIOT tự động gán thiết bị vào Device Profile `Camera_AI` ngay khi online và kích hoạt Rule Chain bảo vệ. Thiết bị `ESP32_Node_01` được đăng ký tự động khi Node ESP32 kết nối vào mạng LAN).*

2. **Bản tin định kỳ mỗi 5s (`v1/gateway/telemetry`):**
   ```json
   {
     "Camera_AI_01": [
       {
         "ts": 1700000000000,
         "values": {
           "people_count": 2,
           "anomaly_detected": true,
           "llm_alert": "Cảnh báo: Có 2 người xuất hiện trong vùng giám sát."
         }
       }
     ]
   }
   ```

3. **Điều khiển RPC hai chiều (`v1/gateway/rpc`) & Client Attributes (`v1/gateway/attributes`):**
   - `Camera_AI_01`: hỗ trợ `set_ai_status`, `get_ai_status` và đồng bộ thuộc tính `ai_active`.
   - `ESP32_Node_01`: hỗ trợ `set_alarm`, `get_alarm`, `set_alarm_enabled`, `get_alarm_enabled` và đồng bộ thuộc tính `alarm_enabled`.

### 1.3 Cấu trúc thư mục

```text
.
├── vision_agent.py       # Module Edge AI (YOLOv8n + Quarantine + Gemini LLM)
├── yolov8n.pt            # Trọng số mô hình YOLOv8n tiền huấn luyện
├── config.py             # Quản lý cấu hình (.env + gateway_config.json) & hot-reload
├── state_store.py        # Lưu trữ trạng thái SQLite & Audit Log thời gian thực
├── mqtt_gateway.py       # CoreIOT MQTT Gateway Client (hỗ trợ đa thiết bị con)
├── esp32_node.py         # Cầu nối HTTP/LAN giữa PC Gateway và Node ESP32
├── web_server.py         # Local Webserver FastAPI (MJPEG stream + Form & REST API)
├── streamlit_app.py      # Giao diện Dashboard cục bộ (Streamlit)
├── gateway_main.py       # Tiến trình lõi điều phối VisionAgent + Gateway + ESP32 + Webserver
├── run_all.py            # Script khởi chạy đồng bộ toàn bộ dịch vụ local
├── firmware/
│   └── BTL_ESP32_Node/   # Firmware PlatformIO cho Node ESP32 (YoloUNO / ESP32-S3)
├── coreiot/              # Cấu hình xuất xưởng CoreIOT (Rule Chain, Dashboard, Templates)
│   ├── rulechain_btl_camera_ai_security.json
│   ├── dashboard_btl_camera_ai.json
│   ├── notification_template.json
│   └── scripts/          # Các script JavaScript dùng trong Rule Chain
├── tools/                # Công cụ tự động hóa thiết lập & giả lập Cloud
│   ├── coreiot_setup.py        # Tự động hóa cấu hình CoreIOT qua REST API
│   ├── gateway_simulator.py    # Giả lập Gateway gửi telemetry/RPC để kiểm thử độc lập
│   ├── coreiot_templates.py    # Nguồn sinh JSON template CoreIOT
│   └── export_templates.py     # Xuất các file tĩnh trong coreiot/ từ template
├── docs/                 # Tài liệu đặc tả và hướng dẫn vận hành Node ESP32
├── tests/                # Bộ kiểm thử tự động (unittest)
│   ├── test_gateway.py         # Kiểm thử hợp đồng Gateway, RPC & Local Webserver
│   ├── test_esp32_node.py      # Kiểm thử cầu nối ESP32, báo động & giả lập firmware
│   └── test_tv3.py             # Kiểm thử RuleChain, template JSON & CoreIOT Setup API
├── .env.example          # File mẫu cấu hình biến môi trường
├── .gitignore            # Loại trừ file nhạy cảm, cache và database
└── requirements.txt      # Danh sách thư viện phụ thuộc Python
```

---

## 2. Cài đặt môi trường & `.env`

### Bước 1: Khởi tạo môi trường ảo Python
Yêu cầu **Python 3.10+** (khuyến nghị Python 3.12):

```bash
python -m venv .venv

# Kích hoạt trên Windows:
.venv\Scripts\activate
# Kích hoạt trên Linux / macOS:
source .venv/bin/activate
```

### Bước 2: Cài đặt thư viện phụ thuộc
```bash
pip install -r requirements.txt
```

### Bước 3: Cấu hình file `.env`
Sao chép từ `.env.example`:

```bash
# Windows:
copy .env.example .env
# Linux / macOS:
cp .env.example .env
```

Mở `.env` và điền thông tin thực tế (`GATEWAY_ACCESS_TOKEN`, `GEMINI_API_KEY`, ...). Để trống `ESP32_HOST=` để Gateway tự động nhận IP động của Node ESP32 mỗi khi mạch đổi mạng Wi-Fi/Hotspot.

> **Lưu ý:** Có thể để trống `GATEWAY_ACCESS_TOKEN` ban đầu, sau đó chạy `python tools/coreiot_setup.py --env .env` để tự động ghi token, hoặc nhập trực tiếp tại trang cấu hình `http://localhost:8000` (hot-reload không cần khởi động lại).

---

## 3. Thiết lập CoreIOT Cloud

### Cách A: Tự động bằng Script (Khuyến nghị)

```bash
# 1. Tạo Gateway, Rule Chain, Notification, Dashboard và ghi Access Token vào .env
python tools/coreiot_setup.py --env .env

# 2. Sau khi Gateway kết nối lần đầu (tự sinh Camera_AI_01), gán profile và khung giờ cấm:
python tools/coreiot_setup.py --assign-only
# Tuỳ chọn: đặt khung giờ cấm thử nghiệm ban ngày từ 8h -> 17h:
python tools/coreiot_setup.py --assign-only --forbidden 8 17
```

### Cách B: Cấu hình thủ công trên giao diện Web CoreIOT

1. **Tạo Gateway:** Đăng nhập [app.coreiot.io](https://app.coreiot.io) → **Entities** → **Devices** → thêm thiết bị tên `BTL_PC_GATEWAY`, **bắt buộc tích chọn "Is gateway"**, bỏ tích *Overwrite activity time for connected device*, sau đó sao chép **Access Token** dán vào `.env`.
2. **Import Rule Chain:** Vào **Rule chains** → **Import rule chain** → chọn `coreiot/rulechain_btl_camera_ai_security.json` → **Apply changes**.
3. **Tạo Device Profile `Camera_AI`:** Vào **Profiles** → **Device profiles** → tạo profile `Camera_AI` với **Default rule chain** là `BTL Camera AI Security`.
4. **Cấu hình Notification Center:** Tạo Recipients (`Tenant administrators`) và Template (`Rule node`, delivery `Web`), sau đó liên kết vào node `send notification` trong Rule Chain.
5. **Import Dashboard:** Vào **Dashboards** → **Import dashboard** → chọn `coreiot/dashboard_btl_camera_ai.json`.

---

## 4. Khởi chạy hệ thống Local

### 4.1 Khởi chạy đồng bộ bằng 1 lệnh (`run_all.py`)

```bash
# Chế độ thực tế (Webcam + YOLOv8 + Gemini + ESP32 LAN)
python run_all.py

# Chế độ giả lập toàn phần (không cần Webcam và mạch ESP32)
python run_all.py --mock --mock-esp32
```

### 4.2 Khởi chạy riêng lẻ từng tiến trình (phục vụ gỡ lỗi)

```bash
# Terminal 1: Backend Gateway, Edge AI & Local Webserver
python gateway_main.py

# Terminal 2: Giao diện giám sát Streamlit
streamlit run streamlit_app.py --server.port=8501
```

### 4.3 Các cổng dịch vụ & địa chỉ truy cập

| Dịch vụ | Địa chỉ URL | Mô tả chức năng |
| :--- | :--- | :--- |
| **Streamlit Dashboard** | `http://localhost:8501` | Giám sát trạng thái AI, Node ESP32, đồ thị telemetry, log LLM và nhật ký RPC. |
| **Local Webserver** | `http://localhost:8000` | Trang trạng thái tổng quan, nút bật/tắt AI & báo động, form cấu hình nóng (hot-reload). |
| **Video Stream MJPEG** | `http://localhost:8000/video_feed` | Luồng camera trực tiếp cho các thiết bị trong mạng LAN. |
| **Gateway REST API** | `http://localhost:8000/api/status` | API JSON trạng thái kết nối MQTT, số người, ngưỡng AI và trạng thái Node ESP32. |

---

## 5. Kiểm thử tự động (Unit & Integration Test)

Toàn bộ bộ kiểm thử chạy offline hoàn toàn (không cần Internet, webcam hay phần cứng ESP32):

```bash
python -m unittest discover -s tests -v
```

- **`tests/test_gateway.py`:** Kiểm thử hợp đồng MQTT Gateway API, đồng bộ hai chiều `ai_active`, chống echo loop, hot-reload không deadlock, Local Webserver REST API và ghi nhật ký RPC cục bộ.
- **`tests/test_esp32_node.py`:** Dựng máy chủ HTTP giả lập ESP32 kiểm thử đăng ký IP động, polling `/status`, đẩy dữ liệu/ngưỡng AI qua `/update`, tách biệt `alarm_enabled`/`alarm_on` và hành vi báo động tại chỗ.
- **`tests/test_tv3.py`:** Kiểm thử cấu trúc JSON Rule Chain/Dashboard, script khung giờ cấm (khi có Node.js) và luồng REST API của `tools/coreiot_setup.py`.

---

## 6. Kịch bản kiểm chứng vận hành

| Bước | Thao tác thực hiện | Kết quả mong đợi |
| :---: | :--- | :--- |
| **1** | Chạy `python run_all.py` với `GATEWAY_ACCESS_TOKEN` hợp lệ | Gateway kết nối CoreIOT; `Camera_AI_01` tự sinh ở trạng thái Active với profile `Camera_AI`. |
| **2** | Xuất hiện trước Webcam ~2 giây (vượt ngưỡng Quarantine) | Sau chu kỳ Causal Window 5s: Streamlit và CoreIOT cập nhật `people_count`, `anomaly_detected = true` và cảnh báo tiếng Việt từ Gemini. |
| **3** | Tắt công tắc **AI** hoặc **Báo động (ESP32)** từ Streamlit, `:8000` hoặc CoreIOT | Trạng thái đồng bộ tức thì hai chiều không bị lặp/timeout; tắt chức năng báo động sẽ tắt ngay đèn ESP32 và chặn kích hoạt lại. |
| **4** | Đặt khung giờ cấm trùng giờ hiện tại và xuất hiện trước camera | CoreIOT tạo Alarm **Critical**, bật thông báo Notification và gửi RPC `set_alarm(true)` làm nhấp nháy LED1/RGB trên ESP32. |
| **5** | Rời khỏi vùng quan sát của Webcam | Sau 5s, Alarm trên CoreIOT tự chuyển **Cleared** và gửi `set_alarm(false)` tắt báo động trên ESP32. |

---

## 7. Xử lý sự cố thường gặp (Troubleshooting)

| Hiện tượng lỗi | Nguyên nhân | Cách khắc phục |
| :--- | :--- | :--- |
| **CoreIOT từ chối kết nối (rc=4 hoặc rc=5)** | Sai `GATEWAY_ACCESS_TOKEN` hoặc chưa tạo Gateway. | Kiểm tra Access Token của `BTL_PC_GATEWAY` trên CoreIOT và cập nhật vào `.env` hoặc tại `http://localhost:8000`. |
| **Không thấy `Camera_AI_01` tự sinh** | Gateway chưa bật cờ `Is gateway`. | Mở `BTL_PC_GATEWAY` trên CoreIOT, bật **Is gateway**, lưu lại và khởi động lại `gateway_main.py`. |
| **Camera báo "Waiting for Video Frame"** | Webcam đang bị ứng dụng khác chiếm hoặc sai `CAMERA_INDEX`. | Đóng ứng dụng đang dùng camera hoặc đổi `CAMERA_INDEX=1` trong `.env`. |
| **Node ESP32 không kết nối được tới cổng 8000** | Windows Firewall chặn kết nối LAN hoặc khác subnet Wi-Fi. | Cho phép Python qua Windows Firewall (*Private networks*) và đảm bảo PC cùng mạng Wi-Fi 2.4 GHz với ESP32. |
| **Xung đột cổng `8000` hoặc `8501`** | Tiến trình cũ chưa dừng hẳn. | Đổi `WEBSERVER_PORT` trong `.env` hoặc kết thúc tiến trình Python cũ. |
