# CoreIOT Cloud & Tự động hóa (Thành viên 3 – T15, T11, T12, T13)

Phần Cloud của hệ thống: nhận dữ liệu từ **BTL_PC_GATEWAY** (TV2), tự sinh thiết bị con **Camera_AI_01**, hiển thị Dashboard, điều khiển RPC ngược về Gateway, và RuleChain tự tạo cảnh báo + thông báo chuông đỏ khi có người trong **khung giờ cấm**.

```text
 Webcam ─► vision_agent.py (TV1: YOLOv8 + Gemini)
              │ {people_count, anomaly_detected, llm_alert} mỗi 5s
              ▼
         gateway_main.py (TV2: paho-mqtt)  ── MQTT 1883 ──►  CoreIOT  (TV3)
           v1/gateway/connect   {"device":"Camera_AI_01"}       ├─ Device BTL_PC_GATEWAY (Is gateway)
           v1/gateway/telemetry {"Camera_AI_01":[{ts,values}]}  ├─ Device Camera_AI_01 (tự sinh, profile Camera_AI)
           v1/gateway/rpc  ◄──── set_ai_status / get_ai_status ─┤   └─ Rule Chain "BTL Camera AI Security"
                                                                 │        Lưu telemetry → Đọc khung giờ cấm → Script lọc
                                                                 │          True → Create Alarm → Send Notification 🔔
                                                                 │          False → Clear Alarm
                                                                 └─ Dashboard: Thẻ số người, Đồ thị, Switch RPC, Bảng Alarm
```

## 1. Cấu trúc thư mục

```text
BTL_IoT_TV3/
├── coreiot/
│   ├── rulechain_btl_camera_ai_security.json  # T12 – Import vào Rule chains
│   ├── dashboard_btl_camera_ai.json           # T11 – Import vào Dashboards
│   ├── notification_template.json             # T13 – Nội dung mẫu thông báo (tham khảo)
│   └── scripts/                               # Script của từng node (copy-paste khi vẽ tay)
├── tools/
│   ├── coreiot_setup.py        # Tự động tạo Gateway/RuleChain/Profile/Notification/Dashboard qua REST API
│   ├── gateway_simulator.py    # Giả lập Gateway để test Cloud khi chưa có code TV2/Webcam
│   ├── coreiot_templates.py    # Nguồn sinh các file JSON ở trên
│   └── export_templates.py     # Xuất lại thư mục coreiot/
├── tests/test_tv3.py           # Test logic khung giờ cấm + JSON + script setup (offline)
├── patches/tv2_connect_device_type.patch   # (Tuỳ chọn) đề xuất 1 dòng cho TV2
└── .env.example
```

## 2. Hai cách thực hiện

| | Cách A – Script tự động | Cách B – Làm tay trên giao diện |
|---|---|---|
| Thời gian | ~1 phút | ~30–45 phút |
| Khi nào dùng | Dựng nhanh / dựng lại môi trường | Khi cần **chụp ảnh từng bước cho báo cáo** (đề yêu cầu "kéo thả") |

Khuyến nghị: dùng **Cách B** để quay/chụp màn hình báo cáo; dùng Cách A khi cần sửa nhanh hoặc khôi phục.

### Cách A – Script tự động

```bash
cd BTL_IoT_TV3
pip install requests python-dotenv paho-mqtt
cp .env.example .env          # điền COREIOT_USERNAME (mật khẩu có thể để trống, script sẽ hỏi)

python tools/coreiot_setup.py --tv2-env ../BTL_IoT_TV2/.env
```

Script in ra **Access Token** của `BTL_PC_GATEWAY` và ghi thẳng vào `.env` của TV2. Chạy lại nhiều lần không bị tạo trùng.

Sau khi TV2 chạy Gateway lần đầu (CoreIOT tự sinh `Camera_AI_01`), chạy thêm:

