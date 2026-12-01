# ESP Röle Firmware'i

Bariyer kartının **OPEN / START / PUSH** girişine kuru kontak verir. Driver gerekmez; backend röleye yerel ağ üzerinden HTTP ile ulaşır.

## Önerilen donanım
- **Wemos D1 Mini (ESP8266)** ve **Wemos Relay Shield V2** (röle D1 = GPIO5 pinine bağlı)
- Bariyer kartının 12/24V aksesuar çıkışından besleme için **DC-DC buck (→ 5V)** modülü
- IP65 kutu

> ⚠️ **ESP-01S Relay Module V4 kullanmayın.** Röle GPIO0'a bağlı ve cihaz açılırken anlık çekebilir. Elektrik gidip gelince bariyer kendiliğinden açılabilir.

## Bağlantı
```
Wemos 5V  ← buck çıkışı +5V          Röle COM ─┐
Wemos GND ← buck çıkışı GND                    ├─► Bariyer kartı OPEN/START + COM/GND
                                     Röle NO  ─┘   (kumanda butonuyla paralel)
```
Bariyer kartındaki buton girişinin hangi iki klemens olduğunu kartın kılavuzundan kontrol edin. Röle sadece bu iki ucu kısa süre birleştirir; bariyere gerilim vermez.

## Derleme ve yükleme
1. VS Code'a **PlatformIO** eklentisini kurun.
2. `src/config.example.h` dosyasını `src/config.h` adıyla kopyalayıp Wi-Fi, IP ve token bilgilerini yazın.
3. Wemos'u USB ile bağlayıp `pio run -e d1_mini -t upload` komutunu çalıştırın (veya PlatformIO'daki Upload butonunu kullanın).
   - Windows'ta Wemos için CH340 USB sürücüsü **sadece bu ilk yükleme için** gerekebilir. Çalışırken USB kullanılmaz.
4. Sonraki güncellemeler ağ üzerinden yapılabilir: `pio run -e d1_mini_ota -t upload`

## Test
```powershell
curl -X POST "http://192.168.1.50/open?ms=700" -H "X-Token: DEGISTIR-roletoken"
curl "http://192.168.1.50/status" -H "X-Token: DEGISTIR-roletoken"
```

## Güvenlik özellikleri
- Açılışta röle pini önce kapalı yazılır, sonra çıkış yapılır.
- Darbe süresi en fazla 3 sn; iki açma arası en az 1,5 sn.
- Token olmayan istek reddedilir (401).
- Donanım watchdog'u (8 sn); Wi-Fi koparsa otomatik yeniden bağlanma.
