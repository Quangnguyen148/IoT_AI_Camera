// ============================================================================
//  mainserver.cpp – Web Server trên ESP32 (YoloUNO) cho BTL IoT
//  Giữ nguyên cấu trúc LAB4: AP -> STA -> AP, setupServer() một lần, các FIX B3–B5.
//  Bổ sung cho BTL: dashboard an ninh, báo động (LED1 + còi), API cho IoT Gateway.
//
//  Route (tất cả HTTP_GET, cổng 80):
//    /                         Dashboard HTML (HTTP polling /status mỗi 3 s)
//    /status                   JSON trạng thái node (Gateway gọi kèm ?src=gateway)
//    /alarm?state=on|off|toggle&src=web|gateway   Bật/tắt báo động
//    /toggle?led=1|2           Như LAB4: LED1 = báo động, LED2 = đèn tay
//    /update?people=&anomaly=&ai=&conf=&qframes=&window=  Gateway đẩy kết quả & cấu hình AI xuống
//    /ai_config?conf=&qframes=&window=                    Đẩy cấu hình ngưỡng AI sang PC Gateway
//    /settings                 Form Wi-Fi + IP Gateway
//    /connect?ssid=&pass=&gw=  Lưu cấu hình, chuyển sang chế độ STA
// ============================================================================

#include "mainserver.h"
#include <HTTPClient.h>
#include <Preferences.h>
#include "driver/gpio.h"

WebServer server(80);

bool isAPMode = true;
bool connecting = false;
unsigned long connect_start_ms = 0;

static Preferences prefs;