```bash
python tools/coreiot_setup.py --assign-only            # gán Camera_AI_01 vào profile Camera_AI
python tools/coreiot_setup.py --assign-only --forbidden 22 6   # (tuỳ chọn) đặt khung giờ cấm
```

---

## 3. T15 – Đồng bộ IoT Gateway local với CoreIOT (2.0đ)

**Bước 1 – Tạo Gateway.** `Entities → Devices → + → Add new device`
- Name: `BTL_PC_GATEWAY`
- ✅ Tích **Is gateway** (bắt buộc – nếu thiếu, CoreIOT sẽ coi đây là thiết bị thường và không tự sinh thiết bị con)
- Bỏ tích *Overwrite activity time for connected device*
- Add.

**Bước 2 – Lấy Access Token.** Mở `BTL_PC_GATEWAY` → tab *Details* → **Copy access token** (hoặc *Manage credentials*). Gửi cho TV2 điền vào `.env` (`GATEWAY_ACCESS_TOKEN=`) hoặc nhập ở `http://localhost:8000` (trang cấu hình T07 của TV2).

**Bước 3 – Chạy Gateway.** Bên TV2: `python run_all.py --mock` (không cần webcam) hoặc `python run_all.py`.
Nếu chưa có máy TV2, TV3 tự test bằng:
```bash
python tools/gateway_simulator.py --token <ACCESS_TOKEN>
```

**Bước 4 – Kiểm tra tự sinh thiết bị con.**
- `Devices` xuất hiện **Camera_AI_01** (không tạo tay!), trạng thái *Active*.
- `BTL_PC_GATEWAY → Relations`: có quan hệ **Created** → `Camera_AI_01`.
- `Camera_AI_01 → Latest telemetry`: `people_count`, `anomaly_detected`, `llm_alert` cập nhật mỗi 5 giây.
- `BTL_PC_GATEWAY → Latest telemetry`: không có 3 khoá trên (dữ liệu nằm ở thiết bị con – đúng Gateway API).

**Bước 5 – Gán profile cho thiết bị con.** Thiết bị tự sinh nhận profile `default`. Sau khi tạo profile `Camera_AI` ở mục T12, mở `Camera_AI_01 → Edit → Device profile = Camera_AI → Save` (hoặc `coreiot_setup.py --assign-only`). Chỉ cần làm 1 lần.

> Tuỳ chọn: nhờ TV2 áp dụng `patches/tv2_connect_device_type.patch` (thêm `"type": "Camera_AI"` vào bản tin connect). Khi đó CoreIOT tự gán profile `Camera_AI` ngay lúc tự sinh, không cần Bước 5. Đây là trường chuẩn của Gateway API, không đổi key dữ liệu nào.

📸 Ảnh báo cáo: Gateway có tick *Is gateway*; danh sách Devices có Camera_AI_01; tab Relations; tab Latest telemetry; log console của TV2 "Kết nối CoreIOT thành công".

---

## 4. T12 – RuleChain cho tính năng thông minh (1.0đ)

### 4.1 Import Rule Chain
`Rule chains → + → Import rule chain` → chọn `coreiot/rulechain_btl_camera_ai_security.json` → mở ra → **Apply changes** (✔ góc dưới phải).

### 4.2 Gắn Rule Chain cho Camera_AI_01
`Profiles → Device profiles → + → Create new device profile`
- Name: `Camera_AI`
- **Default rule chain:** `BTL Camera AI Security`
- Add → rồi gán Camera_AI_01 vào profile này (mục 3, bước 5).

> Dùng profile riêng thay vì sửa Root Rule Chain để không ảnh hưởng các thiết bị khác trong tài khoản.

### 4.3 Giải thích luồng (để thuyết trình / vẽ tay)

