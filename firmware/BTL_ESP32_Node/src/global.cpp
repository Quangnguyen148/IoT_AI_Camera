#include "global.h"

String ssid = "ESP32-BTL-NHOM04";     
String password = "12345678";         

String wifi_ssid = "";               
String wifi_password = "";

bool isWifiConnected = false;
SemaphoreHandle_t xBinarySemaphoreInternet = NULL;   

String device_name = "ESP32_Node_01";
String gateway_host = "";             
uint16_t gateway_port = 8000;

volatile bool alarm_on = false;
volatile bool led2_on = false;
volatile uint32_t ack_count = 0;

volatile int ai_people = 0;
volatile bool ai_anomaly = false;
volatile bool ai_enabled = true;
float ai_conf = 0.6f;
int ai_qframes = 15;
float ai_window = 5.0f;
volatile uint32_t last_gateway_ms = 0;
