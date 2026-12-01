// Bu dosyayı config.h olarak kopyalayıp düzenleyin. config.h git'e eklenmez.
#pragma once

#define WIFI_SSID      "WIFI_ADI"
#define WIFI_PASS      "WIFI_PAROLASI"
#define RELAY_TOKEN    "DEGISTIR-roletoken"   // backend config.yaml → relay.token ile aynı
#define HOSTNAME       "bariyer-giris"
#define OTA_PASS       "DEGISTIR-ota"

// Sabit IP (önerilir). Kullanmayacaksanız USE_STATIC_IP satırını silin ve
// modemde DHCP rezervasyonu yapın.
#define USE_STATIC_IP
#define STATIC_IP      192, 168, 1, 50
#define GATEWAY_IP     192, 168, 1, 1
#define SUBNET_MASK    255, 255, 255, 0

// Röle modülünüz LOW ile çekiyorsa 1 yapın (Wemos Relay Shield V2: HIGH ile çeker → 0)
#define RELAY_ACTIVE_LOW 0

#define PULSE_DEFAULT_MS 700
#define PULSE_MAX_MS     3000
#define MIN_GAP_MS       1500     // iki açma arası minimum bekleme

// İsteğe bağlı: fiziksel buton (manuel açma) — kullanılmıyorsa -1
#define BUTTON_PIN      -1