| # | Node (tên trong thư viện) | Cấu hình | Nhánh ra |
|---|---|---|---|
| 1 | **message type switch** (Filter) | – | Post telemetry → 2; Post attributes → 3; RPC Request to Device → 4 |
| 2 | **save timeseries** (Action) | TTL 0 | Success → 5 |
| 3 | **save attributes** (Action) | Client scope | – |
| 4 | **rpc call request** (Action) | Timeout 60s | – *(bắt buộc, thiếu node này Switch RPC sẽ timeout)* |
| 5 | **originator attributes** (Enrichment) | Server attributes: `forbidden_start_hour`, `forbidden_end_hour` → Metadata | Success → 6 |
| 6 | **script** (Filter) – *Có người trong khung giờ cấm?* | `scripts/1_filter_khung_gio_cam.js` | True → 7; False → 8 |
| 7 | **create alarm** (Action) | Type `Xâm nhập ngoài giờ`, Severity **Critical**, details = `scripts/2_create_alarm_details.js` | Created → 9 |
| 8 | **clear alarm** (Action) | Type `Xâm nhập ngoài giờ`, details = `scripts/3_clear_alarm_details.js` | – |
| 9 | **script** (Transformation) – *Chuẩn bị nội dung thông báo* | `scripts/4_transform_thong_bao.js` | Success → 10 (T13) |

Logic node 6 (rút gọn):
```js
var hourVN = Math.floor(ts / 3600000 + 7) % 24;        // đổi sang giờ Việt Nam
inForbidden = startH < endH ? (h >= startH && h < endH) : (h >= startH || h < endH);
return people_count > 0 && inForbidden;                 // mặc định cấm 22h -> 6h
```
- Dùng `metadata.ts` (thời điểm đo do Gateway gửi) chứ không dùng giờ server → đúng thời điểm thực.
- Hỗ trợ khung giờ qua nửa đêm (22h→6h) lẫn trong ngày (8h→17h).
- Alarm chỉ có **1 bản ghi đang hoạt động** cho mỗi đợt xâm nhập: các bản tin tiếp theo chỉ *Updated* (cập nhật `max_people`, `count_updates`), không tạo trùng. Khi `people_count = 0` hoặc hết khung giờ cấm → tự **Clear**.

### 4.4 Đổi khung giờ cấm (không sửa code)
`Camera_AI_01 → Attributes → Server attributes → +`:
- `forbidden_start_hour` (Integer) = `22`
- `forbidden_end_hour` (Integer) = `6`

**Demo ban ngày:** đặt `8` → `17` (hoặc dùng simulator `--fake-hour 23`, xem mục 7).

---

## 5. T13 – Gửi cảnh báo notification (0.5đ)

*(Cách A đã làm sẵn – bỏ qua nếu chạy script thành công.)*

1. **Recipients:** `Notification center → Recipients → + Add recipients` → Name `BTL – Tenant administrators`, Type *Platform users*, User filter **Tenant administrators** → Add.
2. **Template:** `Notification center → Templates → + Add template`
   - Name `BTL – Cảnh báo xâm nhập ngoài giờ`, Type **Rule node**, Delivery method ✅ **Web**
   - Subject: `🚨 Xâm nhập ngoài giờ – ${deviceName}`
   - Message: `Phát hiện ${people_count} người lúc ${hour_vn}h (khung giờ cấm). AI: ${llm_alert}`
   - Icon `notifications_active`, màu đỏ `#D12730` → Add.
3. **Nối vào RuleChain:** mở `BTL Camera AI Security`, kéo node **send notification** (gõ "notification" ở ô tìm kiếm node) → chọn Template + Recipients ở trên → nối từ node *Chuẩn bị nội dung thông báo* bằng nhánh **Success** → Apply changes.

Kết quả: mỗi khi Alarm **mới được tạo**, quả chuông 🔔 góc trên phải CoreIOT hiện số đỏ và nội dung có câu cảnh báo tiếng Việt do Gemini sinh ra. (Chỉ gửi khi *Created*, không gửi lặp mỗi 5 giây.)

📸 Ảnh báo cáo: toàn cảnh RuleChain (bật *Debug mode* ở node script để chụp input/output), Alarm trong tab *Alarms* của Camera_AI_01, chuông đỏ + nội dung thông báo.

