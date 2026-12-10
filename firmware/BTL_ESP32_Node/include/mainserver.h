#ifndef __MAINSERVER_H__
#define __MAINSERVER_H__

#include <WiFi.h>
#include <WebServer.h>
#include "global.h"

#define LED1_PIN 48      // D13 – cắm LED: chân dài vào D13, chân ngắn vào GND bên cạnh
#define LED2_PIN 47      // D12 – không bắt buộc
#define NEOPIXEL_PIN 45  // LED RGB có sẵn trên mạch
#define BOOT_PIN 0       // Nút BOOT: quay về chế độ AP

#ifndef ALARM_MIN_PEOPLE
#define ALARM_MIN_PEOPLE 1  // Số người tối thiểu để ESP32 tự báo động khi Gateway báo anomaly
#endif

#ifndef BUZZER_PIN
#define BUZZER_PIN -1 // Đặt trong platformio.ini (build_flags). -1 = không có còi
#endif

extern WebServer server;
extern bool isAPMode;
extern bool connecting;
extern unsigned long connect_start_ms;

void startAP();
void connectToWiFi();
void setupServer();
void main_server_task(void *pvParameters);

// Điều khiển báo động và trạng thái Gateway
void setAlarm(bool on, bool by_user);
String statusJson();
bool gatewayOnline();

#endif
