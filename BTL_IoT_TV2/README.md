# IoT Edge Gateway & Local Dashboard (Thành viên 2 – T07, T08, T10)

Hệ thống cầu nối Edge-to-Cloud chạy trên PC, kết nối module nhận diện người **YOLOv8 + Gemini LLM (`vision_agent.py`)** lên nền tảng **CoreIOT Cloud** qua giao thức MQTT Gateway API, đồng thời cung cấp **Local Webserver (T07)** và **Streamlit Dashboard (T10)** để giám sát và điều khiển tại chỗ.

---

## 1. Cấu trúc thư mục

Đặt toàn bộ mã nguồn cùng thư mục với module AI của Thành viên 1:

```text
iot_gateway_project/
├── vision_agent.py       # [TV1] Module Edge AI (YOLOv8n + Quarantine + Gemini LLM)
├── yolov8n.pt            # [TV1] Trọng số mô hình YOLOv8n
├── config.py             # Quản lý cấu hình (.env + gateway_config.json) & hot-reload
├── state_store.py        # Lưu trữ SQLite & trạng thái thời gian thực (thread-safe)
├── mqtt_gateway.py       # [T08] CoreIOT MQTT Gateway Client (paho-mqtt)
├── web_server.py         # [T07] Local Webserver (FastAPI + MJPEG Stream + Form cấu hình)
├── streamlit_app.py      # [T10] Giao diện giám sát & điều khiển cục bộ (Streamlit)
├── gateway_main.py       # Tiến trình lõi điều phối VisionAgent + T08 + T07
├── run_all.py            # Script khởi chạy đồng thời toàn bộ dịch vụ bằng 1 lệnh
├── test_gateway.py       # Bộ Unit/Integration Test kiểm chứng Contract & RPC
├── .env.example          # Mẫu biến môi trường
└── requirements.txt      # Danh sách thư viện Python
```

---

## 2. Cài đặt môi trường & Cấu hình

### Bước 1: Cài đặt thư viện
Yêu cầu **Python 3.10+** (khuyến nghị Python 3.12):

```bash
pip install -r requirements.txt
```

### Bước 2: Tạo file cấu hình `.env`
Sao chép file mẫu và điền thông tin kết nối:

* **Trên Windows (Command Prompt / PowerShell):**
  ```cmd
  copy .env.example .env
  ```
* **Trên Linux / macOS / Git Bash:**
  ```bash
  cp .env.example .env
  ```

Cập nhật các thông số quan trọng trong `.env`:

```env
COREIOT_HOST=app.coreiot.io
COREIOT_PORT=1883
GATEWAY_NAME=BTL_PC_GATEWAY
DEVICE_NAME=Camera_AI_01
GATEWAY_ACCESS_TOKEN=NHAP_ACCESS_TOKEN_CUA_GATEWAY_TU_TV3

GEMINI_API_KEY=NHAP_GEMINI_API_KEY_CUA_TV1
GEMINI_MODEL=gemini-2.0-flash
YOLO_MODEL_PATH=yolov8n.pt
CAMERA_INDEX=0
```

> **Lưu ý:** Có thể bỏ trống token ban đầu và nhập trực tiếp trên giao diện trình duyệt của **Local Webserver (T07)** tại `http://localhost:8000` sau khi khởi chạy; hệ thống sẽ tự lưu vào `gateway_config.json` và nạp lại nóng (hot-reload) không cần khởi động lại chương trình.

---

## 3. Hướng dẫn khởi chạy hệ thống

### Cách 1: Khởi chạy toàn bộ bằng 1 lệnh (Khuyên dùng)
Chạy đồng thời tiến trình lõi (`gateway_main.py`) và giao diện giám sát (`streamlit_app.py`):

* **Chạy thực tế với Webcam & YOLOv8:**
  ```bash
  python run_all.py
  ```
* **Chạy giả lập không cần Webcam (để test kết nối CoreIOT & UI):**
  ```bash
  python run_all.py --mock
  ```

### Cách 2: Chạy tách biệt từng tiến trình (Khi debug)
Mở 2 cửa sổ terminal riêng biệt:

```bash
# Terminal 1: Chạy Edge AI + MQTT Gateway (T08) + Local Webserver (T07)
python gateway_main.py

# Terminal 2: Chạy giao diện giám sát Streamlit (T10)
streamlit run streamlit_app.py --server.port=8501
```

### Các địa chỉ truy cập sau khi khởi chạy
* **Streamlit Monitoring & Control UI (T10):** `http://localhost:8501`
* **Local Webserver & Cấu hình nhanh (T07):** `http://localhost:8000`
* **Luồng Camera trực tiếp qua mạng LAN (MJPEG):** `http://<IP_LAN_CUA_MAY>:8000/video_feed`

---

## 4. Kiểm thử tự động (Unit & Integration Test)

Chạy bộ kiểm thử `test_gateway.py` để xác minh định dạng gói tin Telemetry, cơ chế phản hồi RPC và các endpoint của Webserver trước khi nối mạng thực tế:

```bash
python -m unittest test_gateway.py -v
```