// ─────────────────────────────────────────────────────────────────────────────
//  Trang HTML (chuỗi thô như LAB4)
// ─────────────────────────────────────────────────────────────────────────────
String mainPage()
{
  return R"rawliteral(
<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BTL – Node ESP32</title>
<style>
*{box-sizing:border-box;font-family:Arial,"Segoe UI",sans-serif}
body{margin:0;background:#eceff1;color:#212121}
header{background:#1565c0;color:#fff;padding:14px 18px}
header h1{margin:0;font-size:20px}header p{margin:4px 0 0;font-size:13px;opacity:.85}
main{max-width:720px;margin:auto;padding:14px;display:grid;gap:12px;grid-template-columns:1fr 1fr}
.card{background:#fff;border-radius:10px;padding:16px;box-shadow:0 1px 3px rgba(0,0,0,.15)}
.card h2{margin:0 0 8px;font-size:14px;color:#607d8b;font-weight:600}
.big{font-size:40px;font-weight:700}
.wide{grid-column:1/-1}
.ok{color:#2e7d32}.bad{color:#c62828}
#alarmCard.on{background:#c62828;color:#fff;animation:blink 1s infinite}
#alarmCard.on h2{color:#ffcdd2}
@keyframes blink{50%{background:#8e0000}}
button{border:0;border-radius:8px;padding:12px 16px;font-size:15px;font-weight:600;cursor:pointer;margin:4px 4px 0 0}
.red{background:#c62828;color:#fff}.grey{background:#cfd8dc}.blue{background:#1565c0;color:#fff}
.cfg-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:10px 0}
@media(max-width:560px){.cfg-grid{grid-template-columns:1fr}}
.fg label{display:block;font-size:12px;color:#607d8b;margin-bottom:4px;font-weight:600}
.fg input{width:100%;padding:9px 10px;font-size:15px;border:1px solid #b0bec5;border-radius:6px}
#cfgMsg{margin-top:8px;font-size:13px;font-weight:600}
footer{max-width:720px;margin:auto;padding:0 14px 20px;font-size:12px;color:#607d8b}
</style></head><body>
<header><h1>🛡️ BTL IoT – Node ESP32</h1><p id="dev">ESP32_Node_01</p></header>
<main>
  <div class="card"><h2>Số người (AI – YOLOv8)</h2><div class="big" id="people">–</div></div>
  <div class="card"><h2>Trạng thái an ninh</h2><div class="big" id="sec">–</div><div id="ai"></div></div>
  <div class="card wide" id="alarmCard"><h2>Báo động tại chỗ (LED1 + còi)</h2>
    <div class="big" id="alarm">–</div>
    <button class="red" onclick="alarm('off')">Tắt báo động</button>
    <button class="grey" onclick="alarm('on')">Bật thử</button></div>
  <div class="card"><h2>LED2</h2><div class="big" id="led2">–</div>
    <button class="grey" onclick="led(2)">Bật / Tắt</button></div>
  <div class="card"><h2>Kết nối Gateway</h2><div class="big" id="gw">–</div><div id="ack"></div></div>
  <div class="card wide"><h2>Cấu hình ngưỡng Edge AI</h2>
    <div class="cfg-grid">
      <div class="fg"><label>Ngưỡng Confidence (0.05–0.99)</label>
        <input id="inpConf" type="number" step="0.01" min="0.05" max="0.99"></div>
      <div class="fg"><label>Số Frame Quarantine</label>
        <input id="inpQf" type="number" step="1" min="1" max="300"></div>
      <div class="fg"><label>Chu kỳ Causal Window (giây)</label>
        <input id="inpWin" type="number" step="0.5" min="1" max="60"></div>
    </div>
    <button class="blue" onclick="saveAiCfg()">Lưu &amp; Áp dụng ngay</button>
    <div id="cfgMsg"></div></div>
</main>
<footer><span id="net"></span> · <a href="/settings">⚙️ Cài đặt Wi-Fi / Gateway</a></footer>
<script>
var cfgLoaded=false;
function render(d){
  document.getElementById('dev').textContent=d.device+' · '+d.mode+' · '+d.ip;
  document.getElementById('people').textContent=d.people;
  var s=document.getElementById('sec');
  s.textContent=d.anomaly?'CÓ NGƯỜI':'Bình thường';s.className='big '+(d.anomaly?'bad':'ok');
  document.getElementById('ai').textContent='Module AI: '+(d.ai?'ĐANG BẬT':'ĐÃ TẮT');
  document.getElementById('alarm').textContent=d.alarm?'ĐANG BÁO ĐỘNG':'Tắt';
  document.getElementById('alarmCard').className='card wide'+(d.alarm?' on':'');
  document.getElementById('led2').textContent=d.led2?'ON':'OFF';
  var g=document.getElementById('gw');
  g.textContent=d.gateway_ok?'ONLINE':'OFFLINE';g.className='big '+(d.gateway_ok?'ok':'bad');
  document.getElementById('ack').textContent='Số lần tắt tại chỗ: '+d.ack_count;
  document.getElementById('net').textContent='RSSI '+d.rssi+' dBm · uptime '+d.uptime+' s';
  var ic=document.getElementById('inpConf'),iq=document.getElementById('inpQf'),iw=document.getElementById('inpWin');
  var ae=document.activeElement;
  var editing=(ae===ic||ae===iq||ae===iw);
  if(!cfgLoaded||!editing){
    if(d.conf!==undefined&&ae!==ic)ic.value=Number(Number(d.conf).toFixed(4));
    if(d.qframes!==undefined&&ae!==iq)iq.value=d.qframes;
    if(d.window!==undefined&&ae!==iw)iw.value=Number(Number(d.window).toFixed(2));
    if(d.conf!==undefined)cfgLoaded=true;
  }
}
function poll(){fetch('/status').then(r=>r.json()).then(render).catch(()=>{});}
function alarm(st){fetch('/alarm?state='+st+'&src=web').then(r=>r.json()).then(render);}
function led(n){fetch('/toggle?led='+n).then(r=>r.json()).then(render);}
function saveAiCfg(){
  var ic=document.getElementById('inpConf'),iq=document.getElementById('inpQf'),iw=document.getElementById('inpWin');
  var m=document.getElementById('cfgMsg');
  var c=parseFloat(ic.value),q=parseInt(iq.value,10),w=parseFloat(iw.value);
  if(isNaN(c)||c<0.05||c>0.99||isNaN(q)||q<1||q>300||isNaN(w)||w<1||w>60){
    m.className='bad';m.textContent='Giá trị ngoài khoảng hợp lệ (Conf: 0.05–0.99, Frame: 1–300, Window: 1–60s).';return;
  }
  m.className='';m.textContent='Đang gửi cấu hình sang PC Gateway...';
  var qstr='/ai_config?conf='+encodeURIComponent(c)+'&qframes='+encodeURIComponent(q)+'&window='+encodeURIComponent(w);
  fetch(qstr).then(function(r){return r.json().then(function(j){return {status:r.status,body:j};});})
    .then(function(res){
      if(res.status===200&&res.body&&res.body.ok){
        m.className='ok';m.textContent='✔ Đã lưu & đồng bộ nóng sang PC Gateway thành công!';
        poll();
      }else{
        m.className='bad';m.textContent='✖ Lỗi ('+res.status+'): '+((res.body&&res.body.error)||'Không thể cập nhật');
      }
    }).catch(function(e){
      m.className='bad';m.textContent='✖ Lỗi kết nối tới ESP32: '+e;
    });
}
poll();setInterval(poll,3000);   // HTTP polling 3 s như LAB4
</script></body></html>
)rawliteral";
}

String settingsPage()
{
  String page = R"rawliteral(
<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cài đặt – Node ESP32</title>
<style>
*{box-sizing:border-box;font-family:Arial,"Segoe UI",sans-serif}
body{margin:0;background:#eceff1}
.box{max-width:420px;margin:30px auto;background:#fff;border-radius:10px;padding:20px;box-shadow:0 1px 3px rgba(0,0,0,.15)}
h1{font-size:20px;margin:0 0 14px}label{display:block;font-size:13px;color:#607d8b;margin-top:12px}
input{width:100%;padding:10px;font-size:15px;border:1px solid #b0bec5;border-radius:6px;margin-top:4px}
button{width:100%;margin-top:18px;padding:12px;border:0;border-radius:8px;background:#1565c0;color:#fff;font-size:16px;font-weight:600}
#msg{margin-top:14px;font-weight:600}small{color:#607d8b}
</style></head><body><div class="box">
<h1>⚙️ Cài đặt Wi-Fi & Gateway</h1>
<label>SSID router (2,4 GHz)</label><input id="ssid" value="%SSID%">
<label>Mật khẩu router</label><input id="pass" type="password">
<label>IP laptop chạy Gateway</label><input id="gw" value="%GW%" placeholder="vd 192.168.1.10">
<small>Xem IP bằng lệnh <b>ipconfig</b> trên laptop (IPv4 Address của card Wi-Fi).</small>
<button onclick="go()">Kết nối</button><div id="msg"></div>
<p><a href="/">← Về dashboard</a></p></div>
<script>
function go(){
  var q='/connect?ssid='+encodeURIComponent(ssid.value)+'&pass='+encodeURIComponent(pass.value)+'&gw='+encodeURIComponent(gw.value);
  msg.textContent='Đang gửi...';
  fetch(q).then(r=>r.text()).then(t=>{msg.textContent=t+' Xem IP mới trên Serial Monitor.';}).catch(()=>{msg.textContent='Connecting.... (AP đã tắt)';});
}
</script></body></html>
)rawliteral";
  page.replace("%SSID%", wifi_ssid);
  page.replace("%GW%", gateway_host);
  return page;
}

// ─────────────────────────────────────────────────────────────────────────────
//  Trạng thái & báo động
// ─────────────────────────────────────────────────────────────────────────────
bool gatewayOnline()
{
  return last_gateway_ms != 0 && (millis() - last_gateway_ms) < 15000;
}

void setAlarm(bool on, bool by_user)
{
  if (by_user && alarm_on && !on)
    ack_count++;   // người dùng tắt báo động tại chỗ -> Gateway gửi alarm_ack lên CoreIOT
  alarm_on = on;
  digitalWrite(LED1_PIN, on ? HIGH : LOW);   // alarm_task lo phần nhấp nháy + còi
#if BUZZER_PIN >= 0
  if (!on)
    noTone(BUZZER_PIN);
#endif
  Serial.print("[ALARM] ");
  Serial.println(on ? "ON" : "OFF");
}

String statusJson()
{
  String ip = isAPMode ? WiFi.softAPIP().toString() : WiFi.localIP().toString();
  String json = "{";
  json += "\"device\":\"" + device_name + "\",";
  json += "\"alarm\":" + String(alarm_on ? "true" : "false") + ",";
  json += "\"led2\":" + String(led2_on ? "true" : "false") + ",";
  json += "\"ack_count\":" + String(ack_count) + ",";
  json += "\"people\":" + String(ai_people) + ",";
  json += "\"anomaly\":" + String(ai_anomaly ? "true" : "false") + ",";
  json += "\"ai\":" + String(ai_enabled ? "true" : "false") + ",";
  json += "\"conf\":" + String(ai_conf, 4) + ",";
  json += "\"qframes\":" + String(ai_qframes) + ",";
  json += "\"window\":" + String(ai_window, 2) + ",";
  json += "\"gateway_ok\":" + String(gatewayOnline() ? "true" : "false") + ",";
  json += "\"mode\":\"" + String(isAPMode ? "AP" : "STA") + "\",";
  json += "\"ip\":\"" + ip + "\",";
  json += "\"rssi\":" + String(isAPMode ? 0 : WiFi.RSSI()) + ",";
  json += "\"uptime\":" + String(millis() / 1000);
  json += "}";
  return json;
}

static bool argIsTrue(const String &v)
{
  return v == "1" || v == "on" || v == "true" || v == "ON";
}

// ─────────────────────────────────────────────────────────────────────────────
//  Handler
// ─────────────────────────────────────────────────────────────────────────────
void handleRoot()
{
  server.send(200, "text/html; charset=utf-8", mainPage());
}

void handleStatus()
{
  if (server.arg("src") == "gateway")
    last_gateway_ms = millis();
  server.send(200, "application/json", statusJson());
}

void handleAlarm()
{
  String st = server.arg("state");
  bool from_gateway = server.arg("src") == "gateway";
  if (from_gateway)
    last_gateway_ms = millis();
  bool target = (st == "toggle") ? !alarm_on : argIsTrue(st);
  setAlarm(target, !from_gateway);
  server.send(200, "application/json", statusJson());
}

// Như LAB4 (nhiệm vụ B6): /toggle?led=1|2, phản hồi JSON trạng thái
void handleToggle()
{
  int led = server.arg("led").toInt();
  if (led == 1)
  {
    setAlarm(!alarm_on, true);            // LED1 là đèn báo động
  }
  else if (led == 2)
  {
    led2_on = !led2_on;
    digitalWrite(LED2_PIN, led2_on ? HIGH : LOW);   // B6: điều khiển LED2
  }
  server.send(200, "application/json", statusJson());
}

// Gateway đẩy kết quả AI: /update?people=2&anomaly=1&ai=1
void handleUpdate()
{
  if (server.hasArg("people"))
    ai_people = server.arg("people").toInt();
  if (server.hasArg("anomaly"))
    ai_anomaly = argIsTrue(server.arg("anomaly"));
  if (server.hasArg("ai"))
    ai_enabled = argIsTrue(server.arg("ai"));

  // Báo động tại chỗ theo kết quả AI. Gateway gửi anomaly=0 khi chức năng báo động đang TẮT,
  // nên chỉ dựa vào anomaly (không dựa riêng people) để tôn trọng công tắc alarm_enabled.
  // Chỉ phản ứng ở SƯỜN thay đổi: không bật lại báo động mà người dùng vừa tắt tại chỗ,
  // và không tắt báo động do RuleChain CoreIOT bật khi số người chưa đạt ngưỡng cục bộ.
  static bool local_trigger = false;
  bool trigger = ai_enabled && ai_anomaly && ai_people >= ALARM_MIN_PEOPLE;
  if (trigger && !local_trigger && !alarm_on)
    setAlarm(true, false);
  else if (!trigger && local_trigger && alarm_on)
    setAlarm(false, false);
  local_trigger = trigger;
  if (server.hasArg("conf"))
  {
    float c = server.arg("conf").toFloat();
    if (c >= 0.05f && c <= 0.99f)
      ai_conf = c;
  }
  if (server.hasArg("qframes"))
  {
    int q = server.arg("qframes").toInt();
    if (q >= 1 && q <= 300)
      ai_qframes = q;
  }
  if (server.hasArg("window"))
  {
    float w = server.arg("window").toFloat();
    if (w >= 1.0f && w <= 60.0f)
      ai_window = w;
  }
  last_gateway_ms = millis();
  server.send(200, "application/json", statusJson());
}

// Người dùng lưu ngưỡng Edge AI trên ESP32 -> POST JSON sang PC Gateway (:8000/api/ai/config)
void handleAiConfig()
{
  if (!isWifiConnected || gateway_host.length() == 0)
  {
    server.send(503, "application/json", "{\"ok\":false,\"error\":\"ESP32 chưa kết nối Wi-Fi hoặc chưa cấu hình IP Gateway\"}");
    return;
  }
  if (!server.hasArg("conf") || !server.hasArg("qframes") || !server.hasArg("window"))
  {
    server.send(400, "application/json", "{\"ok\":false,\"error\":\"Thiếu tham số conf, qframes hoặc window\"}");
    return;
  }

  float new_conf = server.arg("conf").toFloat();
  int new_qframes = server.arg("qframes").toInt();
  float new_window = server.arg("window").toFloat();

  if (new_conf < 0.05f || new_conf > 0.99f || new_qframes < 1 || new_qframes > 300 || new_window < 1.0f || new_window > 60.0f)
  {
    server.send(400, "application/json", "{\"ok\":false,\"error\":\"Thông số ngoài phạm vi cho phép\"}");
    return;
  }

  String payload = "{\"conf_threshold\":" + String(new_conf, 4) +
                   ",\"quarantine_frames\":" + String(new_qframes) +
                   ",\"causal_window_sec\":" + String(new_window, 2) + "}";
  String url = "http://" + gateway_host + ":" + String(gateway_port) + "/api/ai/config";

  HTTPClient http;
  http.setTimeout(3000);
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  int code = http.POST(payload);
  String resp = (code > 0) ? http.getString() : "";
  http.end();

  if (code == 200)
  {
    ai_conf = new_conf;
    ai_qframes = new_qframes;
    ai_window = new_window;
    last_gateway_ms = millis();
    server.send(200, "application/json", "{\"ok\":true}");
  }
  else if (code > 0)
  {
    if (resp.startsWith("{"))
      server.send(code, "application/json", resp);
    else
      server.send(code, "application/json", "{\"ok\":false,\"error\":\"Gateway trả mã lỗi HTTP " + String(code) + "\"}");
  }
  else
  {
    server.send(502, "application/json", "{\"ok\":false,\"error\":\"Không kết nối được PC Gateway (code " + String(code) + ")\"}");
  }
}

void handleSettings()
{
  server.send(200, "text/html; charset=utf-8", settingsPage());
}

void handleConnect()
{
  wifi_ssid = server.arg("ssid");
  wifi_password = server.arg("pass");
  if (server.hasArg("gw") && server.arg("gw").length() > 0)
    gateway_host = server.arg("gw");

  // Lưu lại để lần sau trang /settings điền sẵn (không cần gõ lại)
  prefs.begin("btl", false);
  prefs.putString("ssid", wifi_ssid);
  prefs.putString("pass", wifi_password);
  prefs.putString("gw", gateway_host);
  prefs.end();

  server.send(200, "text/plain; charset=utf-8", "Connecting....");
  vTaskDelay(pdMS_TO_TICKS(300));   // cho phản hồi kịp gửi đi trước khi tắt AP

  isAPMode = false;
  connecting = true;
  connect_start_ms = millis();
  connectToWiFi();
}

void handleNotFound()
{
  server.send(404, "text/plain", "Not found");
}

void setupServer()
{
  server.on("/", HTTP_GET, handleRoot);
  server.on("/status", HTTP_GET, handleStatus);
  server.on("/alarm", HTTP_GET, handleAlarm);
  server.on("/toggle", HTTP_GET, handleToggle);
  server.on("/update", HTTP_GET, handleUpdate);
  server.on("/ai_config", HTTP_GET, handleAiConfig);
  server.on("/settings", HTTP_GET, handleSettings);
  server.on("/connect", HTTP_GET, handleConnect);
  server.onNotFound(handleNotFound);
  server.begin();
  Serial.println("HTTP server started");
}

// ─────────────────────────────────────────────────────────────────────────────
//  Wi-Fi: AP <-> STA (LAB4, đã áp dụng FIX B3, B4)
// ─────────────────────────────────────────────────────────────────────────────
void startAP()
{
  WiFi.mode(WIFI_AP);
  if (!WiFi.softAP(ssid.c_str(), password.c_str()))
    Serial.println("softAP failed (password >= 8?)");   // FIX B3
  Serial.print("AP IP address: ");
  Serial.println(WiFi.softAPIP());   // 192.168.4.1
  isAPMode = true;
  connecting = false;
  isWifiConnected = false;            // FIX B3
}

void connectToWiFi()
{
  WiFi.mode(WIFI_STA);   // AP dừng tại đây
  if (wifi_password.isEmpty())
    WiFi.begin(wifi_ssid.c_str());
  else
    WiFi.begin(wifi_ssid.c_str(), wifi_password.c_str());
  Serial.print("Connecting to: ");
  Serial.println(wifi_ssid);          // FIX B4: không in mật khẩu, có xuống dòng
}

void main_server_task(void *pvParameters)
{
  pinMode(BOOT_PIN, INPUT_PULLUP);
  pinMode(LED1_PIN, OUTPUT);          // FIX B5
  pinMode(LED2_PIN, OUTPUT);          // FIX B5
  gpio_set_drive_capability((gpio_num_t)LED1_PIN, GPIO_DRIVE_CAP_0);
  gpio_set_drive_capability((gpio_num_t)LED2_PIN, GPIO_DRIVE_CAP_0);
  digitalWrite(LED1_PIN, LOW);
  digitalWrite(LED2_PIN, LOW);

  // Đọc cấu hình đã lưu để điền sẵn vào trang /settings
  prefs.begin("btl", true);
  wifi_ssid = prefs.getString("ssid", "");
  wifi_password = prefs.getString("pass", "");
  gateway_host = prefs.getString("gw", "");
  prefs.end();

  startAP();
  setupServer();                      // FIX B5: chỉ một lần

  while (1)
  {
    server.handleClient();

    // Nút BOOT -> quay về chế độ AP
    if (digitalRead(BOOT_PIN) == LOW)
    {
      vTaskDelay(pdMS_TO_TICKS(100));   // chống dội
      if (digitalRead(BOOT_PIN) == LOW && !isAPMode)
        startAP();                      // FIX B5: không gọi lại setupServer()
    }

    // Chế độ STA: chờ router (tối đa 10 s)
    if (connecting)
    {
      if (WiFi.status() == WL_CONNECTED)
      {
        Serial.print("STA IP address: ");
        Serial.println(WiFi.localIP());
        isWifiConnected = true;
        xSemaphoreGive(xBinarySemaphoreInternet);   // báo hiệu: Internet sẵn sàng
        isAPMode = false;
        connecting = false;
      }
      else if (millis() - connect_start_ms > 10000)
      {
        Serial.println("WiFi connect failed! Back to AP.");
        startAP();
      }
    }

    // Mất Wi-Fi quá 10 s khi đang ở STA -> về AP để cấu hình lại
    static unsigned long lost_since = 0;
    if (isWifiConnected && !connecting && WiFi.status() != WL_CONNECTED)
    {
      if (lost_since == 0)
        lost_since = millis();
      else if (millis() - lost_since > 10000)
      {
        Serial.println("WiFi lost! Back to AP.");
        lost_since = 0;
        startAP();
      }
    }
    else
    {
      lost_since = 0;
    }

    vTaskDelay(pdMS_TO_TICKS(20));      // nhường CPU (FIX B5: pdMS_TO_TICKS)
  }
}
