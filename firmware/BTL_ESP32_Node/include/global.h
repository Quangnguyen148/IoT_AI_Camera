#ifndef __GLOBAL_H__
#define __GLOBAL_H__

#include <Arduino.h>

// ── Thông tin đăng nhập AP của chính ESP32 ──
extern String ssid;
extern String password;

// ── Thông tin đăng nhập router lấy từ trang /settings ──
extern String wifi_ssid;
extern String wifi_password;

// ── Trạng thái mạng dùng chung với các tác vụ khác ──
extern bool isWifiConnected;
extern SemaphoreHandle_t xBinarySemaphoreInternet;

// ── Kết nối với Edge Gateway trên PC ──
extern String device_name;      // Tên thiết bị con trên CoreIOT: "ESP32_Node_01"
extern String gateway_host;     // IP của máy chạy gateway_main.py (nhập ở /settings)
extern uint16_t gateway_port;   // Port Local Webserver của Gateway (8000)

// ── Trạng thái báo động (LED1 + còi) và LED2 ──
extern volatile bool alarm_on;          // true = LED1 nhấp nháy + còi kêu
extern volatile bool led2_on;           // LED2 bật/tắt thủ công
extern volatile uint32_t ack_count;     // số lần người dùng tắt báo động tại chỗ

// ── Dữ liệu AI do Gateway đẩy xuống qua /update ──
extern volatile int ai_people;          // people_count từ YOLOv8
extern volatile bool ai_anomaly;        // anomaly_detected
extern volatile bool ai_enabled;        // trạng thái module AI (set_ai_status)
extern float ai_conf;                   // conf_threshold (0.05 – 0.99)
extern int ai_qframes;                  // quarantine_frames (1 – 300)
extern float ai_window;                 // causal_window_sec (1.0 – 60.0)
extern volatile uint32_t last_gateway_ms;  // millis() lần cuối Gateway liên lạc

#endif
