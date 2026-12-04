# BTL IoT – Node ESP32 (YoloUNO): Web Server trên thiết bị + báo động tại chỗ

Gói này đưa mạch **YoloUNO (ESP32-S3)** vào hệ thống theo đúng khung bài **LAB4 – Web Server cấu hình ESP32-S3**. ESP32 tự chạy Web Server (**T07**), vào cùng mạng Wi-Fi với laptop, được Gateway điều phối (**T08**), và **nhấp nháy LED1 báo động** khi CoreIOT phát hiện xâm nhập ngoài giờ (**T12**).

Đọc trước file `DAC_TA_BO_SUNG_ESP32.md`, là chuẩn chung cho cả nhóm. Tài liệu này thay thế toàn bộ bản Yolo:Bit/USB Serial trước đó.

## 1. Các file trong gói

```text
BTL_IoT_ESP32/
├── DAC_TA_BO_SUNG_ESP32.md              # Bổ sung đặc tả – gửi cả nhóm
├── firmware/BTL_ESP32_Node/             # Project PlatformIO (khung LAB4)
│   ├── platformio.ini
│   ├── include/global.h, mainserver.h
│   └── src/global.cpp, mainserver.cpp, main.cpp
└── tv2_gateway/                         # Chép đè vào BTL_IoT_TV2
    ├── esp32_node.py                    # (mới) liên kết Gateway <-> ESP32 qua HTTP/LAN
    ├── test_esp32_node.py               # (mới) test với ESP32 giả, không cần mạch
    ├── gateway_main.py, mqtt_gateway.py, web_server.py, streamlit_app.py,
    ├── config.py, state_store.py, requirements.txt, .env.example   # (đã sửa)
    └── tv2_esp32.patch                  # cùng nội dung dạng diff so với code TV2 gốc
```

Phần CoreIOT (RuleChain, simulator `--esp32`) nằm trong gói **BTL_IoT_TV3.zip** mới. Code TV1 (`vision_agent.py`) **không phải sửa**.

⚠️ Nếu trước đó đã chép các file Yolo:Bit vào `BTL_IoT_TV2`, hãy xoá `yolobit_bridge.py` và `test_yolobit.py`.

## 2. Thiết bị

| Mục | Ghi chú |
|---|---|
| YoloUNO (ESP32-S3) + cáp USB-C | Mạch dùng ở LAB4 |
| 2 LED + 2 điện trở 220 Ω | **LED1 → GPIO48 (đèn báo động)**, **LED2 → GPIO41**, giống LAB4 |
| Module còi (tuỳ chọn) | Có thì đặt `-DBUZZER_PIN=<chân>` trong `platformio.ini`, không có thì giữ `-1` |
| Mạng Wi-Fi **2,4 GHz** | Laptop và ESP32 phải ở **cùng một mạng**. Nên dùng hotspot điện thoại hoặc router phòng lab. Wi-Fi trường thường chặn các máy nói chuyện với nhau. |

## 3. Cách hệ thống hoạt động

1. ESP32 khởi động ở **chế độ AP** (`ESP32-BTL-TEAMxx`). Điện thoại vào `http://192.168.4.1` → **Cài đặt**, nhập SSID, mật khẩu router và **IP laptop chạy Gateway**.
2. ESP32 chuyển sang **STA**, nhận IP. `main_server_task` trả semaphore `xBinarySemaphoreInternet`.
3. `internet_task` nhận semaphore, gọi `GET http://<laptop>:8000/api/esp32/register?ip=...` để **đăng ký với Gateway**, sau đó nhắc lại mỗi 60 s.
4. Gateway hỏi vòng `/status` mỗi 5 s và đẩy trạng thái `alarm_on` của `ESP32_Node_01` lên CoreIOT. Gateway cũng đẩy số người đếm được xuống `/update` để dashboard trên ESP32 hiển thị.
5. CoreIOT tạo Alarm xâm nhập → RuleChain gửi RPC `set_alarm(true)` → Gateway gọi `/alarm?state=on` → **LED1 nhấp nháy**.
6. Nhấn **BOOT** thì ESP32 quay về AP, giống LAB4.

---

## Phần A – Nạp firmware (TV2)

**A1.** Mở thư mục `firmware/BTL_ESP32_Node` bằng VS Code + PlatformIO. Nếu nhóm có project template YoloUNO của môn học: giữ `platformio.ini` của template (chỉ cần có `monitor_speed = 115200`), rồi chép `include/` và `src/` của gói này vào.

**A2.** Trong `src/global.cpp`, đổi `ESP32-BTL-TEAM01` thành số nhóm.

**A3.** Kiểm tra chân LED trong `include/mainserver.h` khớp với cách đấu dây.

**A4.** Bấm **Build**, rồi **Upload**, rồi mở **Serial Monitor** (115200).

