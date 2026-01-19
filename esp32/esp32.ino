// esp32_sensor.ino
// ESP32 with DHT22, BMP280, LDR, Rain sensor
// - Connects to WiFi
// - Sends its IP to Telegram (HTTPS)
// - Serves config page for Flask server IP/port
// - Posts JSON sensor data to /api/sensor every 60s

#include <WiFi.h>
#include <WebServer.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>

#include <Adafruit_BMP280.h>
#include <DHT.h>
#include <Preferences.h>

// ---------------- WiFi & Telegram ----------------
const char* WIFI_SSID     = "Samsung S23";   // <<-- change
const char* WIFI_PASSWORD = "12341234";      // <<-- change

const char* BOT_TOKEN = "6306043397:AAFeiAl85VPiiW74Ts7-IqMbzGCue3tBxr4";    // <<-- change
const char* CHAT_ID   = "664017632";      // <<-- change

// ---------------- Sensors ----------------
#define DHTPIN   4
#define DHTTYPE  DHT22
#define LDR_PIN  34
#define RAIN_PIN 35
#define BMP_ADDR 0x76

DHT dht(DHTPIN, DHTTYPE);
Adafruit_BMP280 bmp;

// ---------------- Config storage ----------------
Preferences prefs;
String serverHost = "";
int    serverPort = 5000;

// ---------------- Web server ----------------
WebServer server(80);

// ---------------- Timing ----------------
unsigned long lastSend = 0;
const unsigned long SEND_INTERVAL = 60000; // 60s

bool telegramSent = false;

// ----------- Helper: send IP to Telegram (HTTPS) -----------
void sendTelegramIP() {
  if (telegramSent) return;
  if (WiFi.status() != WL_CONNECTED) return;

  String ip = WiFi.localIP().toString();
  String text = "ESP32 Sensor Online IP: " + ip;

  String url = "https://api.telegram.org/bot" + String(BOT_TOKEN) +
               "/sendMessage?chat_id=" + String(CHAT_ID) +
               "&text=" + urlencode(text);

  WiFiClientSecure client;
  client.setInsecure();   // ignore certificate validation (easy mode)

  HTTPClient https;
  Serial.println("[TG] " + url);
  if (!https.begin(client, url)) {
    Serial.println("[TG] HTTPS begin failed");
    return;
  }

  int httpCode = https.GET();
  Serial.printf("[TG] HTTP %d\n", httpCode);
  if (httpCode > 0 && httpCode < 400) {
    telegramSent = true;
    Serial.println("[TG] IP sent to Telegram.");
  }
  https.end();
}

// Basic URL encoder (only spaces -> %20 for our simple text)
String urlencode(const String &s) {
  String out;
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (c == ' ') out += "%20";
    else out += c;
  }
  return out;
}

// ----------- Web UI handlers -----------
String htmlPage() {
  String h = "<!DOCTYPE html><html><head><meta charset='utf-8'/>";
  h += "<title>ESP32 Sensor Config</title>";
  h += "<style>body{font-family:sans-serif;background:#0f172a;color:#e5e7eb;padding:20px;}input{padding:6px;margin:4px 0;width:100%;max-width:320px;border-radius:6px;border:1px solid #4b5563;background:#020617;color:#e5e7eb;}button{background:#22c55e;color:white;border:none;padding:8px 16px;border-radius:999px;cursor:pointer;margin-top:8px;} .card{background:#020617;border-radius:16px;padding:16px;max-width:420px;box-shadow:0 10px 40px rgba(0,0,0,0.4);}label{font-size:14px;color:#9ca3af;}</style></head><body>";
  h += "<h2>ESP32 Sensor - Server Config</h2>";
  h += "<div class='card'>";
  h += "<form method='POST' action='/save'>";
  h += "<label>Flask Server Host (Laptop IP)</label><br/>";
  h += "<input name='host' value='" + serverHost + "' placeholder='e.g. 10.227.240.37'><br/>";
  h += "<label>Flask Server Port</label><br/>";
  h += "<input name='port' value='" + String(serverPort) + "'><br/>";
  h += "<button type='submit'>Save</button>";
  h += "</form>";
  h += "<p style='margin-top:12px;font-size:13px;color:#9ca3af;'>This ESP32 IP: " + WiFi.localIP().toString() + "</p>";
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

// ---------------- WiFi connect ----------------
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

// ---------------- POST sensor data ----------------
void sendSensorData(float t, float h, float p, int ldr, int rain, int cloudcover) {
  if (serverHost == "" || WiFi.status() != WL_CONNECTED) return;

  String url = "http://" + serverHost + ":" + String(serverPort) + "/api/sensor";
  HTTPClient http;
  http.begin(url);
  http.addHeader("Content-Type", "application/json");

  String mac = WiFi.macAddress();

  String payload = "{";
  payload += "\"node_id\":\"" + mac + "\",";
  payload += "\"tempC\":" + String(t, 1) + ",";
  payload += "\"humidity\":" + String(h, 1) + ",";
  payload += "\"pressure\":" + String(p, 1) + ",";
  payload += "\"ldr\":" + String(ldr) + ",";
  payload += "\"rain\":" + String(rain) + ",";
  payload += "\"cloudcover\":" + String(cloudcover);
  payload += "}";

  Serial.println("[POST] " + url);
  Serial.println(payload);

  int code = http.POST(payload);
  Serial.printf("[POST] HTTP %d\n", code);
  if (code > 0) {
    String resp = http.getString();
    Serial.println(resp);
  }
  http.end();
}

// ---------------- Setup & Loop ----------------
void setup() {
  Serial.begin(115200);
  delay(200);

  // Load saved config
  prefs.begin("config", true);
  serverHost = prefs.getString("host", "");
  serverPort = prefs.getInt("port", 5000);
  prefs.end();

  // Init sensors
  dht.begin();
  if (!bmp.begin(BMP_ADDR)) {
    Serial.println("BMP280 not found!");
  }

  // WiFi
  connectWiFi();
  sendTelegramIP();  // try once at startup

  // Web server
  server.on("/", handleRoot);
  server.on("/save", HTTP_POST, handleSave);
  server.begin();
  Serial.println("[HTTP] Config server started on port 80");
}

void loop() {
  server.handleClient();

  if (WiFi.status() == WL_CONNECTED && !telegramSent) {
    sendTelegramIP();
  }

  unsigned long now = millis();
  if (now - lastSend >= SEND_INTERVAL) {
    lastSend = now;

    float t = dht.readTemperature();
    float h = dht.readHumidity();
    float p = bmp.readPressure() / 100.0F;
    int   ldr = analogRead(LDR_PIN);
    int   rain = analogRead(RAIN_PIN);
    int   cloudcover = map(ldr, 0, 4095, 8, 0); // crude

    Serial.printf("[SENS] t=%.1f h=%.1f p=%.1f ldr=%d rain=%d cloud=%d\n",
                  t, h, p, ldr, rain, cloudcover);

    if (!isnan(t) && !isnan(h) && !isnan(p)) {
      sendSensorData(t, h, p, ldr, rain, cloudcover);
    } else {
      Serial.println("[SENS] Invalid sensor readings (NaN).");
    }
  }
}
