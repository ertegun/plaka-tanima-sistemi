# Plaka Tanıma ve Bariyer Sistemi

Ucuz bir IP kamera ve birkaç yüz liralık ESP röle ile çalışan, **internetsiz** plaka tanıma ve bariyer açma sistemi. Okuma kötü olsa bile kayıtlı plakalarla bulanık eşleştirme ve çok kare oylaması yaparak doğru araca karar verir. Emin olamadığı geçişleri görevli onayına bırakır.

Ayrıntılı gereksinimler ve ilerleme durumu: **[PRD.md](PRD.md)**

## Hızlı başlangıç (Windows)

**`kurulum.cmd`** dosyasına çift tıklayın. Script şunları sırayla yapar:
1. Python 3.13, Node.js LTS ve Visual C++ Runtime'ı `installers\` klasöründen kurar. Dosyalar yoksa önce indirir.
2. Python paketlerini ve ALPR modellerini kurar, React arayüzünü derler, `config.yaml` dosyasını oluşturur.
3. İsterseniz uygulamayı Windows servisi olarak kurar.

Sonra `backend\config.yaml` içinde kamera ve röle adreslerini düzenleyin ve tarayıcıda `http://localhost:8585` adresini açın. İlk admin parolası `data\ILK_ADMIN_PAROLASI.txt` dosyasındadır.

Ayrıntılı kurulum, yapılandırma ve sorun giderme: **[docs/KURULUM.md](docs/KURULUM.md)**

### Kamera ve röle olmadan deneme
- `config.yaml` içinde `relay.url: mock` yazın. Böylece sahte röle kullanılır.
- `camera.sub_url` alanına bir **video dosyası yolu** (ör. `C:/kayit/giris.mp4`) yazın. Video gerçek zamanlı hızda, döngüyle oynatılır. Sahada çektiğiniz kayıtlarla test için idealdir.
- Arayüzdeki **Test** sayfasında okuma dizisi simüle edebilir ya da bir araç fotoğrafı yükleyip ALPR sonucunu görebilirsiniz.

## Klasörler
| Klasör | İçerik |
|---|---|
| `backend/app/matching` | TR plaka formatı, karakter karıştırma matrisi, bulanık eşleştirme |
| `backend/app/vision` | RTSP okuma, hareket algılama, ALPR, çok kare oylaması |
| `backend/app/decision` | Karar motoru (puan, eşikler, R1–R6 kuralları) |
| `backend/app/services` | Geçiş işleyici, olay yayını, saklama süresi |
| `backend/app/api` | REST + WebSocket uçları |
| `frontend/` | React + MUI arayüzü (Vite, TypeScript) |
| `installers/` | Python, Node.js, VC++ kurulum dosyaları (`indir.ps1` ile) |
| `docs/` | Kurulum kılavuzu |
| `firmware/esp-relay` | Wemos D1 Mini / ESP32 röle firmware'i |
| `deploy/windows` | Ön koşul, kurulum ve servis scriptleri |
| `data/` | Veritabanı, görüntüler, loglar (git'e eklenmez) |

## Nasıl karar veriyor?
1. Kamera alt akışında (substream) ROI bölgesinde hareket olunca ana akıştan 10–15 kare okunur.
2. Okumalar karakter konumu bazında, OCR güveniyle ağırlıklı oylanır.
3. Sonuç **sadece kayıtlı plakalar ve geçerli misafirler** içinde aranır. Görsel olarak karışan karakterler (8/B, 0/O, 5/S…) ucuz sayılır.
4. Puan ≥ `t_high` ise bariyer otomatik açılır. `t_low`–`t_high` arası şüpheli kuyruğuna düşer. `t_low` altı reddedilir.
5. Sert kurallar: il kodu tutmalı, en az N karakter birebir tutmalı, birbirine çok yakın iki kayıtlı plaka varsa otomatik açılmaz.

Her kararın gerekçesi olay detayında görünür. Admin **Etiketleme** sayfasında "Bu araç bu plaka mıydı?" sorusunu yanıtladıkça eğitim verisi birikir.

## Geliştirme
```bash
cd backend && python -m venv .venv && .venv/Scripts/activate   # Linux: source .venv/bin/activate
pip install -e ".[alpr,dev]" && pytest && python -m app        # API: http://localhost:8585/docs

cd frontend && npm install && npm run dev                      # http://localhost:5173 (canlı yenileme)
```