---

## 6. T11 – Dashboard (1.0đ)

### Import nhanh
`Dashboards → + → Import dashboard` → `coreiot/dashboard_btl_camera_ai.json`. Alias `Camera_AI_01` chọn thiết bị **theo tên**, không cần sửa ID.

> File được viết để tương thích ThingsBoard 3.x–4.x. Nếu phiên bản CoreIOT báo lỗi widget khi import, làm tay theo bảng dưới (cũng là cách để chụp ảnh "kéo thả").

### Làm tay (kéo thả)
1. `Dashboards → + → Create new dashboard` → Title `BTL IoT – Giám sát Camera AI` → mở → ✏️ Edit.
2. **Entity aliases** (biểu tượng ở thanh công cụ) → Add alias: Name `Camera_AI_01`, Filter type *Single entity*, Device = `Camera_AI_01`.
3. Thêm widget (`+ Add widget`):

| Widget | Thư viện | Loại / Dữ liệu | Cài đặt chính |
|---|---|---|---|
| Thẻ **Số người hiện tại** | Cards → *Value card* (hoặc *Simple card*) | Latest – `people_count` | Units `người`, decimals 0 |
| Thẻ **Trạng thái an ninh** | Cards → *Value card* | Latest – `anomaly_detected` | Post-processing: `return value ? 'CÓ NGƯỜI' : 'Bình thường';` |
| **Đồ thị lượng người** | Charts → *Time series line chart* (bản cũ: *Timeseries Line Chart*) | Time series – `people_count` | Realtime, last 30 min, aggregation None |
| **Công tắc an ninh AI (RPC)** | Control widgets → *Switch control* (bản mới: *Single switch*) | Target device: alias `Camera_AI_01` | Retrieve value: **RPC**; Get method `get_ai_status`; Set method `set_ai_status`; Parse value `return data === true \|\| data === 'true';`; Convert value `return value;`; RPC timeout **10000 ms** |
| **Bảng cảnh báo** | Alarm widgets → *Alarms table* | Alarm source: alias `Camera_AI_01` | Status: Any; cho phép Acknowledge/Clear |
| **Lịch sử cảnh báo LLM** | Cards → *Timeseries table* | `people_count`, `anomaly_detected`, `llm_alert` | Last 1 hour |

4. Save (💾).

⚠️ Switch phải trỏ tới **Camera_AI_01** (thiết bị con), không phải `BTL_PC_GATEWAY` – CoreIOT tự chuyển RPC qua Gateway theo dạng `{"device":"Camera_AI_01","data":{"id":…,"method":"set_ai_status","params":true}}` trên `v1/gateway/rpc`, code TV2 đã xử lý đúng dạng này.

---

## 7. Kịch bản kiểm thử end-to-end (dùng khi demo)

| # | Thao tác | Kết quả mong đợi | Task |
|---|---|---|---|
| 1 | TV2 chạy `run_all.py` với token của Gateway | Camera_AI_01 tự xuất hiện, Active | T15 |
| 2 | Đứng trước webcam ~2 giây | Thẻ "Số người" = 1 sau ≤ 5s, đồ thị tăng, bảng LLM có câu Gemini | T11 |
| 3 | Gạt Switch OFF trên Dashboard | Không quay vòng/timeout; Streamlit (TV2) đổi trạng thái AI = Tắt; số người về 0 | T11 + RPC |
| 4 | Gạt Switch ON | AI bật lại; mở lại dashboard thì Switch hiển thị đúng trạng thái (get_ai_status) | T11 + RPC |
| 5 | Đặt khung giờ cấm bao trùm giờ hiện tại (vd `8`→`17`) rồi đứng trước webcam | Alarm **Critical "Xâm nhập ngoài giờ"** xuất hiện; chuông 🔔 đỏ | T12 + T13 |
| 6 | Rời khỏi khung hình | Alarm chuyển **Cleared** | T12 |
| 7 | Trả khung giờ về `22`→`6`, đứng trước webcam | Không có Alarm (đang trong giờ cho phép) | T12 |

