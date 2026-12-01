// ESP röle firmware'i (M4.1, M4.2)
//   POST /open?ms=700   (başlık: X-Token)  → röleyi darbe süresi kadar çeker
//   GET  /status        (başlık: X-Token)  → uptime, RSSI, son açılma, sürüm
// Güvenlik: açılışta röle kesin kapalı; darbe süresi sınırlı; token zorunlu; donanım watchdog'u.
#include <Arduino.h>
#include <ArduinoOTA.h>
#include "config.h"

#ifndef RELAY_PIN
#define RELAY_PIN 5
#endif

#if defined(ESP8266)
  #include <ESP8266WiFi.h>
  #include <ESP8266WebServer.h>
  ESP8266WebServer server(80);
#else
  #include <WiFi.h>
  #include <WebServer.h>
  #include <esp_task_wdt.h>
  #ifdef USE_ETHERNET
    #include <ETH.h>
  #endif
  WebServer server(80);
#endif

static const char* FW_VERSION = "0.1.0";
static const int RELAY_ON  = RELAY_ACTIVE_LOW ? LOW : HIGH;
static const int RELAY_OFF = RELAY_ACTIVE_LOW ? HIGH : LOW;

volatile bool relayActive = false;
unsigned long relayOffAt = 0;
unsigned long lastOpenAt = 0;
unsigned long openCount = 0;
unsigned long lastWifiCheck = 0;

static void relayOff() {
  digitalWrite(RELAY_PIN, RELAY_OFF);
  relayActive = false;
}

static bool authorized() {
  if (server.header("X-Token") == RELAY_TOKEN) return true;
  server.send(401, "application/json", "{\"error\":\"token\"}");
  return false;
}

static bool pulse(unsigned long ms) {
  unsigned long now = millis();
  if (relayActive || (lastOpenAt && now - lastOpenAt < MIN_GAP_MS)) return false;
  if (ms == 0) ms = PULSE_DEFAULT_MS;
  if (ms > PULSE_MAX_MS) ms = PULSE_MAX_MS;
  digitalWrite(RELAY_PIN, RELAY_ON);
  relayActive = true;
  relayOffAt = now + ms;
  lastOpenAt = now;
  openCount++;
  return true;
}

static void handleOpen() {
  if (!authorized()) return;
  unsigned long ms = server.hasArg("ms") ? server.arg("ms").toInt() : PULSE_DEFAULT_MS;
  if (pulse(ms)) {
    server.send(200, "application/json", String("{\"ok\":true,\"ms\":") + ms + "}");
  } else {
    server.send(429, "application/json", "{\"ok\":false,\"error\":\"busy\"}");
  }
}

static void handleStatus() {
  if (!authorized()) return;
  String j = "{";
  j += "\"fw\":\"" + String(FW_VERSION) + "\",";
  j += "\"uptime_s\":" + String(millis() / 1000) + ",";
#ifdef USE_ETHERNET
  j += "\"net\":\"eth\",";
#else
  j += "\"net\":\"wifi\",\"rssi\":" + String(WiFi.RSSI()) + ",";
#endif
  j += "\"relay_active\":" + String(relayActive ? "true" : "false") + ",";
  j += "\"opens\":" + String(openCount) + ",";
  j += "\"last_open_ago_s\":" + String(lastOpenAt ? (millis() - lastOpenAt) / 1000 : -1);
  j += "}";
  server.send(200, "application/json", j);
}

static void connectNetwork() {
#ifdef USE_ETHERNET
  ETH.begin();
  #ifdef USE_STATIC_IP
  ETH.config(IPAddress(STATIC_IP), IPAddress(GATEWAY_IP), IPAddress(SUBNET_MASK), IPAddress(GATEWAY_IP));
  #endif
#else
  WiFi.mode(WIFI_STA);
  WiFi.persistent(false);
  #if defined(ESP8266)
  WiFi.hostname(HOSTNAME);
  #else
  WiFi.setHostname(HOSTNAME);
  #endif
  #ifdef USE_STATIC_IP
  WiFi.config(IPAddress(STATIC_IP), IPAddress(GATEWAY_IP), IPAddress(SUBNET_MASK), IPAddress(GATEWAY_IP));
  #endif
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
#endif
}

void setup() {
  // ÖNCE röleyi kapalı konuma al: elektrik gelip gidince bariyer kendiliğinden açılmasın
  digitalWrite(RELAY_PIN, RELAY_OFF);
  pinMode(RELAY_PIN, OUTPUT);
  relayOff();
#if BUTTON_PIN >= 0
  pinMode(BUTTON_PIN, INPUT_PULLUP);
#endif
  Serial.begin(115200);
  Serial.println("\nesp-relay basliyor");

#if defined(ESP8266)
  ESP.wdtEnable(8000);
#else
  esp_task_wdt_init(8, true);
  esp_task_wdt_add(NULL);
#endif

  connectNetwork();

  const char* headers[] = {"X-Token"};
  server.collectHeaders(headers, 1);
  server.on("/open", HTTP_POST, handleOpen);
  server.on("/status", HTTP_GET, handleStatus);
  server.onNotFound([]() { server.send(404, "text/plain", "not found"); });
  server.begin();

  ArduinoOTA.setHostname(HOSTNAME);
  ArduinoOTA.setPassword(OTA_PASS);
  ArduinoOTA.onStart([]() { relayOff(); });
  ArduinoOTA.begin();
}

void loop() {
#if defined(ESP8266)
  ESP.wdtFeed();
#else
  esp_task_wdt_reset();
#endif
  server.handleClient();
  ArduinoOTA.handle();

  if (relayActive && (long)(millis() - relayOffAt) >= 0) relayOff();

#if BUTTON_PIN >= 0
  static unsigned long btnSince = 0;
  if (digitalRead(BUTTON_PIN) == LOW) {
    if (!btnSince) btnSince = millis();
    if (millis() - btnSince > 50) { pulse(PULSE_DEFAULT_MS); btnSince = 0; delay(300); }
  } else btnSince = 0;
#endif

#ifndef USE_ETHERNET
  if (millis() - lastWifiCheck > 10000) {
    lastWifiCheck = millis();
    if (WiFi.status() != WL_CONNECTED) { WiFi.disconnect(); WiFi.begin(WIFI_SSID, WIFI_PASS); }
  }
#endif
  delay(2);
}
