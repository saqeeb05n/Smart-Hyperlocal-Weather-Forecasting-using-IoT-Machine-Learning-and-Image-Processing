// esp32_cam_http.ino
// ESP32-CAM (AI-Thinker):
// - Connects to WiFi
// - Sends its IP to Telegram (HTTPS)
// - Serves config page for Flask server
// - Captures JPEG every 60s and uploads to /api/cloud as multipart/form-data

#include "esp_camera.h"
#include <WiFi.h>
#include <WebServer.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <Preferences.h>

// -------- Camera pins (AI-Thinker) --------
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27

#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

// -------- WiFi / Telegram --------
const char* WIFI_SSID     = "Samsung S23";   // <<-- change
const char* WIFI_PASSWORD = "12341234";      // <<-- change

const char* BOT_TOKEN = "6306043397:AAFeiAl85VPiiW74Ts7-IqMbzGCue3tBxr4";    // <<-- change
const char* CHAT_ID   = "664017632";      // <<-- change

// -------- Config storage --------
Preferences prefs;
String serverHost = "";
int    serverPort = 5000;

// -------- Web server --------
WebServer server(80);

// -------- Timing --------
unsigned long lastCapture = 0;
const unsigned long CAPTURE_INTERVAL = 60000; // 60s

bool telegramSent = false;

// Simple urlencode (spaces -> %20)
String urlencode(const String &s) {
  String out;
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (c == ' ') out += "%20";
    else out += c;
  }
  return out;
}

// -------- Telegram IP --------
void sendTelegramIP() {
  if (telegramSent) return;
  if (WiFi.status() != WL_CONNECTED) return;

  String ip = WiFi.localIP().toString();
  String text = "ESP32 CAM Online IP: " + ip;

  String url = "https://api.telegram.org/bot" + String(BOT_TOKEN) +
               "/sendMessage?chat_id=" + String(CHAT_ID) +
               "&text=" + urlencode(text);

  WiFiClientSecure client;
  client.setInsecure();

  HTTPClient https;
  Serial.println("[TG] " + url);
  if (!https.begin(client, url)) {
    Serial.println("[TG] HTTPS begin failed");
    return;
  }
  int code = https.GET();
  Serial.printf("[TG] HTTP %d\n", code);
  if (code > 0 && code < 400) {
    telegramSent = true;
    Serial.println("[TG] IP sent to Telegram.");
  }
  https.end();
}

// -------- WiFi --------
void connectWiFi() {
  Serial.print("[WiFi] Connecting");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 15000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("[WiFi] Connected: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("[WiFi] Failed to connect");
  }
}

// -------- Camera init --------
void initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;
  config.pin_d0       = Y2_GPIO_NUM;
  config.pin_d1       = Y3_GPIO_NUM;
  config.pin_d2       = Y4_GPIO_NUM;
  config.pin_d3       = Y5_GPIO_NUM;
  config.pin_d4       = Y6_GPIO_NUM;
  config.pin_d5       = Y7_GPIO_NUM;
  config.pin_d6       = Y8_GPIO_NUM;
  config.pin_d7       = Y9_GPIO_NUM;
  config.pin_xclk     = XCLK_GPIO_NUM;
  config.pin_pclk     = PCLK_GPIO_NUM;
  config.pin_vsync    = VSYNC_GPIO_NUM;
  config.pin_href     = HREF_GPIO_NUM;
  config.pin_sscb_sda = SIOD_GPIO_NUM;
  config.pin_sscb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn     = PWDN_GPIO_NUM;
  config.pin_reset    = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;

  config.frame_size   = FRAMESIZE_VGA;   // 640x480
  config.jpeg_quality = 12;
  config.fb_count     = 1;

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed 0x%x\n", err);
    while (true) delay(1000);
  }
  Serial.println("Camera initialized.");
}

// -------- Web UI --------
String htmlPage() {
  String h = "<!DOCTYPE html><html><head><meta charset='utf-8'/>";
  h += "<title>ESP32-CAM Config</title>";
  h += "<style>body{font-family:sans-serif;background:#0f172a;color:#e5e7eb;padding:20px;}input{padding:6px;margin:4px 0;width:100%;max-width:320px;border-radius:6px;border:1px solid #4b5563;background:#020617;color:#e5e7eb;}button{background:#22c55e;color:white;border:none;padding:8px 16px;border-radius:999px;cursor:pointer;margin-top:8px;} .card{background:#020617;border-radius:16px;padding:16px;max-width:420px;box-shadow:0 10px 40px rgba(0,0,0,0.4);}label{font-size:14px;color:#9ca3af;}</style></head><body>";
  h += "<h2>ESP32-CAM - Server Config</h2>";
  h += "<div class='card'>";
  h += "<form method='POST' action='/save'>";
  h += "<label>Flask Server Host (Laptop IP)</label><br/>";
  h += "<input name='host' value='" + serverHost + "' placeholder='e.g. 10.227.240.37'><br/>";
  h += "<label>Flask Server Port</label><br/>";
  h += "<input name='port' value='" + String(serverPort) + "'><br/>";
  h += "<button type='submit'>Save</button>";
  h += "</form>";
  h += "<p style='margin-top:12px;font-size:13px;color:#9ca3af;'>This ESP32-CAM IP: " + WiFi.localIP().toString() + "</p>";
  h += "</div></body></html>";
  return h;
}

