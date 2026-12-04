# IoT AI Camera – BTL IoT (HK261)

Hệ thống giám sát an ninh: camera AI (YOLOv8 + Gemini) chạy trên IoT Gateway (PC), node ESP32 (YoloUNO) có Web Server và đèn báo động tại chỗ, đồng bộ với nền tảng CoreIOT.

```text
Webcam ─► vision_agent.py ─► gateway_main.py ══ MQTT ══► CoreIOT
                               │  ▲                       ├─ Camera_AI_01  (AI)
                  HTTP / LAN   ▼  │ /api/esp32/register   ├─ ESP32_Node_01 (báo động)
                           ESP32 YoloUNO                  └─ RuleChain: Alarm ─► RPC set_alarm
                           (Web Server, LED1 báo động)
```

## Cấu trúc

| Đường dẫn | Nội dung | Mục chấm |
|---|---|---|
| `vision_agent.py` | Đếm người YOLOv8 + sinh cảnh báo Gemini | T09, N01 |
| `gateway_main.py`, `mqtt_gateway.py`, `esp32_node.py` | IoT Gateway: MQTT Gateway API, quản lý Node ESP32 trong LAN, phân phối RPC | T08, T15 |
| `web_server.py`, `streamlit_app.py`, `state_store.py`, `config.py` | Trang cấu hình Gateway, giao diện giám sát, lưu lịch sử | T08, T10 |
| `BTL_ESP32_Node/` | Firmware PlatformIO cho YoloUNO (ESP32-S3) theo khung LAB4: Web Server AP/STA, đăng ký Gateway, LED báo động | T07 |
| `coreiot/` | Rule chain, dashboard, mẫu thông báo, script từng node | T11, T12, T13 |
| `tools/` | Script cấu hình CoreIOT qua REST API, simulator Gateway | T15 |
| `tests/` | Test Gateway, Node ESP32 và cấu hình CoreIOT | — |
| `docs/` | Đặc tả bổ sung Node ESP32, hướng dẫn cài đặt | — |

## Chạy nhanh

```bash
cp .env.example .env          # điền GATEWAY_ACCESS_TOKEN và GEMINI_API_KEY
pip install -r requirements.txt
python run_all.py             # thêm --mock --mock-esp32 khi chưa có webcam / mạch
```

- Trang cấu hình Gateway: `http://localhost:8000`
- Giao diện giám sát (Streamlit): `http://localhost:8501`
- Firmware: mở `BTL_ESP32_Node` bằng VS Code + PlatformIO, Build rồi Upload. Chi tiết xem `docs/HUONG_DAN_NODE_ESP32.md`.
- Simulator không cần phần cứng: `python tools/gateway_simulator.py --token <TOKEN> --esp32`

## Kiểm thử

```bash
python -m unittest discover -s tests -v
```

File `.env` chứa token và API key, không đưa lên GitHub (đã chặn trong `.gitignore`).
