# PRD — Plaka Tanıma ve Bariyer Kontrol Sistemi

> **Kod adı:** `plaka-bariyer` · **Sürüm:** 0.5 · **Tarih:** 2026-11-26
> **Durum takibi:** Bu dosya yaşayan bir belgedir. Bir modül/görev bittiğinde ilgili kutu `- [x]` yapılır, gerekirse yanına tarih ve commit/PR referansı yazılır.

---

## 0. İşaretleme Kuralları

| İşaret | Anlam |
|---|---|
| `- [ ]` | Yapılmadı |
| `- [~]` | Devam ediyor (Markdown'da kutu gibi görünmez; metin olarak kalır) |
| `- [x]` | Tamamlandı → satır sonuna ` ✅ YYYY-MM-DD (#PR / commit)` ekle |
| `⛔` | Bloklandı → nedenini satıra yaz |

- Her görevin bir kimliği vardır (ör. `M1.3`). Commit mesajlarında bu kimlik kullanılır: `feat(M1.3): çok kare oylaması`.
- Bir modülün **Kabul Kriterleri** sağlanmadan modül başlığı tamamlandı sayılmaz.
- Modül özet tablosu (Bölüm 9) her modül bittiğinde güncellenir.

---

## 1. Ürün Özeti

Ucuz bir IP kamera ve birkaç yüz liralık ESP tabanlı röle ile çalışan, **internetsiz (offline)** çalışabilen bir plaka tanıma ve bariyer açma sistemi. Kamera görüntüsü kötü olsa bile şu yöntemlerle doğru araca karar verir:

1. kayıtlı plakalarla **bulanık eşleştirme** (kapalı küme),
2. **çok kare oylaması**,
3. **içeride/dışarıda durumu** ve davranış sinyalleri.

Karar, ayarlanabilir toleranslarla verilir. Emin olunamayan durumlar görevli/admin onayına düşer. Admin onayları ve oylamaları zamanla modeli eğitmek için veri setine dönüşür.

### 1.1 Hedefler
- Pahalı ANPR kamera ihtiyacını ortadan kaldırmak (2–4 MP giriş seviyesi kamera yeterli olmalı).
- Minimum donanım maliyeti, driver gerektirmeyen ağ tabanlı röle.
- Kayıtlı araçlar için hızlı ve güvenilir otomatik giriş.
- Yanlış açmayı (yetkisiz giriş) minimumda tutan, ayarlanabilir tolerans.
- Admin geri bildirimiyle kendini geliştiren model.

### 1.2 Kapsam Dışı (şimdilik)
- Plaka klonlamaya karşı koruma.
- Ücretli otopark / ödeme sistemi.
- Bulut zorunluluğu (sistem tamamen yerelde çalışır; internet sadece opsiyonel özellikler için).
- Bariyerin araç üstüne kapanmasını önleme (bu bariyerin kendi fotoseli veya loop dedektörünün işidir).

### 1.3 Kullanıcı Rolleri
| Rol | Yetkiler |
|---|---|
| **Admin** | Her şey: ayarlar, eşikler, kullanıcılar, araç/daire yönetimi, etiketleme, model sürümleri |
| **Görevli** | Sadece canlı ekran ve manuel açma (Bariyeri aç). Veri ekleyemez/göremez (daire, araç, misafir, geçmiş) |
| **Daire sakini** *(Faz 4+)* | Kendi araçlarını görme, misafir talebi oluşturma |

---

## 2. Platform ve Teknoloji

### 2.1 Çalışma Ortamları
| Ortam | Biçim | Not |
|---|---|---|
| **Windows 10/11** | Native: Python venv + Windows servisi (NSSM). Ön koşullar (Python 3.13, Node.js LTS, VC++ Runtime) `kurulum.cmd` ile kurulur. | **Docker yok.** Öncelikli test ortamı. |
| **Linux (Debian/Ubuntu)** | Docker / docker compose | Üretim. Tek container + volume. |

Kod tabanı ortak olmalı: platforma özgü kod sadece `platform/` katmanında. Yollar `pathlib` ile kurulur, yapılandırma ortam değişkeni veya `config.yaml` ile verilir.

### 2.2 Teknoloji Yığını
| Katman | Seçim | Gerekçe |
|---|---|---|
| Dil | Python 3.12 | ALPR ekosistemi, hızlı geliştirme. Sıcak yol ileride Rust'a taşınabilir. |
| Web/API | FastAPI + Uvicorn | Async, WebSocket, OpenAPI |
| Video | PyAV (ffmpeg) veya OpenCV | RTSP, substream/mainstream |
| Çıkarım | ONNX Runtime (CPU; Windows'ta DirectML opsiyonel) | Platformdan bağımsız |
| ALPR başlangıç modeli | `fast-alpr` (open-image-models + fast-plate-ocr) | Hazır ONNX modelleri, değiştirilebilir |
| Veritabanı | SQLite (WAL modu) + SQLAlchemy/SQLModel + Alembic | Sıfır kurulum, offline |
| Frontend | React + MUI (Vite, TypeScript); derlenmiş `dist/` FastAPI tarafından servis edilir | Zengin bileşen seti, Türkçe yerelleştirme. Node.js sadece derleme için gerekir, çalışma sırasında gerekmez. |
| Canlı güncelleme | WebSocket | Olay akışı, şüpheli kuyruğu |
| Bildirim (opsiyonel) | Telegram Bot API | İnternet varsa çalışır |

### 2.3 Fonksiyonel Olmayan Gereksinimler
| Kod | Gereksinim | Hedef |
|---|---|---|
| NFR-1 | Araç durduktan sonra bariyer açılma süresi | ≤ 1.5 sn (otomatik açılışta) |
| NFR-2 | Boşta CPU kullanımı (1 kamera) | < %5 (hareket yokken model çalışmaz) |
| NFR-3 | RAM (1 kamera) | < 700 MB |
| NFR-4 | Offline çalışma | İnternet yokken tüm temel özellikler çalışır |
| NFR-5 | Otomatik başlama | Windows servisi / Docker `restart: unless-stopped` |
| NFR-6 | Kamera kopması | Otomatik yeniden bağlanma, UI'da uyarı |
| NFR-7 | Röle güvenliği | Açılışta röle kapalı kalır, darbe süresi sınırlı, token ile yetkilendirme |
| NFR-8 | Veri saklama (KVKK) | Görüntü saklama süresi ayarlanabilir (varsayılan 30 gün), otomatik temizlik |
| NFR-9 | Denetim izi | Her açma (otomatik/manuel/Telegram) kim/ne/neden bilgisiyle kaydedilir |

---

## 3. Donanım

### 3.1 Kamera
- RTSP destekli 2–4 MP IP kamera: kızılötesi, WDR, mümkünse ayarlanabilir enstantane.
- Varifokal lens (2.8–12 mm) tercih edilir.
- Montaj: aracın durduğu noktaya 3–6 m mesafe, plakaya göre 30°'den az açı, plaka görüntüde en az ~130–150 px genişlikte.
- İki akış kullanılır: **substream** (hareket algılama) ve **mainstream** (okuma).
- Driver gerekmez.

### 3.2 Röle (Bariyer Açma): ESP tabanlı, düşük maliyetli

Bariyer kartındaki **OPEN / START / PUSH** girişine kuru kontak (röle NO–COM) bağlanır. 0.5–1 sn darbe verilir.

| Seçenek | Öneri | Not |
|---|---|---|
| **A) Wemos D1 Mini (ESP8266) + Relay Shield V2** | ⭐ **Önerilen** | Röle D1 (GPIO5) pinine bağlı. Bu pin açılışta tetiklenmez, yani elektrik gidip gelince bariyer kendiliğinden açılmaz. 5V ile beslenir. |
| B) ESP32 DevKit + 1 kanal optokuplörlü 3.3V röle modülü | İyi | Daha güçlü, ileride sensör girişleri için ek pin. Röle pini olarak boot-strap olmayan bir GPIO seçilmeli (ör. GPIO26/27). |
| C) WT32-ETH01 (ESP32 + Ethernet) + röle modülü | Kablolu, en güvenilir | Wi-Fi zayıfsa tercih edilir. |
| D) ESP-01S Relay Module V4 | ⚠️ **Önerilmez** | Röle **GPIO0**'a bağlı ve low-level tetiklemeli. Açılışta röle anlık çekebilir, bu da bariyerin kendiliğinden açılması riski demek. Programlamak için ayrıca USB-seri adaptör gerekir. |
| **Mevcut RS232 röle kutusu** (MasterPTS'ten kalan, 3 röle) | Sahada hazır | USB-RS232 adaptörle sunucuya bağlanır, `relay.url: rs232:COMx:<röle>` (M4.8). Ek donanım gerekmez. |
| Arduino Nano/Uno + USB | Önerilmez | CH340 driver gerekir, Docker'a USB aktarmak zor, ağ yok. |

**Güç:** Bariyer kartında genelde 12/24V aksesuar çıkışı olur. Buradan bir DC-DC step-down (buck) modülüyle 5V alınabilir. Alternatif: ayrı 5V adaptör.

**Firmware gereksinimleri** (Arduino/PlatformIO veya ESPHome):
- `POST /open` → token doğrulama → röleyi `pulse_ms` (varsayılan 700, max 3000) süre çek → bırak.
- `GET /status` → uptime, RSSI, son açılma zamanı, firmware sürümü.
- Açılışta röle pini kesin olarak LOW/kapalı.
- Donanım watchdog'u. Wi-Fi koparsa yeniden bağlanma.
- İsteğe bağlı: fiziksel buton girişi (manuel açma), loop/fotosel girişi (araç var bilgisi).
- Sabit IP veya DHCP rezervasyonu. Sadece yerel ağdan erişim.
- OTA güncelleme.

### 3.3 Sunucu
| Ortam | Öneri |
|---|---|
| Test | Mevcut Windows PC |
| Üretim | Intel N100 sınıfı mini PC (8 GB RAM, SSD) veya yerel bir Proxmox LXC/VM. **Sahada (yerelde) olmalı.** |

### 3.4 Tahmini Malzeme Listesi (1 giriş)
| Kalem | Adet | Not |
|---|---|---|
| 2–4 MP IP kamera (varifokal, IR) | 1 | Fiyat araştırılacak |
| Wemos D1 Mini (ESP8266) | 1 | |
| Wemos Relay Shield V2 | 1 | |
| DC-DC buck 12/24V → 5V | 1 | Bariyer kartından besleme için |
| Kutu (IP65), klemens, kablo | — | |
| Mini PC (opsiyonel) | 1 | Mevcut bir sunucu kullanılabilir |

---

## 4. Mimari

```
┌──────────────┐  substream   ┌──────────────┐ tetik ┌─────────────────────┐
│  IP Kamera   ├─────────────►│ Hareket/ROI  ├──────►│ Mainstream kareleri │
└──────────────┘              └──────────────┘       └──────────┬──────────┘
                                                                ▼
                      ┌──────────────┐   ┌──────┐   ┌───────────────────────┐
                      │ Plaka tespiti├──►│ OCR  ├──►│ Takip + kare oylaması │
                      └──────────────┘   └──────┘   └──────────┬────────────┘
                                                               ▼
┌────────────┐   ┌─────────────────┐   ┌───────────────────────────────────┐
│ Araç/Daire ├──►│ Kayıtlı plaka   ├──►│ Karar motoru (puan + sert kural)  │
│ Misafir DB │   │ eşleştirme      │   └──────┬───────────────┬────────────┘
└────────────┘   └─────────────────┘          │               │
                                    otomatik  ▼     şüpheli   ▼
                                  ┌──────────────┐  ┌──────────────────────────┐
                                  │ Röle (HTTP)  │  │ Şüpheli kuyruğu          │
                                  │ ESP8266/32   │  │ Web UI / Telegram (ops.) │
                                  └──────────────┘  └──────────────────────────┘
          Tüm olaylar → SQLite + görüntüler → Web UI (WebSocket) → Etiketleme → Eğitim
```

### 4.1 Klasör Yapısı (öneri)
```
plaka-bariyer/
├── PRD.md
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI router'ları
│   │   ├── core/           # config, logging, auth
│   │   ├── vision/         # capture, motion, detect, ocr, tracker
│   │   ├── matching/       # fuzzy match, confusion matrix, tr format
│   │   ├── decision/       # puanlama, kurallar, eşikler
│   │   ├── relay/          # ESP HTTP istemcisi, mock röle
│   │   ├── db/             # modeller, migration
│   │   ├── services/       # misafir, araç, olay, retention
│   │   ├── training/       # dataset export, değerlendirme
│   │   ├── notify/         # telegram (opsiyonel)
│   │   └── platform/       # windows service / linux özgü
│   └── tests/
├── frontend/               # React + MUI (Vite, TS) → dist/
├── installers/             # Python, Node.js, VC++ kurulum dosyaları (indir.ps1)
├── docs/                   # KURULUM.md
├── firmware/esp-relay/     # PlatformIO projesi
├── deploy/
│   ├── windows/            # servis kurulum scriptleri
│   └── docker/             # Dockerfile, compose.yaml
└── data/                   # (gitignore) db, görüntüler, modeller
```

---

## 5. Veri Modeli (taslak)

| Tablo | Alanlar (özet) |
|---|---|
| `users` | id, kullanıcı adı, parola hash, rol, aktif |
| `units` (daireler) | id, blok, daire_no, sahip adı, telefon (ops.), not |
| `vehicles` | id, plaka (normalize), unit_id, marka/model (ops.), renk, tip (otomobil/SUV/ticari/motosiklet), kapak fotoğrafı (snapshot_id), aktif, tolerans_override, notlar |
| `guest_passes` | id, plaka, unit_id, tip (`tek_seferlik` / `süreli`), başlangıç, bitiş, kalan_kullanım, oluşturan, durum |
| `gates` | id, ad, yön (`giriş`/`çıkış`/`çift`), kamera_url_sub, kamera_url_main, röle_url, röle_token, roi, çıkışta_aç (bool), eşikler |
| `events` | id, gate_id, zaman, yön, okunan_metin, aday_vehicle_id, puan, karar (`auto_open`/`suspicious`/`denied`/`manual_open`/`logged`), karar_veren, gerekçe(JSON), snapshot ve plaka kırpıntısı yolları |
| `frame_reads` | id, event_id, kare_no, kutu, okunan_metin, karakter_güvenleri(JSON) |
| `labels` | id, event_id, doğru_plaka, doğru_vehicle_id, etiketleyen, kaynak (`web`/`telegram`), zaman, oy (`evet`/`hayır`) |
| `presence` | vehicle_id, durum (`içeride`/`dışarıda`), son_değişim |
| `model_versions` | id, ad, dosya, metrikler(JSON), aktif, oluşturulma |
| `settings` | anahtar, değer (JSON) |
| `audit_log` | id, kullanıcı, eylem, hedef, zaman, detay |

---

## 6. Karar Motoru (özet şartname)

**Puan bileşenleri** (ağırlıklar ayarlanabilir, başlangıç değerleri F2'de belirlenecek):

| Sinyal | Rol |
|---|---|
| S_ocr: oylanmış metin ile aday plaka arasındaki benzerlik (karıştırma matrisli edit mesafesi) | Ana sinyal |
| S_cons: kareler arası tutarlılık | Yüksek |
| S_presence: aday girişte zaten "içeride" ise eleme | Eleme kuralı |
| S_time: saat/gün alışkanlığı | Düşük (F5) |
| S_look: renk/tip benzerliği (gece IR'da devre dışı) | Düşük (F5) |

**Karar bantları:** `puan ≥ T_high` → otomatik aç · `T_low ≤ puan < T_high` → şüpheli · `puan < T_low` → reddet/kaydet.

**Sert kurallar (puan ne olursa olsun):**
- R1: Minimum OCR kanıtı yoksa (il kodu ve karakterlerin en az N'i tutmuyorsa) otomatik açılmaz.
- R2: En iyi iki aday arasındaki fark `margin_min`'den küçükse otomatik açılmaz.
- R3: S_time ve S_look tek başına asla açma sebebi olamaz.
- R4: Süresi dolmuş veya kullanımı bitmiş misafir kaydı geçersizdir.
- R5: Pasif araç açılmaz.
- R6: Aynı kapı için iki açma arasında minimum bekleme süresi (tekrar tetiklemeyi önler).

Her kararın gerekçesi (`events.gerekçe`) JSON olarak saklanır ve UI'da gösterilir.

**Türk plaka formatı:** il kodu `01–81` + 1–3 harf + 2–4 rakam. Format dışı okumalar düzeltme için aday üretir ama doğrudan eşleşme sayılmaz.

---

## 7. Modüller ve Görevler

### FAZ 0 — Hazırlık ve Saha

#### M0 · Proje İskeleti ve Saha Testi
- [x] M0.1 Repo oluştur, klasör yapısı, `README`, lisans, `.gitignore` ✅ 2026-11-25 — lisans dosyası hariç
- [x] M0.2 Python proje yapısı (`pyproject.toml`, ruff, pytest, pre-commit) ✅ 2026-11-25 — pre-commit hariç
- [x] M0.3 `config.yaml` + ortam değişkeni yükleyici, Windows/Linux yol soyutlaması ✅ 2026-11-25
- [ ] M0.4 Kamera montajı ve açı ayarı, gece/gündüz test kayıtları (1–2 hafta)
- [ ] M0.5 Kaydedilen görüntülerden ilk test seti (en az 300 geçiş, gece/gündüz karışık)
- [ ] M0.6 Mevcut `fast-alpr` modelleriyle test setinde temel doğruluk ölçümü (baseline)

**Kabul:** Test setinde baseline plaka doğruluğu raporlanmış; kamera açısı plaka genişliği ≥130 px'i sağlıyor.

---

### FAZ 1 — Temel Sistem (MVP)

#### M1 · Görüntü Alma ve Algılama Hattı
- [x] M1.1 RTSP okuyucu (substream + mainstream), otomatik yeniden bağlanma ✅ 2026-11-25 — kayıtlı video dosyası ve USB kamera da desteklenir. 2026-12-22: aynı USB kamerayı kullanan iki kapı kamerayı aynı anda açınca DirectShow süreci sessizce çökertiyordu; yerel cihaz açma/kapama sıraya alındı
- [x] M1.2 ROI tanımı ve substream üzerinde hareket algılama (tetikleyici) ✅ 2026-11-25 — 2026-12-02: ROI dışında kalan plaka okumaları (park halindeki araçlar) atılır — 2026-12-03: ROI çokgen olabilir (çapraz kamera, ataç yeri gibi alanlar dışarıda bırakılır); hareket de sadece çokgen içinde ölçülür
- [x] M1.3 Plaka tespiti (ONNX), sadece tetik varken çalışır ✅ 2026-11-25 — fast-alpr ONNX, sentetik görüntüde ~33 ms (CPU)
- [x] M1.4 OCR (ONNX), karakter bazlı güven skorları ✅ 2026-11-25
- [~] M1.5 Plaka takibi (IoU/merkez), aynı araç için karelerin gruplanması 🟨 kapı başına tek araç varsayımıyla gruplama var; çoklu araç takibi yok — 2026-12-12: aynı kapıda 60 sn içinde benzer okuma (≥0.6) açmıyor ve öncekinden iyi değilse yeni olay yazılmaz (saha verisinde olayların ~%32'si bekleyen/park eden araç tekrarıydı)
- [x] M1.6 Çok kare oylaması (karakter konumu bazında ağırlıklı çoğunluk) ✅ 2026-11-25 — 2026-12-12: son `min_reads` okuma aynı ve güveni ≥0.95 ise burst erken biter; bulanıkta kareler zamana yayılarak sürer
- [x] M1.7 Geçiş yönü tespiti (plaka kutusunun hareket yönü) ✅ 2026-11-25
- [x] M1.7a Çıkışın giriş sanılması (sahada 4752 giriş / 483 çıkış): net plakada 2 karede durulduğu için hareketten yön çıkmıyor, iki yönlü kapı belirsizde hep "giriş" diyordu. İki yönlü kapıda en az 3 kare okunur; yön yine belirsizse içeride bilinen kayıtlı araç çıkış sayılır (gerekçede `direction_from: presence`). Misafir ve kayıtsız araçta belirsiz yön hâlâ giriş. ✅ 2026-12-22
- [x] M1.8 Snapshot + plaka kırpıntısı kaydı ✅ 2026-11-25
- [~] M1.9 Performans: boşta CPU < %5, 1 kamera RAM < 700 MB ölçümü 🟨 sentetik videoyla 1 kamera ~260 MB RAM ölçüldü; Windows'ta ve gerçek kamerayla ölçülecek
- [~] M1.10 Kapıda bekleme süresi ve geçiş kareleri: her olaya ilk hareket (`motion_at`) ve bariyer açma komutu (`opened_at`) zamanı yazılır; Geçmiş'te "Bekleme" sütunu. 2026-12-13: video kaldırıldı; yerine geçişte modele verilen tüm kareler (plakasız denemeler dahil, en fazla son 60, 640 px JPEG) zaman damgası, okuma ve plaka kutusuyla olaya kaydedilir ve olay detayında döngüyle oynatılır (karar karesi yeşil, aynı okuma mavi, farklı okuma turuncu). Süreler: ilk hareket → plakanın ilk görüldüğü kare → karar → açılış. 🟨 sahada gerçek kamerayla doğrulanacak

**Kabul:** Test videolarında araç başına tek olay üretiliyor; NFR-2 ve NFR-3 sağlanıyor.

#### M2 · Eşleştirme
- [x] M2.1 Plaka normalizasyonu (boşluk, büyük harf, TR format doğrulama) ✅ 2026-11-25
- [x] M2.2 Karakter karıştırma matrisi (0/O/D/Q, 8/B, 1/I/L, 5/S, 2/Z, 6/G …) ✅ 2026-11-25
- [x] M2.3 Ağırlıklı edit mesafesi ile kayıtlı plaka + aktif misafir listesine eşleştirme ✅ 2026-11-25
- [x] M2.4 En iyi N aday ve aralarındaki fark (margin) hesabı ✅ 2026-11-25
- [x] M2.5 Birim testleri (sentetik bozulmuş plakalarla) ✅ 2026-11-25
- [x] M2.6 Saha okuma hatalarına göre iyileştirme: TR formatına göre düzeltme (rakam yerindeki harf → benzer rakam, harf yerindeki rakam → benzer harf, Q/W/X yok, il kodu 01–81; `GASA349` → `64SA349`), plaka başı/sonundaki eksik karakter yarı maliyet, il kodunda tek benzer karakter farkına izin (72↔77), 1↔7 ve 2↔7 karıştırma çiftleri, farklı uzunluktaki kare okumaları tutarlılığa kısmen sayılır. Olay detayında "TR formatı" düzeltilmiş okuma gösterilir ✅ 2026-12-07

**Kabul:** Sentetik testte 1–2 karakter hatalı okumalar doğru adaya eşleşiyor; benzer iki plakada margin kuralı tetikleniyor.

#### M3 · Karar Motoru
- [x] M3.1 Puanlama (S_ocr, S_cons) ve ayarlanabilir ağırlıklar ✅ 2026-11-25
- [x] M3.2 Üç bantlı karar (`T_high` / `T_low`) ✅ 2026-11-25
- [x] M3.3 Sert kurallar R1–R6 ✅ 2026-11-25
- [x] M3.4 İçeride/dışarıda durumu (`presence`) güncelleme ve eleme ✅ 2026-11-25 — varsayılan kapalı, sadece çıkış kameralıysa açılmalı
- [x] M3.5 Kapı bazında ayarlar: çıkışta aç / sadece kaydet ✅ 2026-11-25
- [x] M3.6 Araç bazında tolerans override ✅ 2026-11-25
- [x] M3.7 Karar gerekçesinin JSON olarak kaydı ✅ 2026-11-25
- [x] M3.8 Kara liste (MasterPTS'ten): kara listedeki plakaya kapı hiç açılmaz (`blacklist` kuralı her kuralın üstünde, aynı plakanın araç/misafir kaydı yok sayılır). Puan `T_low`'u geçerse canlı ekranda kırmızı uyarı + sesli bip. Kayıtlı bir araçla belirsizse (R2) şüpheliye düşer. Yönetim: **Kara Liste** sayfası, `/api/blacklist`. Yeni tablo `blacklist` (göç adımı gerekmez). ✅ 2026-12-21
- [x] M3.9 Ters yönde açmama (MasterPTS "TersYonKapiAcma"): kapı ayarında `block_wrong_way` (varsayılan kapalı). Giriş/çıkış kapısında plaka küçülüyorsa (araç kameradan uzaklaşıyor) açılmaz ve kuyruğa düşmez, sadece kaydedilir; içeride/dışarıda durumu değişmez. Yön her olayın gerekçesine `motion` olarak yazılır; anahtarı açmadan önce sahadaki olaylarda doğruluğu kontrol edilmeli. ✅ 2026-12-21

**Kabul:** Kayıtlı test olaylarının tekrar oynatılmasıyla (replay) yanlış otomatik açma = 0; şüpheli oranı raporlanıyor.

#### M4 · Röle ve Firmware
- [~] M4.1 ESP firmware (PlatformIO): `/open` (token, pulse_ms), `/status`, watchdog, açılışta güvenli durum 🟨 kod yazıldı; bu ortamda PlatformIO paket sunucusuna erişilemediği için derlenip cihazda denenmedi
- [~] M4.2 Firmware: OTA, Wi-Fi yeniden bağlanma, statik IP/DHCP rezervasyonu 🟨 OTA, Wi-Fi yeniden bağlanma, statik IP yazıldı; cihazda denenmedi
- [x] M4.3 Backend röle istemcisi: timeout, retry (1 kez), hata kaydı ✅ 2026-11-25
- [x] M4.4 Mock röle (geliştirme/test için) ✅ 2026-11-25
- [x] M4.5 Röle sağlık kontrolü (periyodik `/status`), UI'da çevrimiçi/çevrimdışı göstergesi ✅ 2026-11-25
- [x] M4.6 Bağlantı şeması dokümanı (bariyer kartı OPEN girişi, besleme) ✅ 2026-11-25 — firmware/esp-relay/README.md
- [~] M4.7 USB röle sürücüsü 🟨 `usb_hid` (dcttech USBRelayN, 16C0:05DF, `hidapi`) yazıldı ve gerçek USBRelay4 ile denendi 2026-11-30: `relay.url: usb-hid[:kanal]`, açılışta bırak, darbe sonrası bırak, `/relay/check` durum okur, uygulamadan manuel açma çalıştı. `usb_serial` (LCUS-1/CH340) yazılmadı.
- [x] M4.8 RS232 röle kutusu (eski MasterPTS kutusu, "V1" kart, 3 röle): protokol MasterPTS'ten çözüldü — 9600 8N1, röle numarası tek ASCII karakter (`1`–`3`), kart cevap vermez, darbe süresini kart belirler. `relay.url: rs232:<port>:<röle>` (ör. `rs232:COM3:1`), pyserial, ayar ekranında port/röle seçimi. Sahada MasterPTS giriş kamerası röle 1, çıkış röle 2 kullanıyordu. ✅ 2026-12-20 — kutuyla sahada denenmedi

**Kabul:** Elektrik kesilip gelince röle tetiklenmiyor; açma komutundan röle çekmesine kadar < 300 ms (yerel ağ).

#### M5 · Veritabanı ve Temel Servisler
- [x] M5.1 Şema + migration (Bölüm 5) ✅ 2026-12-02 — Alembic yerine `PRAGMA user_version` ile basit sıralı adımlar (`app/db/migrations.py`): yeni bağımlılık yok; bekleyen adım varsa önce yedek, her adım ayrı işlemde (ALTER dahil geri alınır); DB koddan yeniyse uygulama açılmaz
- [x] M5.2 Daire (unit) CRUD ✅ 2026-11-25
- [x] M5.3 Araç CRUD (plaka, daire, renk, tip, aktif) ✅ 2026-11-25
- [x] M5.4 Olay kaydı ve sorgulama (filtre: tarih, kapı, plaka, karar) ✅ 2026-11-25
- [x] M5.5 Görüntü saklama süresi ve otomatik temizlik (KVKK) ✅ 2026-11-25 — 2026-12-02: görüntü 30 gün, geçiş kaydı ve biten misafir izni 1 yıl, etiketli kayıt ve görüntüsü 2 yıl
- [x] M5.6 Denetim izi (audit_log) ✅ 2026-11-25
- [x] M5.7 Yedekleme: SQLite + görüntüler için günlük yedek scripti ✅ 2026-11-25 — python -m app.tools.backup. 2026-12-02: uygulama her gün kendisi yedek alır; yedekler türlerine göre (günlük/elle/güncelleme öncesi/...) etiketlenir, her türden son 14 saklanır
- [x] M5.8 MasterPTS abone listesi (xlsx) içe aktarma: daire + araç, tekrar çalıştırılabilir ✅ 2026-12-01 — python -m app.tools.import_masterpts pts.xlsx

#### M6 · Web Arayüzü (Temel)
- [x] M6.1 Giriş (oturum, rol bazlı yetki) ✅ 2026-11-25 — React + MUI. 2026-12-02: giriş ekranında yönetici/görevli hesapları simge olarak listelenir, sadece parola girilir; parola isteğe bağlı tarayıcıda hatırlanır (tek tıkla giriş); oturum "Çıkış"a kadar açık kalır; parola en az 4 karakter, Ayarlar'dan değiştirilebilir; görevli sadece canlı ekran + Bariyeri aç (API'de de admin dışı yazma/kayıt okuma kapalı)
- [x] M6.2 Canlı ekran: kamera önizleme (snapshot/MJPEG), son olaylar (WebSocket) ✅ 2026-11-25 · MJPEG akışı (`/api/gates/{id}/live.mjpg`, ~12 fps, koparsa kendiliğinden yeniden bağlanır) ✅ 2026-12-07
- [x] M6.3 Şüpheli kuyruğu: fotoğraf, okunan metin, adaylar, gerekçe; **Aç / Reddet** ✅ 2026-11-25 — 2026-12-02: canlı ekrandan kaldırıldı (görevli Bariyeri aç kullanır, şüpheliler Etiketleme'de)
- [x] M6.4 Manuel açma butonu ✅ 2026-11-25 — 2026-11-30: sebep sorulmaz, tıklayınca açar; tıklama anındaki kamera karesi kaydedilir
- [x] M6.9 Manuel bariyer açma raporu: fotoğraf, saat, kapı, kullanıcı; kapı/tarih filtresi ✅ 2026-11-30
- [x] M6.5 Daire ve araç yönetimi ekranları ✅ 2026-11-25
- [x] M6.6 Olay geçmişi ve filtreleme ✅ 2026-11-25 — 2026-12-03: olay tablolarında (canlı, geçmiş, etiketleme, manuel açma, olay detayı) ve araç listesinde eşleşen aracın sahibi ve dairesi ayrı sütunda; olay detayında listedeki önceki/sonraki olaya buton ve ←/→ tuşlarıyla geçiş
- [x] M6.7 Ayarlar: kapılar, kamera URL'leri, röle, eşikler, ROI çizimi ✅ 2026-11-26 — kapı ekle/düzenle/sil, "Kamerayı dene", görüntü üzerinde fareyle ROI çizimi (2026-12-03: çokgen — köşe ekle/taşı/sil); değişiklik servis yeniden başlatılmadan uygulanır, data/runtime.json'a yazılır; 2026-12-21: ayarlar sekmeli (Karar kuralları / Kapılar / Kullanıcılar / Sistem), her kuralın altında açıklama
- [x] M6.8 Sistem durumu: kamera/röle sağlığı, CPU/RAM, model sürümü ✅ 2026-11-25 — 2026-12-21: CPU/bellek çubukları (tüm bilgisayar ve uygulama), sekme açıkken 5 sn'de bir yenilenir
- [x] M6.10 Otopark ve kapasite (çoklu kapı/otopark için hazırlık): Ayarlar → Otoparklar (ad, kapasite); kamera kaydında **fiziksel kapı** (`door`, aynı bariyerin kameraları aynı ad) ve **otopark** (`parking`). İçerideki sayısı kayıtlı araçların içeride durumu + içerideki tek seferlik misafirlerden otopark başına sayılır (`GET /api/parkings`); otoparkı seçilmemiş kapı/eski kayıt ilk otoparka sayılır. Araçlar listesinde durum çipine tıklayarak içeride/dışarıda düzeltme (admin) ✅ 2026-12-22 — kayıtsız araçlar ve elle açılan geçişler sayıya girmez. Aracın plakası değiştirilince (satıldı/değişti) içeride durumu silinir. **Deneysel** (arayüzde böyle etiketli): mevcut sahada çıkış zemin sensörüyle yapıldığından gerçek sayıyı vermez; giriş/çıkış şeritleri ayrı kameralarla okunan bir sahada doğru sayıya ulaşır.
- [x] M6.11 Canlı ekran yeniden düzen: üstte otopark kartları (içeride / kapasite, boş yer, doluluk çubuğu); kapılar sekmeli, aynı kapının kameraları yan yana; geçiş olan kapının sekmesine otomatik geçer (30 sn kalır), "Sırayla" açıkken 10 sn'de bir kapı kapı döner; tek "Bariyeri aç" (aynı röleyi süren kameralar tek buton, ayrı röleler ayrı buton); son geçişler aç butonunun altında kompakt liste ✅ 2026-12-22

#### M7 · Windows Kurulumu
- [x] M7.1 Kurulum scripti (venv, bağımlılıklar, modellerin indirilmesi; offline paket opsiyonu) ✅ 2026-11-25 — gerçek Windows'ta kuruldu, arayüz 8585'te açıldı; resim yükleme, eşleştirme ve karar logları kullanıcı tarafından doğrulandı
- [~] M7.2 Windows servisi olarak çalışma (NSSM veya pywin32), otomatik başlama 🟨 NSSM ile install-service.ps1 yazıldı; servis olarak çalışma ve yeniden başlatmada otomatik açılma henüz doğrulanmadı
- [x] M7.3 Log dosyaları, log döndürme (rotation) ✅ 2026-11-25
- [x] M7.4 Güncelleme prosedürü dokümanı ✅ 2026-11-25 — docs/KURULUM.md §7
- [x] M7.5 Ön koşul kurulumu: Python, Node.js LTS, VC++ Runtime (`installers/indir.ps1`, `on-kosullar.ps1`, `kurulum.cmd`) ✅ 2026-11-25 — gerçek Windows'ta çalıştı
- [x] M7.6 Kurulum kılavuzu (`docs/KURULUM.md`) ✅ 2026-11-25
- [x] M7.7 ALPR modellerinin `data/models` altında tutulması (servis SYSTEM hesabıyla çalışınca yeniden indirmesin) ✅ 2026-11-25
- [x] M7.9 Arayüzden bakım (admin, "Güncelleme ve Yedek" sayfası): internetten güncelleme (git klonunda git pull, değilse GitHub Release paketi), internetsiz zip yükleme, önceki sürüme dönme, servisi yeniden başlatma; veritabanı yedeklerini listeleme/indirme/geri yükleme. İşi guncelle.ps1 SYSTEM zamanlanmış görevi olarak yapar (servis durunca ölmez); güncelleme açılmazsa kod ve veritabanı yedeği birlikte geri döner. `paket-yap.ps1 -Yayinla` Release yayınlar ✅ 2026-12-02 — birim testleri + guncelle.ps1 yedek geri yükleme modu yerelde çalıştırıldı; servis üzerinden uçtan uca güncelleme sahada denenecek. 2026-12-22: sayfa açılınca GitHub'da yeni sürüm var mı bakar (`GET /api/maintenance/update/check`), "Güncelle" butonu sadece güncelleme varken aktif; "Güncellemeyi kontrol et" butonu
- [x] M7.8 Sunucu PC'de masaüstü uygulaması: arayüz Chrome'da uygulama olarak kurulur (manifest), açılışta tam ekran başlar (`deploy/windows/baslangic-kisayolu.ps1`); service worker arayüzü önbellekten açar, servis hazır olana kadar "Program açılıyor" gösterir ✅ 2026-12-02 — servis kapalı/açılış geçişi tarayıcıda doğrulandı; Chrome'da kurulum ve başlangıç kısayolu sahada denenecek. Diğer PC'lerden kurulum HTTPS ister (sonra)

**FAZ 1 Kabul:** Windows'ta servis olarak çalışan sistem, kayıtlı araçlara otomatik açıyor, şüphelileri UI'ya düşürüyor, internet yokken tam çalışıyor.

---

### FAZ 2 — Etiketleme ve Model Geliştirme

#### M8 · Admin Oylama / Etiketleme (Web)
- [x] M8.1 Etiketleme ekranı: olay kartı (snapshot + kırpıntı + okunan + aday) → **"Bu araç bu plaka mıydı?" Evet / Hayır / Düzelt** ✅ 2026-11-25 — 2026-12-11: butonlar "Aday doğru / Okunan doğru / Hayır / Düzelt" olarak netleştirildi
- [~] M8.2 "Düzelt" ile doğru plakayı veya aracı seçme (otomatik tamamlama) 🟨 doğru plaka elle yazılıyor; otomatik tamamlama yok
- [x] M8.3 Öncelikli kuyruk: şüpheliler, düşük güvenli otomatik açılmalar, reddedilenler ✅ 2026-11-25
- [x] M8.4 Şüpheli kuyruğundaki görevli kararlarının otomatik etiket olarak kaydı ✅ 2026-11-25
- [x] M8.5 Klavye kısayolları ile hızlı etiketleme ✅ 2026-11-25 — E / H kısayolları, O = okunan doğru (2026-12-11)
- [x] M8.6 Etiket istatistikleri (toplam, gece/gündüz, kapı bazında) ✅ 2026-11-25

#### M9 · Eğitim Hattı (offline)
- [x] M9.1 Etiketli plaka kırpıntılarını `fast-plate-ocr` eğitim formatında dışa aktarma ✅ 2026-12-07 — sahada Bakım → Eğitim verisi → İndir (ya da `python -m app.tools.training_data export`) zip üretir (kesit + fotoğraf + okumalar + etiketler; isim/daire/telefon yok); geliştirme PC'sinde `import <zip>` → `data/training/<site>/`, `build` → `data/training/ocr/{train,val,test}.csv`. Doğru plaka: etiket (evet/düzeltme) ya da puanı ≥0,90 otomatik açılış (`--sadece-etiketli` ile hariç). Kesitlerdeki %15 kenar payı kırpılır (model kutunun kendisini görür).
- [~] M9.2 Eğitim/doğrulama/test ayrımı (zaman ve araç bazlı sızıntısız) 🟨 araç bazlı yapıldı (plaka özetine göre %80/%10/%10, aynı araç tek kümede); zaman bazlı ayrım yok
- [ ] M9.3 Türk plakaları için ince ayar (fine-tune) scripti (GPU'lu ayrı makinede çalışabilir)
- [ ] M9.4 ONNX'e dışa aktarma ve model sürümü kaydı (`model_versions`)
- [ ] M9.5 **Gölge değerlendirme:** yeni model canlı akışta paralel çalışır, karar vermez, metrikleri karşılaştırılır
- [ ] M9.6 UI'dan model sürümü aktifleştirme / geri alma
- [ ] M9.7 Karıştırma matrisini etiketli veriden otomatik güncelleme
- [ ] M9.8 Eşik önerisi: etiketli verilere göre T_high/T_low için yanlış açma / şüpheli oranı eğrisi

**FAZ 2 Kabul:** İnce ayarlı model test setinde baseline'dan daha iyi; model değişimi UI'dan geri alınabilir.

---

### FAZ 3 — Misafir ve Araç Tanımlama

#### M10 · Misafir Araç Kaydı
- [x] M10.1 Tek seferlik misafir kaydı (ilk girişte kullanılır, çıkışla kapanır) ✅ 2026-11-25
- [x] M10.2 Süreli misafir kaydı (başlangıç–bitiş, isteğe bağlı kullanım limiti) ✅ 2026-11-25
- [x] M10.3 Daireye bağlı misafir talebi (görevli/admin oluşturur) ✅ 2026-11-25
- [x] M10.4 Misafir girişlerinde ayrı (daha sıkı veya ayarlanabilir) eşik ✅ 2026-11-25 — guest_t_high
- [x] M10.5 Süresi dolan kayıtların otomatik pasifleşmesi ✅ 2026-11-25
- [ ] M10.6 Misafir geçiş raporu (daire bazında)

#### M11 · Araç Profili ve Fotoğraf
- [ ] M11.1 Aracın geçiş snapshot'larından en iyi kareyi seçip **kapak fotoğrafı** yapma (netlik + plaka güveni)
- [ ] M11.2 Araç kartında: plaka, daire, kapak fotoğrafı, son geçişler
- [ ] M11.3 Admin'in kapak fotoğrafını başka bir snapshot ile değiştirmesi
- [ ] M11.4 Bilinmeyen ama sık gelen plakaların "tanımlanmamış araçlar" listesinde toplanması → tek tıkla daireye atama
- [ ] M11.5 Araç tipi/renk alanlarının fotoğraftan öneri olarak doldurulması (onay admin'de)

---

### FAZ 4 — Bildirimler ve Uzak Onay (opsiyonel, internet gerektirir)

#### M12 · Telegram Botu
- [ ] M12.1 Bot kurulumu, yetkili kullanıcı listesi (chat_id beyaz listesi)
- [ ] M12.2 Şüpheli olayda fotoğraf + okunan + aday gönderimi, **Evet (aç) / Hayır** butonları
- [ ] M12.3 Telegram'dan gelen yanıtın hem açma kararı hem **etiket** olarak kaydı (`labels.kaynak = telegram`)
- [ ] M12.4 Zaman aşımı: X sn içinde yanıt yoksa olay web kuyruğunda kalır
- [ ] M12.5 İnternet yoksa sessizce devre dışı; temel sistem etkilenmez
- [ ] M12.6 Etiketleme modu: geçmiş olayları Telegram'dan Evet/Hayır ile oylama
- [ ] M12.7 Komutlar: `/durum`, `/ac <kapı>` (yetkili + onaylı), `/misafir <plaka> <süre>`

#### M13 · Daire Sakini Erişimi
- [ ] M13.1 Sakin rolü ve daireye bağlı yetki
- [ ] M13.2 Sakinin kendi araçlarını ve geçişlerini görmesi
- [ ] M13.3 Sakinin misafir talebi oluşturması (admin onayı opsiyonel)

---

### FAZ 5 — Akıllı Tahminleme

#### M14 · Davranış ve Görünüm Sinyalleri
- [ ] M14.1 Araç bazında saat/gün histogramı (giriş/çıkış alışkanlığı) → S_time
- [ ] M14.2 Araç renk tahmini (gündüz; IR modunda otomatik devre dışı)
- [ ] M14.3 Araç tipi/boyut tahmini (hafif sınıflandırıcı veya bounding box oranı)
- [ ] M14.4 Gece/gündüz (IR) modunun otomatik algılanması
- [ ] M14.5 Sinyallerin karar motoruna ağırlıklı eklenmesi (R3 korunarak)
- [ ] M14.6 Replay ile etki ölçümü: yeni sinyallerle şüpheli oranı düşüyor mu, yanlış açma artıyor mu?
- [ ] M14.7 Anormallik uyarısı: alışılmadık saat, aynı plakanın kısa sürede iki farklı kapıdan girişi (klon şüphesi)

**Kabul:** Yanlış açma artmadan şüpheli oranında ölçülebilir düşüş.

---

### FAZ 6 — Linux / Docker Üretim

#### M15 · Docker Dağıtımı
- [ ] M15.1 Çok aşamalı Dockerfile (frontend build + Python runtime, slim imaj)
- [ ] M15.2 `compose.yaml`: volume (`data/`), `restart: unless-stopped`, healthcheck
- [ ] M15.3 Kamera/röle için ağ yapılandırması (host network veya bridge + yerel erişim)
- [ ] M15.4 Windows'tan Linux'a veri taşıma (SQLite + görüntüler + modeller)
- [ ] M15.5 Kaynak ölçümü: Windows vs Linux karşılaştırma raporu
- [ ] M15.6 Güncelleme ve geri alma prosedürü

#### M16 · Performans (ihtiyaç olursa)
- [ ] M16.1 Profil çıkarma: video çözme, tespit, OCR süreleri
- [ ] M16.2 Donanım hızlandırmalı çözme (VAAPI / QSV) değerlendirmesi
- [ ] M16.3 Sıcak yolun (capture → detect → OCR) Rust'a taşınması (`ort` crate) — sadece ölçüm gerektirirse
- [ ] M16.4 Çoklu kamera desteği ve kapı başına izolasyon

---

## 8. Riskler ve Önlemler

| Risk | Etki | Önlem |
|---|---|---|
| Benzer plakalı yabancı aracın girmesi | Yüksek | Sert kurallar R1–R2, temkinli başlangıç eşikleri, replay testleri |
| Kötü kamera açısı | Yüksek | M0.4 saha testi, piksel genişliği kontrolü |
| Gece IR parlaması | Orta | Enstantane/IR ayarı, gece için ayrı eşik |
| Türk plakalarında düşük model doğruluğu | Orta | M8–M9 etiketleme ve ince ayar |
| Wi-Fi röle kopması | Orta | Sağlık kontrolü, gerekirse WT32-ETH01 ile kablolu bağlantı |
| ESP açılışta rölenin kendiliğinden tetiklenmesi | Yüksek | GPIO0/2/15 kullanılmaz, Wemos Relay Shield (D1) veya ESP32'de güvenli pin seçilir |
| KVKK | Orta | Saklama süresi, bilgilendirme levhası, erişim kaydı |
| Telegram'ın yetkisiz kullanımı | Orta | chat_id beyaz listesi, kritik işlemler için ek onay |

---

## 9. Modül Durum Özeti

| Faz | Modül | Durum | Tamamlanma |
|---|---|---|---|
| F0 | M0 Proje iskeleti ve saha | 🟨 Devam ediyor | — |
| F1 | M1 Görüntü hattı | 🟨 Devam ediyor | — |
| F1 | M2 Eşleştirme | ✅ Tamamlandı | 2026-12-07 |
| F1 | M3 Karar motoru | ✅ Tamamlandı | 2026-11-25 |
| F1 | M4 Röle ve firmware | 🟨 Devam ediyor | — |
| F1 | M5 Veritabanı ve servisler | 🟨 Devam ediyor | — |
| F1 | M6 Web arayüzü | ✅ Tamamlandı | 2026-12-22 |
| F1 | M7 Windows kurulumu | 🟨 Devam ediyor (sadece servis doğrulaması kaldı) | — |
| F2 | M8 Admin oylama | 🟨 Devam ediyor | — |
| F2 | M9 Eğitim hattı | 🟨 Veri hattı hazır (M9.1, M9.2) | 2026-12-07 |
| F3 | M10 Misafir kaydı | 🟨 Devam ediyor | — |
| F3 | M11 Araç profili ve fotoğraf | ⬜ Başlamadı | — |
| F4 | M12 Telegram botu | ⬜ Başlamadı | — |
| F4 | M13 Daire sakini erişimi | ⬜ Başlamadı | — |
| F5 | M14 Akıllı tahminleme | ⬜ Başlamadı | — |
| F6 | M15 Docker dağıtımı | ⬜ Başlamadı | — |
| F6 | M16 Performans | ⬜ Başlamadı | — |

Durum ikonları: ⬜ Başlamadı · 🟨 Devam ediyor · ✅ Tamamlandı · ⛔ Bloklandı

---

## 10. Başarı Metrikleri

| Metrik | Hedef (F1 sonu) | Hedef (F5 sonu) |
|---|---|---|
| Kayıtlı araçta otomatik açılma oranı | ≥ %85 | ≥ %95 |
| Yanlış otomatik açma (yetkisiz araç) | 0 | 0 |
| Şüpheli kuyruğuna düşme oranı | ≤ %15 | ≤ %5 |
| Ortalama açılma süresi | ≤ 1.5 sn | ≤ 1.0 sn |

---

## 11. Değişiklik Günlüğü

| Tarih | Sürüm | Değişiklik |
|---|---|---|
| 2026-11-25 | 0.1 | İlk taslak |
| 2026-11-25 | 0.3 | Arayüz React + MUI (Vite, TS) ile yeniden yazıldı. Windows ön koşul kurulumu (Python 3.13, Node.js LTS, VC++ Runtime), kurulum.cmd ve docs/KURULUM.md eklendi. |
| 2026-11-25 | 0.2 | F1 çekirdeği kodlandı (M1–M8, M10 temel). Frontend: derlemesiz HTML+JS. margin_min varsayılanı 0.12 → 0.08 (tek karakter farklı komşu plakada net okuma engellenmesin). |
| 2026-11-25 | 0.4 | Gerçek Windows'ta kurulum doğrulandı (M7.1, M7.5): arayüz 8585'te açıldı, resim yükleyerek test, bozulmuş plakalarla (harf/rakam değişimi, 0→8 vb.) eşleştirme ve izin/şüpheli/ret kararları gözlemlendi. Servis doğrulaması (M7.2) bekliyor. |
| 2026-11-26 | 0.5 | M6.7: Ayarlar ekranından kapı/kamera/röle düzenleme, kamera bağlantı testi ve ROI çizimi. Kapı ayarları data/runtime.json'a yazılır, config.yaml'daki listeyi ezer; değişen kapının görüntü hattı canlı yeniden kurulur. |
| 2026-11-30 | 0.6 | M4.7: USB HID röle sürücüsü (`relay.url: usb-hid[:kanal]`, hidapi). Gerçek USBRelay4 ile uygulama üzerinden manuel açma doğrulandı. |
| 2026-11-30 | 0.7 | Manuel açma sebep sormadan tek tıkla; açılış anında kamera fotoğrafı kaydedilir. Yeni "Manuel Açma Raporu" ekranı (M6.9). |
| 2026-11-30 | 0.8 | Kapı ayar ekranı: kamera tipi (IP/USB) ve bariyer açma cihazı (USB röle/ESP/sahte) seçimi, takılı USB röle algılama, kanal seçimi, "Röleyi dene". index.html önbelleğe alınmaz. |
| 2026-11-30 | 0.9 | Tam internetsiz kurulum: `installers\indir.ps1` Python paketlerini (wheels), ALPR modellerini, NSSM ve derlenmiş arayüzü hazırlar; install.ps1 bunları kullanır. hidapi kuruluma eklendi. `yedek-al.ps1` eklendi. |
| 2026-11-30 | 0.10 | Saha kurulum/güncelleme yapısı: `deploy\windows\paket-yap.ps1` kurulum (`-Tam`), güncelleme ve hafif güncelleme (`-Hafif`) zip'leri üretir; sürüm = tarih + commit (`SURUM.txt`). Sahada `guncelle.cmd`: servisi durdurur, DB'yi yedekler, eski kodu `onceki-surum\`'e alır, yeni kodu kopyalar, paketleri internetsiz kurar, açılmazsa otomatik eski sürüme döner; `-GeriAl` ile elle dönüş. |
| 2026-12-01 | 0.11 | M5.8: sahadaki MasterPTS'ten çıkarılan abone listesi (xlsx) içe aktarılır. Daire "Ad" sütunundaki koddan (`A02 …` → A/2) çıkar; plaka varsa güncellenir; kara listedekiler pasif; TC no ve e-posta alınmaz. openpyxl gerekmez. |
| 2026-12-02 | 0.12 | M1.2: ROI artık plaka okumalarını da süzer; kutu merkezi ROI dışında kalan okumalar (park halindeki araçlar) karara girmez. |
| 2026-12-02 | 0.13 | Canlı ekrandan şüpheli kuyruğu kaldırıldı: eski kayıtta "Aç" bariyeri o an açıyordu. Görevli doğrudan "Bariyeri aç" kullanır; şüpheliler Etiketleme sayfasında tek tek etiketlenir. Kameralar yan yana. |
| 2026-12-02 | 0.14 | M5.5: otomatik görüntü temizliği etiketli olayların fotoğraflarını korur (M9 eğitim verisi kaybolmasın); gün klasörü artık dosya dosya temizlenir. |
| 2026-12-02 | 0.15 | KVKK aydınlatma metni ve giriş levhası metni taslağı: `docs/KVKK-AYDINLATMA.md` (site adı, iletişim ve saklama süreleri doldurulacak). |
| 2026-12-02 | 0.16 | M5.5: geçiş kayıtları 1 yıl, etiketli kayıtlar ve görüntüleri 2 yıl, biten misafir izinleri 1 yıl sonra otomatik silinir (`event_retention_days`, `label_retention_days`). Aydınlatma metnine süreler yazıldı; sakin bilgileri ayrılıştan sonra en geç 6 ay içinde yönetimce silinir. |
| 2026-12-02 | 0.17 | M7.8: arayüz sunucu PC'de masaüstü uygulaması gibi kurulur (manifest + simgeler) ve `baslangic-kisayolu.ps1` ile açılışta tam ekran başlar. Service worker arayüz dosyalarını önbellekte tutar; servis geç açılırsa "Lütfen bekleyin, program açılıyor" gösterilir, servis gelince kendiliğinden giriş ekranına geçer. |
| 2026-12-02 | 0.18 | M6.1: giriş ekranı hesap simgeleriyle (yönetici + görevliler), sadece parola; hatırlanan parolayla tek tıkla giriş; oturum çıkışa kadar açık. Görevli yalnızca canlı ekranı görür ve bariyeri açar; misafir ekleme, olay çözme, daire/araç/misafir listeleri ve test uçları admin'e alındı. Parola en az 4 karakter, Ayarlar'da parola değiştirme. |
| 2026-12-02 | 0.19 | M7.9: "Güncelleme ve Yedek" sayfası — arayüzden güncelleme (git/GitHub Release/zip), servisi yeniden başlatma, önceki sürüme dönme, yedek listeleme/indirme/geri yükleme. Günlük otomatik DB yedeği. M5.1: user_version tabanlı migration (Alembic yerine). Güncelleme açılmazsa veritabanı da güncelleme öncesi yedeğe döner. |
| 2026-12-03 | 0.20 | M1.2/M6.7: ROI dikdörtgen yerine çokgen (`roi: [[x,y], …]`, oran). Kenar ortasındaki noktayı sürükleyerek köşe eklenir, köşeye çift/sağ tıkla silinir. Eski `[x1,y1,x2,y2]` biçimi otomatik dikdörtgen çokgene çevrilir. Plaka süzme ve hareket ölçümü sadece çokgen içinde. |
| 2026-12-03 | 0.21 | M6.6: tablolarda plakanın yanında "Sahip / daire" sütunu (canlı, geçmiş, etiketleme, manuel açma raporu, olay detayı; araç listesinde ayrı "Sahip" sütunu ve isimle arama). Bilgi olay listelerine sunucuda eklenir, görevli de görür. |
| 2026-12-03 | 0.22 | KVKK aydınlatma metni arayüze taşındı (**KVKK Metni** sayfası): saklama süreleri config'den, veri sorumlusu bilgisi (site adı, adres, e-posta, telefon) arayüzden girilir ve `runtime.json`'a yazılır; "PDF indir" tarayıcının yazdırma → PDF olarak kaydet özelliğini kullanır. `docs/KVKK-AYDINLATMA.md` kaldırıldı. |
| 2026-12-03 | 0.23 | M6.6: olay detay penceresinde "← Önceki / Sonraki →" butonları ve sol/sağ ok tuşlarıyla listedeki (canlı, geçmiş, etiketleme, manuel açma raporu) olaylar arasında geçiş. |
| 2026-12-07 | 0.24 | M2.6: sahadaki gerçek hatalardan eşleştirme iyileştirmesi. `34KH924`→`34KH9247` (son karakter eksik) ve `77ADA919`→`72ADA919` (il kodunda 2↔7) artık otomatik açar; `ZL278`→`34BZL278` (sol taraf parlamada kayıp) reddedilmek yerine şüpheliye düşer; TR formatına oturmayan okumalar düzeltilir (`GASA349`→`64SA349`) ve eşleştirmede kullanılır. |
| 2026-12-07 | 0.25 | M6.2: canlı ekran 1,5 sn'de bir fotoğraf yerine kesintisiz MJPEG akışı (~12 fps). Kameraya ek bağlantı açmaz, görüntü hattının okuduğu son kareyi gönderir. Servis durdurulurken açık akışlar en fazla 3 sn bekletir. Not: sahadaki kameraların ana akışı da 704×576; `subtype=0` çözünürlük kazandırmıyor. |
| 2026-12-07 | 0.26 | M2.6/R1: il kodu **okunamamış** (plakanın solu kesik/parlamada kayıp, örn. `ZL278`→`34BZL278`) okumalarda il kodu kuralı engel olmaz (`R1_city_code_unread`); okunan kısım yine en az 5 birebir karakter (R1), aday farkı (R2) ve puan eşiğinden geçmeli. İl kodu **okunmuş ve farklıysa** (`35BZL278`) Şüpheli'ye düşer. `?` okunmamış değil tanınmamış sayılır. Gerekçe: 70 dairelik sıradan site; yanlış açma bedeli düşük, kapıda bekletme bedeli yüksek. |
| 2026-12-07 | 0.27 | M9.1/M9.2: eğitim verisi taşıma — sahada Bakım sayfasından zip indirilir (isteğe bağlı başlangıç tarihi), geliştirme PC'sinde içe alınıp fast-plate-ocr biçiminde train/val/test CSV kurulur. Tekrar içe almak çoğaltmaz (olay kimliğine göre birleştirir). |
| 2026-12-07 | 0.28 | M1.10: kapıda bekleme süresi (ilk hareketten bariyer açılışına, görevli şüpheliyi canlı ekrandan açsa da) her olaya kaydedilir; Geçmiş'te "Bekleme" sütunu. İsteğe bağlı düşük çözünürlüklü geçiş videosu (WebM, Ayarlar'dan aç/kapat, varsayılan kapalı); görüntülerle aynı saklama süresinde silinir. Şema: `events` tablosuna `video_path`, `motion_at`, `opened_at` (göç adımı 1–3). |
| 2026-12-11 | 0.29 | M8.1: "Evet" bazen "okunan doğru" anlamında verilmişti. Etiketleme butonları netleştirildi ("Aday doğru", yeni "Okunan doğru" = okunanı düzeltme olarak kaydeder, kısayol O). Tek seferlik `python -m app.tools.label_reset --uygula`: son etiketi webden gelen "Hayır"lar ve okunan≠aday "Evet"ler yedek alınıp silinir, olaylar yeniden etiketlenir (saha kopyasında 114 olay). |
| 2026-12-12 | 0.30 | Saha verisi (6.598 olay) incelendi. Kaçırmaların çoğu görüntü kaynaklı (D1 704×576, hareket bulanıklığı, aşırı pozlama); model değişimi bekletildi. M1.5: tekrar eden olaylar bastırılır (simülasyonda 2.082 olay, hiçbir otomatik açma etkilenmez). M1.6: net plakada erken karar; sahada önerilen kare sayısı 15, kare aralığı 0.15 sn (önceki 5 / 0). |
| 2026-12-13 | 0.31 | M1.10: saha verisinde "tanıma" süresi olayların %10'unda 10 sn'yi aşıyordu; ölçüm ilk hareketten başladığı için aracın yaklaşması ve plakasız denemeler de süreye giriyordu (video kapalıydı, sebep video değildi). Geçiş videosu (WebM, Ayarlar kartı, `/api/settings/video`) kaldırıldı; yerine plaka okumada kullanılan kareler olaya kaydedilip olay detayında peş peşe oynatılır, kararı veren kare işaretlenir. Yeni süre: ilk hareketten plakanın ilk görüldüğü kareye (`first_plate_s`). Şema: `events.frames` (göç adımı 4); `video_path` sütunu artık kullanılmıyor. |
| 2026-12-20 | 0.32 | M4.8: MasterPTS (sahadan alınan kopya) decompile edildi. Bariyer komutu: RS232 9600 8N1, röle numarası ASCII `1`/`2`/`3`. Yeni röle tipi `rs232:<port>:<röle>`; ayar ekranında seçilir. MasterPTS'in plaka motoru SimpleLPR 2 (2017, klasik görüntü işleme). |
| 2026-12-21 | 0.33 | M3.8 kara liste (asla açmaz, canlı ekranda sesli uyarı) ve M3.9 ters yönde açmama (kapı başına anahtar, varsayılan kapalı) — MasterPTS'in bizde olmayan iki özelliği. Olay gerekçesine aracın hareket yönü (`motion`) eklendi. |
| 2026-12-21 | 0.34 | M6.7/M6.8: Ayarlar ekranı sekmelere ayrıldı; karar kurallarına açıklamalar, Sistem sekmesine canlı CPU/bellek göstergesi eklendi. |
| 2026-12-22 | 0.35 | M7.9: Güncelleme sayfası açılışta yeni sürümü kontrol eder (git: HEAD'in GitHub'ın kaç commit gerisinde olduğu; paket: son Release). "Güncel" / "Yeni sürüm var: eski → yeni (N değişiklik)" yazar, Güncelle butonu sadece güncelleme varken aktif, elle kontrol butonu eklendi. Son başarılı işlem artık yeşil uyarı yerine sönük bir satır. |
| 2026-12-22 | 0.36 | M6.10/M6.11: otopark tanımı ve kapasite, kamera kaydına fiziksel kapı ve otopark alanları (merkezi/çoklu kapı yapısına hazırlık). Canlı ekranda otopark doluluğu, kapı sekmeleri (geçişte otomatik geçiş, 10 sn'de bir sırayla), kapı başına tek aç butonu ve kompakt son geçişler. DB şeması 6: `presence.parking_id`, `guest_passes.parking_id`. |
| 2026-12-22 | 0.37 | M1.7a: iki yönlü kapıda çıkışın giriş sanılması düzeltildi (en az 3 kare, belirsiz yönde içeride/dışarıda durumuna bakılır). |
| 2026-12-22 | 0.38 | M1.1: aynı USB kamerayı kullanan kapılar kamerayı aynı anda açınca uygulama çöküyor ve kamera bulunamıyordu; USB kamera açma/kapama tek kilitle sırayla yapılır (RTSP etkilenmez). |