> ✔ **Checkpoint A.** Serial Monitor in ra `AP IP address: 192.168.4.1` và `HTTP server started`.

## Phần B – Web Server trên ESP32 (T07)

| # | Thao tác | Kết quả mong đợi |
|---|---|---|
| B1 | Điện thoại vào Wi-Fi `ESP32-BTL-TEAMxx` (mật khẩu `12345678`), mở `http://192.168.4.1` | Dashboard "BTL IoT – Node ESP32" hiện ra; Gateway **OFFLINE** (bình thường) |
| B2 | Bấm **Bật thử** rồi **Tắt báo động** | Thẻ báo động chuyển đỏ nhấp nháy, LED1 nhấp nháy. Tắt thì LED1 tắt, "Số lần tắt tại chỗ" tăng 1. |
| B3 | Bấm **Bật / Tắt** ở thẻ LED2 | LED2 sáng/tắt theo |
| B4 | Trên laptop chạy `ipconfig`, ghi lại **IPv4 Address** của card Wi-Fi | ví dụ `192.168.1.10` |
| B5 | Dashboard → **Cài đặt** → nhập SSID, mật khẩu router (2,4 GHz) và **IP laptop** → **Kết nối** | Hiện `Connecting....`, điện thoại bị ngắt khỏi AP |
| B6 | Xem Serial Monitor | `STA IP address: 192.168.x.y`, `[NET] Internet ready`. Nếu Gateway chưa chạy thì có thêm dòng `[NET] Register failed...` (bình thường, cứ 5 s thử lại). |
| B7 | Điện thoại vào lại router, mở `http://192.168.x.y` | Dashboard mở được qua IP mới |
| B8 | Nhấn **BOOT** | `AP IP address: 192.168.4.1` xuất hiện lại |

Nhánh lỗi: nhập sai mật khẩu ở B5 thì sau 10 s log phải hiện `WiFi connect failed! Back to AP.`

> ✔ **Checkpoint B.** B1–B8 đều đạt. Ảnh dashboard ESP32 và Serial Monitor là minh chứng cho **T07**.

## Phần C – Gateway trên laptop (TV2)

**C1.** Chép các file trong `tv2_gateway/` đè vào `BTL_IoT_TV2` (không chép file `.patch`). Nếu còn `yolobit_bridge.py` / `test_yolobit.py` thì xoá đi.

**C2.** Chạy test (không cần mạch):
```cmd
py -3.12 -m unittest test_esp32_node test_gateway -v
```

**C3.** Lần đầu chạy, **cho phép Python qua Windows Firewall** (chọn *Private networks*). Nếu không, ESP32 sẽ không gọi được cổng 8000 của laptop.
```cmd
py -3.12 run_all.py          (hoặc: py -3.12 run_all.py --mock  nếu chưa dùng webcam)
```

**C4.** Đưa ESP32 về STA (làm lại B5 nếu cần). Trong khoảng 5 s:
- Serial Monitor in `[NET] Registered with Gateway 192.168.1.10`.
- Log Gateway in `ESP32 ESP32_Node_01 đăng ký tại IP ...` rồi `Thiết bị con 'ESP32_Node_01' -> ONLINE`.
- Streamlit (`http://localhost:8501`) có khung **Node ESP32 (YoloUNO)**, có link mở Web Server của ESP32.
- Dashboard trên ESP32 chuyển Gateway **ONLINE**, ô "Số người" cập nhật theo webcam.

Chưa có mạch? Chạy `py -3.12 run_all.py --mock --mock-esp32` để giả lập.

> ✔ **Checkpoint C.** Gạt công tắc **Báo động ESP32** trên Streamlit thì LED1 nhấp nháy. Đây là minh chứng cho **T08** (Gateway phân phối lệnh xuống thiết bị trong mạng local) và **T10**.

## Phần D – CoreIOT (TV3)

Chưa có mạch hoặc code TV2 vẫn làm được, bằng simulator trong gói TV3 mới. Mỗi lúc chỉ chạy **một** Gateway (simulator hoặc code TV2):
```cmd
py -3.12 tools\gateway_simulator.py --token <TOKEN> --esp32
```

**D1 (T15).** Vào **Devices**: có thêm `ESP32_Node_01` ở trạng thái Active (**không tạo tay**). Tab Latest telemetry có `alarm_on`. `BTL_PC_GATEWAY` → Relations có **2** quan hệ *Created*.

**D2 (T12).** Mở rule chain **BTL Camera AI Security**, thêm 3 node:

