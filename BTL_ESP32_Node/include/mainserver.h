#ifndef __MAINSERVER_H__
#define __MAINSERVER_H__

#include <WiFi.h>
#include <WebServer.h>
#include "global.h"

// Chân giống LAB4 – kiểm tra lại với sơ đồ chân YoloUNO và cách đấu dây
#define LED1_PIN 48   // LED1 = ĐÈN BÁO ĐỘNG (nhấp nháy khi có xâm nhập)
#define LED2_PIN 41   // LED2 = đèn bật/tắt tay từ trang web
#define BOOT_PIN 0    // Nút BOOT: quay về chế độ AP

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

// BTL IoT
void setAlarm(bool on, bool by_user);
String statusJson();
bool gatewayOnline();

#endif
