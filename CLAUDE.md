# CLAUDE.md — Plaka Tanıma ve Bariyer Kontrol Sistemi

> Bu dosya Claude Code için proje hafızasıdır. Her oturumun başında okunur.
> Ayrıntılı şartname ve görev listesi: `PRD.md` (yaşayan belge).
> Son güncelleme: 2026-11-27

---

## 1. Proje Özeti

Ucuz IP kamera + düşük maliyetli röle ile çalışan, **internetsiz (offline)** plaka tanıma ve bariyer açma sistemi.
Kötü görüntüde bile doğru karar için: kayıtlı plakalarla bulanık eşleştirme, çok kare oylaması, içeride/dışarıda durumu.
Emin olunamayan durumlar şüpheli kuyruğuna (web UI, ileride Telegram) düşer; admin onayları model eğitimi için veri setine dönüşür.

- Repo: `D:\GitHub\plaka-tanima-sistemi` (Windows)
- Geliştiricinin ana bilgisayarı Windows.

## 2. Çalışma Kuralları (mutlaka uy)

- **PRD.md yaşayan belgedir.** Bir görev bittiğinde ilgili kutuyu `- [x]` yap, satır sonuna ` ✅ YYYY-MM-DD (commit)` ekle. Yarım kalanlar `- [~]` + 🟨 açıklama. Modül özet tablosu (Bölüm 9) ve değişiklik günlüğü (Bölüm 11) güncellenir.
- Commit mesajlarında görev kimliği kullan: `feat(M4.7): USB röle sürücüsü`.
- **Windows'ta native çalışır** (Python venv + NSSM servisi). **Docker sadece Linux üretim** için (Faz 6).
- Platforma özgü kod sadece `backend/app/platform/` katmanında. Yollar `pathlib`, ayarlar `config.yaml` + ortam değişkeni.
- **Port 8585.** 8080 geliştiricinin PC'sinde dolu, kullanma.
- Frontend **React + MUI (Vite, TypeScript)**. Derlenmiş `dist/` FastAPI tarafından servis edilir; Node.js sadece derleme için.
- `frontend/dist/` geliştirme aşamasında **depoya commit edilir** (saha `guncelle.cmd` ile git'ten çeker). Frontend değişikliğini commit'lemeden önce `npm run build` çalıştır, `dist`'i de aynı commit'e ekle. Üretimde tekrar `.gitignore`'a alınacak.
- Windows ön koşul kurulum dosyaları (Python, Node.js, VC++ Runtime) `installers/` altında tutulur; kurulum dokümanı `docs/KURULUM.md`.
- ALPR modelleri `data/models` altında (servis SYSTEM hesabıyla çalışınca tekrar indirmesin).
- Sistem internet olmadan tam çalışmalı. İnternet sadece opsiyonel özellikler (Telegram, mobil uzaktan açma) için.

## 3. Teknoloji Yığını

Python 3.12/3.13 · FastAPI + Uvicorn · PyAV/OpenCV (RTSP) · ONNX Runtime · `fast-alpr` · SQLite (WAL) + SQLModel · React + MUI · WebSocket · (ops.) Telegram Bot API

Klasör yapısı için PRD §4.1. Önemli: `backend/app/relay/` → röle istemcileri (şu an ESP HTTP + mock).

## 4. Mevcut Durum (2026-11-27)

- Faz 1 çekirdeği büyük ölçüde kodlandı (M1–M8, M10 temel). Gerçek Windows'ta kuruldu, arayüz 8585'te açıldı, resim yükleyerek eşleştirme ve izin/şüpheli/ret kararları doğrulandı.
- Bekleyenler: M7.2 servis doğrulaması, M5.1 Alembic, M6.7 kamera/röle/ROI ayarlarının UI'dan yapılması, M1.5 çoklu araç takibi, M1.9 gerçek kamerayla performans ölçümü.
- Ayrıntı için PRD §7 ve §9.

## 5. Saha Bilgisi (test yapılacak site)

Sahada zaten çalışan **ticari bir PTS** var. Ona dokunulmayacak, bizim sistem paralel test edilecek.

- PTS bir Windows PC'de çalışıyor. PC'nin **RS232** portu küçük siyah bir röle kutusuna gidiyor (üstünde 1–2 LED, klemensler). Bariyer açılırken kutudan tık sesi geliyor → bariyeri tetikleyen kutu bu.
- **2 IP kamera**, akılsız (unmanaged) bir switch ile PTS PC'ye bağlı.
- Kamera IP'leri **sabit: `192.168.1.51` ve `192.168.1.55`** (ONVIF Device Manager ile görüldü 2026-12-01; Dahua OEM: MAC 3c:ef:8c, firmware "2.400.General", ONVIF kullanıcısı admin; Ethernet 192.168.1.250 kartından erişiliyor, modem Wi-Fi tarafında 192.168.1.1). Ağda **DHCP yok**, modem/internet yok (izole ağ).
- Test laptopu aynı switch'e bağlanacak: **IP `192.168.1.200`, maske `255.255.255.0`, gateway ve DNS boş.** Bağlamadan önce `ping` ile adres boş mu kontrol et; PTS PC'nin `ipconfig` maskesini doğrula.
- Laptopun internet erişimi Wi-Fi'dan. Wi-Fi ağı da `192.168.1.x` ise yönlendirme karışır → testte Wi-Fi'ı kapat veya modemin aralığını değiştir.
- Kurallar: kamera ayarlarına (çözünürlük, codec, FPS, enstantane, IR) **dokunma**, PTS bunlara göre kalibre. Laptopta ICS/ağ köprüsü kapalı olmalı (DHCP dağıtıp sistemi bozabilir). Kamera bağlantı limiti dolarsa PTS'in akışı düşebilir → ilk testte PTS ekranını izle. Önce **substream** ile başla.
- Modemi kamera switch'ine **bağlama** (IP çakışması, kameraların internete açılması). Kamera ağı izole kalacak; sunucu iki ağa ayrı kartlarla bağlanacak (laptop: Ethernet + Wi-Fi; masaüstü: ikinci kart olarak USB 3.0 gigabit adaptör).

## 6. Donanım Kararları

### Röle: **USB röle** (ESP/Wi-Fi planı iptal)
- Gerekçe: Wi-Fi istenmiyor, çünkü modem giderse kapı açılamaz. PTS gibi kablolu çalışacak. Shelly pahalı bulundu; ESP kartları (~1000 TL) de pahalı bulundu.
- Alınacak: 1 kanal USB röle modülü. İki olası tip:
  - **LCUS-1 (CH340, seri port):** COM port / `/dev/ttyUSB0`. 9600 baud. Çek: `A0 01 01 A2`, bırak: `A0 01 00 A1`.
  - **HID röle (ATtiny45, "USBRelay1/2"):** sürücüsüz, COM port olarak görünmez; `hidapi` / `pyhid-usb-relay` ile kontrol. (Robotistan'daki USB kontrollü röle kartları bu tip; ikisi de stokta değildi.)
  - Hangisinin geldiği Aygıt Yöneticisi'nden anlaşılır. **Backend iki tipi de desteklemeli.**
- Bağlantı: rölenin **COM–NO** çıkışı bariyer kartının **OPEN/START/PUSH** girişine, mevcut PTS rölesine **paralel** (ikisi de kuru kontak, birbirini etkilemez). 0.5–1 sn darbe.
- Bağlamadan önce: enerjiyi kes, mevcut kabloların fotoğrafını çek, multimetreyle OPEN girişindeki gerilimi ölç (genelde 12/24V). Fotosel gibi güvenlik girişlerine dokunma.
- Geliştiricinin elinde: havya seti, multimetre, boşta bir **Banana Pi M1** (plaka tanımaya yetmez; gerekirse sadece ağ üzerinden röle kontrolcüsü olarak kullanılabilir — yedek seçenek).
- **Mevcut PTS röle kutusu** (fotoğraflar 2026-11-30): 3 röleli (önde START1-3 / STOP1-3 LED'leri), ayrı 12V adaptörle beslenir, PTS PC'ye USB-RS232 çevirici + DB9 ile bağlı. Klemens etiketi: 1 No3, 2 Com3, 3 Nc3, 4 No2, 5 Com2, 6 Nc2, 7 No1, 8 Com1, 9 Nc1, 13 Vcc+, 14 Gnd, 18 Rx2, 19 Tx2, 20 Gnd, 24 In4, 25 In3, 26 In2, 27 In1.
  - **Protokol çözüldü (2026-12-20, MasterPTS decompile):** 9600 8N1, röle numarası tek ASCII karakter `1`/`2`/`3`, cevap yok, darbe süresini kutu belirler. MasterPTS'te port `COM3`, giriş röle 1, çıkış röle 2. Uygulamada `relay.url: rs232:COM3:1` (M4.8). Kutunun girişleri (In1–4) `_$INPUT$<bitmask>` satırı gönderir (loop dedektörü, kullanılmıyor).
  - Plan: bizim USB rölenin (USBRelay4, HID) kanal COM/NO'su, bariyere giden kanalın **Com/No** klemenslerine paralel. Hangi kanalın hangi bariyer olduğu LED'lerden henüz belirlenmedi; kabloların No'da mı Nc'de mi olduğu ve gerilim ölçülmedi.
- Bariyer kartı klemens fotoğrafları hâlâ yok.
- **Sahadaki PC** (Görev Yöneticisi, 2026-11-30): i5-6400 4 çekirdek, **4 GB DDR3 (tek yuva dolu)**, WD 500 GB **HDD sürekli %85–100 meşgul**, Intel HD 530, Windows 10 (etkinleştirilmemiş). Üzerinde **MasterPTS** çalışıyor (2 IP kamera, IR destekli), yavaş. RAM %59 dolu (1,7 GB boş) → asıl darboğaz disk; önce SSD, sonra RAM. Skylake + DDR3 kart → büyük ihtimalle **DDR3L (1,35 V)** gerekir, mevcut modülle aynı hız/voltaj alınmalı. Ethernet trafiği 0 göründü — kameraların hangi karttan geldiği teyit edilecek.

### Sunucu
- **Laptop sadece test için.** PTS'li PC'ye sürekli yazılım kurulmayacak.
- Testler bitince uygulama **ayrı bir masaüstü PC'ye** kurulacak; monitörsüz çalışabilir. Gereksinimler: BIOS'ta "Restore on AC Power Loss = Power On", NSSM Windows servisi, uyku ve USB seçmeli askıya alma kapalı, tercihen küçük UPS.

## 7. Sıradaki İşler

**Kod (Claude Code):**
1. **M4 güncellemesi — USB röle sürücüsü** (`backend/app/relay/`):
   - Ortak röle arayüzü; uygulamalar: `usb_serial` (LCUS-1/CH340, pyserial), `usb_hid` (hidapi), mevcut `esp_http`, `mock`.
   - `config.yaml`'da kapı başına `relay.type` + parametreler (pulse_ms varsayılan 700, max 3000).
   - Seri portu sabit COM numarasıyla değil **VID/PID ile otomatik bul** (CH340: `1A86:7523`); bulunamazsa açık hata + UI'da çevrimdışı.
   - Açılışta röle kapalı gönder (güvenli durum); R6 minimum bekleme korunur; her açma audit_log'a.
   - Sağlık kontrolü: cihaz takılı mı (M4.5 göstergesine bağla).
   - Birim testleri (seri/HID katmanı mock'lanarak).
2. **"Sadece kaydet" test modu:** kapı bazında röleyi tetiklemeden "açardım" kararını loglama (sahada ilk günler PTS ile karşılaştırma için). M3.5'teki ayarla birleştirilebilir.
3. **PTS karşılaştırma raporu** (opsiyonel): kendi kararlarımızı zaman damgasıyla dışa aktarma, okuma oranı / kaçırma analizi.
4. **PRD güncelle:** §3.2 röle bölümü ESP → USB röle; §3.4 malzeme listesi; §8 riskler (USB askıya alma, COM port değişimi); M4 görevlerini yeni karara göre düzenle; değişiklik günlüğüne 0.5 ekle.
5. Bekleyen Faz 1 işleri: M7.2 servis doğrulaması, M6.7 (kamera/röle ayarları UI'dan), M5.1 Alembic.

**Saha (geliştirici):**
- Laptopu `192.168.1.200` ile switch'e bağla → `ping .51/.55` → RTSP'yi VLC'de test et → substream'i uygulamaya ver.
- Röle kutusu ve bariyer kartı klemenslerinin net fotoğraflarını çek.
- USB röle modülünü satın al (LCUS-1 CH340 veya HID).
- Birkaç gün "sadece kaydet" modunda çalıştır, sonra röleyi paralel bağla.

## 8. İleride

- **Mobil uygulama** ile kapıyı telefondan açma. Kesinlikle **port yönlendirme yok**. Seçenekler: telefon VPN (NetBird) ile yerel ağa bağlanır, ya da uygulama bulut sunucusuna istek atar ve saha sunucusu dışarıya doğru açtığı bağlantıdan komutu alır. Uzaktan açma internet ister; plaka ile giriş internetsiz çalışmaya devam eder.
- Telegram onay botu (M12), daire sakini erişimi (M13), Linux/Docker üretim (M15).
- Sunucu masaüstü PTS'li PC olursa: mevcut RS232 röle kutusu da kullanılabilir — protokolü PTS PC'ye yazılım kurmadan RS232 Y-kablosu + USB-RS232 adaptörle dinleyerek çıkarmak gerekir.