| # | Node (thư viện) | Cấu hình | Nối vào |
|---|---|---|---|
| 1 | **script** (Transformation) – `Lệnh bật báo động ESP32` | `coreiot/scripts/6_bat_bao_dong_esp32.js` | từ *create alarm* bằng nhánh **Created** |
| 2 | **script** (Transformation) – `Lệnh tắt báo động ESP32` | `coreiot/scripts/7_tat_bao_dong_esp32.js` | từ *clear alarm* bằng nhánh **Cleared** |
| 3 | **change originator** (Transformation) – `Chuyển sang ESP32_Node_01` | Originator source **Entity**, Type **Device**, Name pattern `ESP32_Node_01` | từ node 1 và node 2 bằng nhánh **Success** |

Nối node 3 tới node **rpc call request** có sẵn (*Gửi RPC xuống Gateway*) bằng nhánh **Success**, rồi bấm ✓ Apply.

Script bật báo động:
```js
return {msg: {method: 'set_alarm', params: true}, metadata: metadata, msgType: msgType};
```
Script tắt giống hệt, chỉ đổi `true` thành `false`.

**D3 (T11).** Trên Dashboard, bấm Edit mode, thêm alias `ESP32_Node_01` (Single entity → Device), rồi thêm:
- **Thẻ giá trị** cho key `alarm_on`, nhãn *Báo động ESP32*, post-processing:
  ```js
  return (value === true || value === 'true') ? 'ĐANG BÁO ĐỘNG' : 'Tắt';
  ```
- **Switch control** trỏ alias `ESP32_Node_01`:
  - Retrieve value: **RPC**, method `get_alarm`
  - Set value method: `set_alarm`
  - Parse value: `return data === true || data === 'true';`
  - RPC timeout: `10000`
- Nếu font lỗi, dán vào ô **Widget CSS**:
  ```css
  *:not(.mat-icon):not(.material-icons) { font-family: Arial, "Segoe UI", sans-serif !important; }
  ```

Cuối cùng bấm **Save**.

## Phần E – Kiểm thử end-to-end

| # | Thao tác | Kết quả mong đợi |
|---|---|---|
| E1 | Gạt Switch **Báo động ESP32** trên CoreIOT sang ON | LED1 nhấp nháy, dashboard ESP32 đỏ nhấp nháy, Switch không báo timeout |
| E2 | Bấm **Tắt báo động** trên web của ESP32 | LED1 tắt; CoreIOT nhận `alarm_on = false` và `alarm_ack = true` |
| E3 | Đặt khung giờ cấm bao trùm giờ hiện tại, rồi đứng trước webcam | Alarm Critical + chuông đỏ + **LED1 tự nhấp nháy**; dashboard ESP32 hiện số người |
| E4 | Rời khỏi khung hình | Alarm Cleared, **LED1 tự tắt** |
| E5 | Rút nguồn ESP32 | Sau khoảng 10–15 s, Streamlit báo OFFLINE và Gateway gửi `disconnect` cho `ESP32_Node_01` (trạng thái trên CoreIOT có thể chuyển Inactive sau một lúc) |

## Xử lý sự cố

| Hiện tượng | Nguyên nhân / Cách xử lý |
|---|---|
| `[NET] Register failed, HTTP code -1` lặp mãi | ESP32 không gọi được laptop: (1) sai IP Gateway ở `/settings`; (2) **Windows Firewall chặn cổng 8000**, cần cho phép Python trên *Private network*; (3) laptop và ESP32 không cùng mạng; (4) Wi-Fi trường chặn các máy nói chuyện với nhau, đổi sang hotspot điện thoại. |
| Gateway báo ESP32 OFFLINE dù dashboard ESP32 mở được | IP của ESP32 đã đổi (DHCP). Chờ tối đa 60 s để ESP32 đăng ký lại, hoặc nhấn BOOT rồi kết nối lại. |
| Không thấy Wi-Fi `ESP32-BTL-TEAMxx` | Mật khẩu AP dưới 8 ký tự, hoặc chưa nạp firmware. Xem dòng `softAP failed` trên Serial. |
| Serial Monitor trống | Kiểm tra `-DARDUINO_USB_CDC_ON_BOOT=1` trong `platformio.ini`, hoặc dùng `platformio.ini` của template môn học. |
| LED không sáng nhưng web vẫn đổi trạng thái | Sai chân hoặc đấu ngược cực LED. Kiểm tra `LED1_PIN` / `LED2_PIN`. |
| Switch trên CoreIOT báo timeout | Switch phải trỏ `ESP32_Node_01`; Gateway đang chạy và ESP32 ONLINE trên Streamlit. |
| RuleChain tạo Alarm nhưng LED không nháy | Node *change originator* phải đúng tên `ESP32_Node_01` và đã nối **Success** → *rpc call request*. Bật Debug ở node rpc call request để xem lỗi. |
| Board vào chế độ nạp khi nhấn BOOT | Chỉ nhấn BOOT khi firmware đang chạy, không giữ BOOT lúc reset (GPIO0 là chân strapping). |