void handleRoot() {
  server.send(200, "text/html", htmlPage());
}

void handleSave() {
  if (server.hasArg("host")) {
    serverHost = server.arg("host");
  }
  if (server.hasArg("port")) {
    serverPort = server.arg("port").toInt();
    if (serverPort <= 0) serverPort = 5000;
  }
  prefs.begin("config", false);
  prefs.putString("host", serverHost);
  prefs.putInt("port", serverPort);
  prefs.end();
  server.sendHeader("Location", "/", true);
  server.send(302, "text/plain", "Saved. Redirecting...");
}

// -------- upload image via HTTP multipart --------
bool uploadImage(camera_fb_t *fb) {
  if (serverHost == "" || WiFi.status() != WL_CONNECTED) return false;

  WiFiClient client;
  if (!client.connect(serverHost.c_str(), serverPort)) {
    Serial.println("[HTTP] Cannot connect to server.");
    return false;
  }

  String boundary = "----ESP32CAMBoundary7d3f3a";
  String startLine = "--" + boundary + "\r\n";
  String nodePart  = "Content-Disposition: form-data; name=\"node_id\"\r\n\r\n";
  String nodeValue = WiFi.macAddress() + "\r\n";
  String imgHeader = "--" + boundary + "\r\n"
                     "Content-Disposition: form-data; name=\"image\"; filename=\"cloud.jpg\"\r\n"
                     "Content-Type: image/jpeg\r\n\r\n";
  String endLine   = "\r\n--" + boundary + "--\r\n";

  size_t contentLength = startLine.length() + nodePart.length() + nodeValue.length()
                       + imgHeader.length() + fb->len + endLine.length();

  // Request headers
  String urlPath = "/api/cloud";
  client.print("POST " + urlPath + " HTTP/1.1\r\n");
  client.print("Host: " + serverHost + ":" + String(serverPort) + "\r\n");
  client.print("User-Agent: ESP32-CAM\r\n");
  client.print("Content-Type: multipart/form-data; boundary=" + boundary + "\r\n");
  client.print("Content-Length: " + String(contentLength) + "\r\n");
  client.print("Connection: close\r\n\r\n");

  // Body
  client.print(startLine);
  client.print(nodePart);
  client.print(nodeValue);
  client.print(imgHeader);
  client.write(fb->buf, fb->len);
  client.print(endLine);

  // Read response (optional debug)
  unsigned long t0 = millis();
  while (!client.available() && millis() - t0 < 5000) {
    delay(10);
  }
  while (client.available()) {
    String line = client.readStringUntil('\n');
    Serial.println(line);
  }
  client.stop();
  Serial.println("[HTTP] Image upload done.");
  return true;
}

// -------- Setup / Loop --------
void setup() {
  Serial.begin(115200);
  delay(200);

  // Load config
  prefs.begin("config", true);
  serverHost = prefs.getString("host", "");
  serverPort = prefs.getInt("port", 5000);
  prefs.end();

  connectWiFi();
  initCamera();
  sendTelegramIP();

  server.on("/", handleRoot);
  server.on("/save", HTTP_POST, handleSave);
  server.begin();
  Serial.println("[HTTP] Config server started on port 80");

  lastCapture = millis() - CAPTURE_INTERVAL; // trigger immediately
}

void loop() {
  server.handleClient();

  if (WiFi.status() == WL_CONNECTED && !telegramSent) {
    sendTelegramIP();
  }

  unsigned long now = millis();
  if (now - lastCapture >= CAPTURE_INTERVAL) {
    lastCapture = now;
    Serial.println("[CAM] Capturing...");
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) {
      Serial.println("[CAM] Capture failed.");
      return;
    }
    Serial.printf("[CAM] Image size: %u bytes\n", (unsigned)fb->len);
    uploadImage(fb);
    esp_camera_fb_return(fb);
  }
}