Không có webcam/máy TV2? Dùng simulator (giờ giả 23h nằm trong khung cấm mặc định):
```bash
python tools/gateway_simulator.py --token <TOKEN> --people 2 --fake-hour 23 --count 3   # tạo Alarm + chuông
python tools/gateway_simulator.py --token <TOKEN> --people 0 --fake-hour 23 --count 1   # Clear Alarm
```
*(Simulator gửi bản tin với timestamp lùi về 23h gần nhất, nên điểm dữ liệu sẽ nằm ở quá khứ trên đồ thị – chỉ dùng để test RuleChain. Chỉ chạy 1 Gateway (TV2 hoặc simulator) tại một thời điểm.)*

Chạy test offline (không cần Internet, cần Node.js để test script JS):
```bash
python -m unittest discover -s tests -v
```

---

## 8. Xử lý sự cố

| Hiện tượng | Nguyên nhân | Cách khắc phục |
|---|---|---|
| Không thấy Camera_AI_01 tự sinh | Gateway chưa tích *Is gateway* | Edit `BTL_PC_GATEWAY` → tích **Is gateway** → TV2 khởi động lại Gateway |
| Có Camera_AI_01 nhưng không có Alarm | Thiết bị vẫn ở profile `default` (dùng Root Rule Chain) | Đổi profile sang `Camera_AI` (mục 3 bước 5) |
| Không có Alarm dù đúng profile | Giờ hiện tại không nằm trong khung cấm | Kiểm tra Server attributes; bật *Debug mode* ở node script → tab Events xem `True/False` |
| Switch quay vòng rồi báo timeout | Switch trỏ vào Gateway / thiếu node *rpc call request* / Gateway offline | Trỏ Target device = Camera_AI_01; giữ nhánh *RPC Request to Device*; kiểm tra TV2 đang chạy |
| Có Alarm nhưng không có chuông | Chưa nối node *send notification* hoặc Recipients không chứa tài khoản đang đăng nhập | Kiểm tra mục 5; Recipients = *Tenant administrators* |
| Import Dashboard lỗi widget | Khác phiên bản widget của CoreIOT | Tạo tay theo mục 6 |
| `rc=5` khi Gateway kết nối | Sai token | Copy lại Access Token của `BTL_PC_GATEWAY` |

## 9. Ghi chú phối hợp với TV2

- Code TV2 đã khớp Gateway API: connect / telemetry / RPC reply `{"device","id","data"}` trên `v1/gateway/rpc` → Switch không bị timeout.
- TV2 còn publish thêm `v1/gateway/rpc/response/{id}` theo đặc tả nhóm. Topic này **không thuộc** Gateway API chuẩn của ThingsBoard nên CoreIOT bỏ qua; phản hồi thật đi qua `v1/gateway/rpc`. Nếu thấy Gateway bị ngắt kết nối ngay sau mỗi lệnh RPC, nhờ TV2 bỏ dòng publish `spec_topic`.
- Patch tuỳ chọn `patches/tv2_connect_device_type.patch`: áp dụng bằng `git apply` hoặc sửa tay 1 dòng trong `mqtt_gateway.py`.

## 10. Bổ sung Node ESP32 (YoloUNO) – thiết bị con thứ 2

RuleChain trong gói này đã có sẵn nhánh **Alarm Created → RPC `set_alarm(true)`** và **Alarm Cleared → `set_alarm(false)`** gửi tới `ESP32_Node_01`. Simulator có thêm cờ `--esp32` để giả lập node:

```bash
python tools/gateway_simulator.py --token <TOKEN> --esp32
```

Hướng dẫn đầy đủ (firmware PlatformIO, Gateway TV2, các bước trên CoreIOT) xem gói `BTL_IoT_ESP32`.
