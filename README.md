# IoT AI Camera – BTL IoT (HK261)

Hệ thống giám sát an ninh: camera AI (YOLOv8 + Gemini) trên IoT Gateway (PC), node ESP32 (YoloUNO) có Web Server và đèn báo động, đồng bộ với nền tảng CoreIOT.

| Thư mục | Nội dung | Mục chấm |
|---|---|---|
| `BTL_IoT_TV2/` | IoT Gateway trên PC: AI (`vision_agent.py`), MQTT Gateway, liên kết ESP32, Webserver cấu hình, Streamlit | T08, T09, T10, N01 |
| `BTL_ESP32_Node/` | Firmware PlatformIO cho YoloUNO (ESP32-S3), khung LAB4: Web Server AP/STA, đăng ký Gateway, LED báo động | T07 |
| `BTL_IoT_TV3/` | CoreIOT: rule chain, dashboard, mẫu thông báo, simulator, script cấu hình | T11, T12, T13, T15 |
| `docs/` | Đặc tả bổ sung Node ESP32 và hướng dẫn cài đặt | — |

## Chạy nhanh

```bash
cd BTL_IoT_TV2
cp .env.example .env        # điền GATEWAY_ACCESS_TOKEN và GEMINI_API_KEY
pip install -r requirements.txt
python run_all.py           # thêm --mock --mock-esp32 nếu chưa có webcam / mạch
```

Firmware: mở `BTL_ESP32_Node` bằng VS Code + PlatformIO, Build rồi Upload. Chi tiết xem `docs/HUONG_DAN_NODE_ESP32.md`.

File `.env` chứa token và API key, không đưa lên GitHub (đã chặn trong `.gitignore`).