Bộ test kiểm tra 3 hạng mục cốt lõi:
1. `test_telemetry_contract_format`: Đảm bảo payload xuất ra khớp 100% cấu trúc `{"Camera_AI_01": [{"ts": ..., "values": {...}}]}`.
2. `test_rpc_set_and_get_ai_status`: Giả lập CoreIOT gửi lệnh tắt/bật AI (`set_ai_status`) và hỏi trạng thái (`get_ai_status`), xác nhận Gateway phản hồi boolean về đúng topic `v1/gateway/rpc/response/{request_id}`.
3. `test_webserver_endpoints_and_config_reload`: Kiểm tra endpoint `/api/ai/toggle` và chức năng lưu cấu hình qua form HTML `/config`.

---

## 5. Quy trình kiểm thử tích hợp với Thành viên 1 & Thành viên 3

### A. Phối hợp với Thành viên 1 (Edge AI – `vision_agent.py`)
1. **Kiểm tra chiếm dụng Webcam:** Đảm bảo chỉ chạy duy nhất `gateway_main.py` (hoặc `run_all.py`), không mở song song file `vision_agent.py` độc lập để tránh lỗi tranh chấp `cv2.VideoCapture(0)`.
2. **Kiểm tra bộ lọc Quarantine (15 frames) & Causal Window (5s):**
   * Bước vào vùng nhìn camera và giữ nguyên vị trí tối thiểu ~1–2 giây (đủ 15 frame liên tiếp có `conf > 0.6`).
   * Quan sát trên **Streamlit UI (T10)** hoặc console: đúng sau mỗi chu kỳ **5 giây**, `people_count` cập nhật số người thực tế, `anomaly_detected` chuyển sang `true`, và tab **Log Lịch Sử Cảnh Báo LLM** hiển thị câu cảnh báo tiếng Việt từ Gemini.
3. **Kiểm tra đồng bộ bật/tắt AI:** Gạt nút **Kích hoạt nhận diện & cảnh báo AI** trên Sidebar của Streamlit -> xác nhận khung hình camera vẫn chạy bình thường nhưng `people_count` trả về `0` và không gọi API Gemini gây tốn quota.

### B. Phối hợp với Thành viên 3 (CoreIOT Cloud & Dashboard)
1. **Kiểm tra đăng ký thiết bị con (`v1/gateway/connect`):**
   * Sau khi điền `GATEWAY_ACCESS_TOKEN` của `BTL_PC_GATEWAY` và chạy `gateway_main.py`, kiểm tra trên CoreIOT mục **Devices**: thiết bị con `Camera_AI_01` phải tự động được tạo (hoặc chuyển sang trạng thái **Active/Online**).
2. **Kiểm tra luồng Telemetry (`v1/gateway/telemetry`):**
   * Mở tab **Latest telemetry** của thiết bị `Camera_AI_01` trên CoreIOT.
   * Xác nhận 3 khóa dữ liệu cập nhật đều đặn mỗi 5 giây:
     * `people_count` (số nguyên)
     * `anomaly_detected` (boolean `true`/`false`)
     * `llm_alert` (chuỗi văn bản cảnh báo)
3. **Kiểm tra điều khiển 2 chiều RPC (`v1/gateway/rpc`):**
   * Trên Dashboard của CoreIOT, gạt **Switch Widget** điều khiển AI sang **OFF** rồi **ON**.
   * Kiểm tra 3 dấu hiệu đồng bộ thành công:
     * Switch Widget trên CoreIOT không bị xoay vòng báo lỗi timeout (do Gateway đã trả về `true`/`false` qua `v1/gateway/rpc/response/{request_id}`).
     * Cột **Trạng thái Module AI** trên Streamlit (`http://localhost:8501`) tự động đổi trạng thái theo đúng nút gạt trên Cloud.
     * Bảng **Nhật ký lệnh điều khiển RPC** trong tab *Gói Tin JSON & Lịch Sử RPC* ghi nhận đầy đủ `request_id`, `method`, `params` và `response_payload`.

---

## 6. Xử lý sự cố thường gặp

| Hiện tượng | Nguyên nhân | Cách khắc phục |
| :--- | :--- | :--- |
| `CoreIOT từ chối kết nối (rc=4/5)` | Sai `GATEWAY_ACCESS_TOKEN` hoặc chưa tạo Gateway trên CoreIOT | Kiểm tra lại Access Token của `BTL_PC_GATEWAY` trong `.env` hoặc cập nhật tại `http://localhost:8000`. |
| `Camera_AI_01 - Waiting for Video Frame` | Webcam đang bị ứng dụng khác chiếm dụng hoặc sai `CAMERA_INDEX` | Tắt Zoom/OBS/tab trình duyệt dùng camera, hoặc đổi `CAMERA_INDEX=1` trong `.env`. |
| Switch Widget trên CoreIOT báo Timeout | Switch Widget gửi RPC trực tiếp tới `BTL_PC_GATEWAY` thay vì thiết bị con `Camera_AI_01` | Cấu hình Target Device của Widget trên CoreIOT Dashboard trỏ đúng vào thiết bị con `Camera_AI_01`. |
| Cổng `8000` hoặc `8501` đã được sử dụng | Tiến trình cũ chưa tắt hẳn | Đổi `WEBSERVER_PORT=8080` trong `.env` hoặc tắt tiến trình Python cũ trong Task Manager. |