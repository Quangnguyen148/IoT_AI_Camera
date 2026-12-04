#include "global.h"

String ssid = "ESP32-BTL-NHOM04";     // Tên AP của nhóm 04
String password = "12345678";         // >= 8 ký tự

String wifi_ssid = "";                // được đặt bởi /connect
String wifi_password = "";

bool isWifiConnected = false;
SemaphoreHandle_t xBinarySemaphoreInternet = NULL;   // được tạo trong setup()

String device_name = "ESP32_Node_01";
String gateway_host = "";             // được đặt bởi /connect (ô "IP Gateway")
uint16_t gateway_port = 8000;

volatile bool alarm_on = false;
volatile bool led2_on = false;
volatile uint32_t ack_count = 0;

volatile int ai_people = 0;
volatile bool ai_anomaly = false;
volatile bool ai_enabled = true;
volatile uint32_t last_gateway_ms = 0;
