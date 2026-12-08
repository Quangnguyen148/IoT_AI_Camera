// ============================================================================
//  main.cpp – BTL IoT: Node ESP32 (YoloUNO)
//  Giữ khung LAB4: tạo semaphore trước, rồi khởi động các tác vụ FreeRTOS.
//    main_server_task : Web Server + máy trạng thái AP/STA (mainserver.cpp)
//    internet_task    : chờ semaphore "Internet sẵn sàng" rồi ĐĂNG KÝ với IoT Gateway
//    alarm_task       : nhấp nháy LED1 + kêu còi khi alarm_on (thay sensor_task của LAB4)
// ============================================================================

#include <HTTPClient.h>
#include "global.h"
#include "mainserver.h"

// Gọi http://<gateway>:8000/api/esp32/register?ip=...&name=... để Gateway biết IP của node
static bool registerWithGateway()
{
  if (gateway_host.length() == 0)
  {
    Serial.println("[NET] Chưa nhập IP Gateway ở /settings");
    return false;
  }
  String url = "http://" + gateway_host + ":" + String(gateway_port) +
               "/api/esp32/register?ip=" + WiFi.localIP().toString() + "&name=" + device_name;
  HTTPClient http;
  http.setTimeout(3000);
  http.begin(url);
  int code = http.GET();
  http.end();
  if (code == 200)
  {
    last_gateway_ms = millis();
    Serial.print("[NET] Registered with Gateway ");
    Serial.println(gateway_host);
    return true;
  }
  Serial.print("[NET] Register failed, HTTP code ");
  Serial.println(code);
  return false;
}

// Chờ tín hiệu "Internet sẵn sàng" (LAB4) rồi đăng ký với Gateway, đăng ký lại định kỳ
void internet_task(void *pvParameters)
{
  while (1)
  {
    if (xSemaphoreTake(xBinarySemaphoreInternet, portMAX_DELAY) == pdTRUE)
    {
      Serial.println("[NET] Internet ready");
      while (isWifiConnected)
      {
        bool ok = registerWithGateway();
        // Thành công: nhắc lại mỗi 60 s (phòng khi Gateway khởi động lại).
        // Thất bại: thử lại sau 5 s.
        uint32_t wait_ms = ok ? 60000 : 5000;
        for (uint32_t t = 0; t < wait_ms && isWifiConnected; t += 500)
          vTaskDelay(pdMS_TO_TICKS(500));
      }
    }
  }
}
static void pixel(uint8_t r, uint8_t g, uint8_t b)
{
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  rgbLedWrite(NEOPIXEL_PIN, r, g, b);
#else
  neopixelWrite(NEOPIXEL_PIN, r, g, b);
#endif
}
// Báo động tại chỗ: LED1 + LED RGB trên mạch nhấp nháy đỏ 400 ms, còi 2 tông (nếu có BUZZER_PIN)
void alarm_task(void *pvParameters)
{
  bool phase = false;
  pixel(0, 0, 0);   // tắt LED RGB khi khởi động
#if BUZZER_PIN >= 0
  pinMode(BUZZER_PIN, OUTPUT);
#endif
  while (1)
  {
    if (alarm_on)
    {
      phase = !phase;
      digitalWrite(LED1_PIN, phase ? HIGH : LOW);
      pixel(phase ? 120 : 0, 0, 0);
#if BUZZER_PIN >= 0
      tone(BUZZER_PIN, phase ? 1800 : 1200, 150);
#endif
    }
    else if (phase)
    {
      phase = false;
      digitalWrite(LED1_PIN, LOW);
      pixel(0, 0, 0);
    }
    vTaskDelay(pdMS_TO_TICKS(400));
  }
}

void setup()
{
  Serial.begin(115200);

  // 1) Tạo semaphore TRƯỚC khi bất kỳ tác vụ nào sử dụng nó
  xBinarySemaphoreInternet = xSemaphoreCreateBinary();

  // 2) Khởi động các tác vụ
  xTaskCreate(main_server_task, "server", 8192, NULL, 2, NULL);
  xTaskCreate(internet_task, "internet", 6144, NULL, 1, NULL);
  xTaskCreate(alarm_task, "alarm", 2048, NULL, 1, NULL);
}

void loop() { vTaskDelay(pdMS_TO_TICKS(1000)); }
