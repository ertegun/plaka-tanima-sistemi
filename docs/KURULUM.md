# Kurulum Kılavuzu (Windows)

Bu belge sistemi bir Windows 10/11 bilgisayara sıfırdan kurmayı anlatır. Linux/Docker kurulumu PRD'de Faz 6 kapsamındadır.

## 1. Sistem gereksinimleri

| | En az | Önerilen |
|---|---|---|
| İşletim sistemi | Windows 10 64 bit (21H2+) | Windows 11 64 bit |
| İşlemci | 4 çekirdek (Intel N100 sınıfı) | 4+ çekirdek |
| Bellek | 4 GB | 8 GB |
| Disk | 10 GB boş (görüntüler için ek alan) | SSD, 50 GB+ |
| Ağ | Kamera ve ESP röle ile aynı yerel ağ | Kablolu bağlantı |

Kurulumda internet gerekir: Python paketleri, npm paketleri ve ALPR modelleri bir kez indirilir. Kurulumdan sonra sistem **tamamen internetsiz** çalışır.

### Kurulan yazılımlar

| Yazılım | Sürüm | Neden |
|---|---|---|
| Python | 3.13 (3.12 ve 3.14 de olur) | Backend: FastAPI, ONNX Runtime, OpenCV |
| Node.js | Güncel LTS (20+) | React + MUI arayüzünü derlemek için. Çalışma sırasında gerekmez. |
| Microsoft Visual C++ Runtime | 2015–2022 x64 (14.40+) | onnxruntime ve OpenCV'nin Windows bağımlılığı |
| NSSM | 2.24+ | Uygulamayı Windows servisi olarak çalıştırmak için (isteğe bağlı) |

## 2. Hızlı kurulum (önerilen)

1. Proje klasörünü bilgisayara kopyalayın (ör. `D:\GitHub\plaka-tanima-sistemi`).
2. **`kurulum.cmd`** dosyasına çift tıklayın. Yönetici izni ister.
3. Script sırayla şunları yapar:
   1. **Ön koşullar:** Python, Node.js ve VC++ Runtime kurulu değilse `installers\` klasöründeki dosyalarla sessizce kurar. Dosyalar yoksa önce resmi sitelerden indirir.
   2. **Uygulama:** Python sanal ortamı ve paketler, `config.yaml`, ALPR modelleri ve arayüz derlemesi.
   3. **Servis:** İsterseniz Windows servisi olarak kurar (bilgisayar açılınca otomatik başlar).
4. Tarayıcıda **http://localhost:8585** adresini açın.
5. İlk admin parolası `data\ILK_ADMIN_PAROLASI.txt` dosyasındadır. Giriş yapın, **Ayarlar → Kullanıcılar** bölümünden kendi kullanıcınızı oluşturun ve bu dosyayı silin.

### İnternetli sahaya git ile kurulum ve güncelleme (geliştirme aşaması)
Derlenmiş arayüz (`frontend\dist`) depoda olduğundan sahada Node.js derlemesi gerekmez. Python paketleri ve ALPR modelleri internetten iner.

1. Git'i kurun: `winget install -e --id Git.Git` (yeni bir PowerShell penceresi açın).
2. Klonlayın (geliştirilen dal hangisiyse `-b` ile o dalı verin):
   `git clone -b main https://github.com/ertegun/plaka-tanima-sistemi.git C:\plaka-tanima-sistemi`
3. `C:\plaka-tanima-sistemi\kurulum.cmd`'ye çift tıklayın (yukarıdaki hızlı kurulumla aynı).

**Güncelleme:** `guncelle.cmd`'ye çift tıklayın. Klasörde `.git` olduğu için betik zip aramaz, `git fetch` ile yeni commit'lere bakar ve varsa: servisi durdurur, veritabanını yedekler, `git merge --ff-only` ile kodu çeker, Python paketlerini kurar, servisi başlatır. Açılmazsa `git reset --hard` ile eski commit'e döner. Klasördeki izlenen dosyaları elle değiştirmeyin; değiştirilmişse güncelleme yapılmaz (`data\` ve `config.yaml` izlenmez, korunur).

> Depo **herkese açık**: `config.yaml`, `data\` ve sahadan gelen `*.xlsx` gibi kişisel veriler asla commit edilmez (`.gitignore`). Geliştirme PC'sinde arayüzü değiştirdiyseniz commit'ten önce `npm run build` çalıştırıp `frontend\dist`'i de commit edin.

### İnternet olmayan sahaya kurulum ve güncelleme
Paketler internetli geliştirme PC'sinde `deploy\windows\paket-yap.ps1` ile `paketler\` klasörüne zip olarak hazırlanır. Zip'lere **asla** girmeyenler: `data\` (veritabanı, fotoğraflar, kapı ayarları), `backend\config.yaml` (gizli anahtar), `.venv`, `node_modules`.

| Zip | Komut | Boyut | Ne zaman |
|---|---|---|---|
| `plaka-kurulum-<sürüm>.zip` | `paket-yap.ps1 -Tam` | ~180 MB | İlk kurulum (Python/Node/VC++ kurulum dosyaları, modeller, NSSM dahil) |
| `plaka-guncelleme-<sürüm>.zip` | `paket-yap.ps1` | ~85 MB | Güncelleme, Python paketleri dahil (bağımlılık değiştiyse şart) |
| `plaka-guncelleme-<sürüm>-hafif.zip` | `paket-yap.ps1 -Hafif` | <1 MB | Sadece kod/arayüz değiştiyse |

Sürüm adı tarih + git commit'idir (ör. `20261130-1830-6309d47`); kurulu sürüm `SURUM.txt` dosyasındadır. `-Hedef E:\` verilirse zip USB belleğe de kopyalanır.

**İlk kurulum (sahada):** kurulum zip'ini `C:\plaka-tanima-sistemi` klasörüne açın, `kurulum.cmd`'yi çalıştırın. Hiçbir adım internete çıkmaz. Kamera ve röleyi **Ayarlar → Kapılar → Düzenle** ekranından seçin.

**Güncelleme (sahada):** güncelleme zip'ini **açmadan** `C:\plaka-tanima-sistemi` klasörüne (ya da takılı USB belleğin köküne) koyun ve `guncelle.cmd`'ye çift tıklayın. Betik en yeni zip'i bulur ve:
1. servisi durdurur, veritabanını `data\backups\` altına yedekler,
2. mevcut kodu `onceki-surum\` klasörüne saklar,
3. yeni kodu kopyalar (`data\`, `config.yaml`, `.venv` korunur), Python paketlerini internetsiz kurar,
4. servisi başlatıp arayüzün açıldığını kontrol eder.

Herhangi bir adım başarısız olursa (ör. hafif pakette eksik Python paketi) **otomatik olarak eski sürüme döner**. Elle geri dönmek için: `guncelle.cmd -GeriAl`.

> Veritabanı tablolarında sütun değişikliği olan güncellemeler henüz otomatik taşınmaz (M5.1 Alembic bekliyor); böyle bir sürümde ayrıca not düşülür.

## 3. Adım adım kurulum (elle)

PowerShell'i **Yönetici olarak** açın ve proje klasörüne geçin:

```powershell
cd D:\GitHub\plaka-tanima-sistemi

# 3.1 Kurulum dosyalarını indir (installers\ klasörüne)
powershell -ExecutionPolicy Bypass -File installers\indir.ps1

# 3.2 Python, Node.js, VC++ Runtime kur
powershell -ExecutionPolicy Bypass -File deploy\windows\on-kosullar.ps1

# 3.3 Uygulamayı kur (Python paketleri, modeller, arayüz derlemesi)
powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1
#    Seçenekler: -DirectML (Windows GPU hızlandırma) -NoAlpr (model yok, sadece simülasyon) -SkipFrontend

# 3.4 Ön planda çalıştır (test)
powershell -ExecutionPolicy Bypass -File deploy\windows\run.ps1

# 3.5 (isteğe bağlı) Windows servisi
winget install -e --id NSSM.NSSM
powershell -ExecutionPolicy Bypass -File deploy\windows\install-service.ps1
```

## 4. Yapılandırma: `backend\config.yaml`

Kurulum bu dosyayı `config.example.yaml`'dan üretir. Rastgele bir `secret_key` ve röle token'ı yazar; token'ı ekrana da basar.

| Alan | Açıklama |
|---|---|
| `gates[].camera.sub_url` | Kameranın düşük çözünürlüklü akışı (hareket algılama) |
| `gates[].camera.main_url` | Ana akış (plaka okuma) |
| `gates[].camera.roi` | Hareketin ve plakanın aranacağı bölge (oran): dikdörtgen `[x1, y1, x2, y2]` veya çokgen `[[x, y], …]`. Ayarlar ekranından çizmek daha kolay. |
| `gates[].relay.url` | ESP röle adresi, ör. `http://192.168.1.50`. Test için `mock`. |
| `gates[].relay.token` | Firmware'deki `RELAY_TOKEN` ile aynı olmalı |
| `decision.*` | Karar eşikleri. Arayüzden de değiştirilebilir. |
| `dev_mode` | Test sayfası. Üretimde `false` yapın. |
| `retention_days` | Görüntü saklama süresi, gün (KVKK, varsayılan 30) |
| `event_retention_days` | Geçiş kayıtları ve biten misafir izinleri, gün (varsayılan 365) |
| `label_retention_days` | Etiketli kayıtlar ve görüntüleri, gün (varsayılan 730) |

KVKK aydınlatma metni arayüzde **KVKK Metni** sayfasında bu sürelerle otomatik oluşur; site adı ve adresi oradan girilir, "PDF indir" ile PDF alınır.

**Kamera adresi örnekleri:**
- Hikvision: `rtsp://kullanici:parola@IP:554/Streaming/Channels/101` (ana), `.../102` (alt)
- Dahua: `rtsp://kullanici:parola@IP:554/cam/realmonitor?channel=1&subtype=0` (ana), `subtype=1` (alt)
- Kayıtlı video ile test: `C:/kayit/giris.mp4` (gerçek zamanlı hızda, döngüyle oynatılır)
- USB kamera: `0`

Değişiklikten sonra uygulamayı yeniden başlatın (servis kuruluysa: `nssm restart PlakaBariyer`).

## 5. Kamera ve röle olmadan deneme

1. `config.yaml` içinde `relay.url: mock` yazın.
2. Arayüzde **Test** sayfasını açın:
   - **Geçiş simülasyonu:** Okuma dizisi girerek karar akışını deneyin (ör. `34A8C12?`).
   - **Fotoğrafla ALPR:** Bir araç fotoğrafı yükleyip modelin okumasını görün.
3. Sahada çektiğiniz videoları `camera.sub_url` alanına dosya yolu olarak verip gerçek akış gibi test edebilirsiniz.

## 6. ESP röle

`firmware\esp-relay\README.md` dosyasında bağlantı şeması ve yükleme adımları var. Kısaca:
1. VS Code + PlatformIO eklentisi.
2. `src\config.example.h` dosyasını `src\config.h` adıyla kopyalayıp Wi-Fi, IP ve token bilgilerini yazın.
3. Wemos'u USB ile bağlayıp yükleyin. CH340 sürücüsü sadece bu ilk yükleme için gerekebilir.

## 7. Bakım

| İş | Komut |
|---|---|
| Servisi kur / yeniden kur | `servis-kur.cmd`'ye çift tıklayın (yönetici onayı ister) |
| Servis durumu | `nssm status PlakaBariyer` |
| Yeniden başlat | `nssm restart PlakaBariyer` |
| Loglar | `data\logs\app.log` |
| Yedek al (DB + fotoğraflar, takılı USB belleğe de kopyalar) | `deploy\windows\yedek-al.ps1` → sağ tık "PowerShell ile çalıştır" (elle: `backend\.venv\Scripts\python.exe -m app.tools.backup --with-images`, backend klasöründe) |
| MasterPTS abone listesini içe aktar (daire + araç) | `backend` klasöründe: `.venv\Scripts\python.exe -m app.tools.import_masterpts C:\yol\pts.xlsx` (önce `--dry-run` ile deneyin; tekrar çalıştırmak güvenli) |
| Güncelleme | `guncelle.cmd` (git klonunda internetten, değilse zip ile; bkz. §2) |

Günlük yedek için Windows **Görev Zamanlayıcı**'da yukarıdaki yedek komutunu her gece çalışacak şekilde ekleyin.

### Arayüzden güncelleme, yeniden başlatma ve yedekler (admin)

Menü → **Güncelleme ve Yedek** (servis olarak kurulu olmalı; işler `deploy\windows\guncelle.ps1` ile SYSTEM zamanlanmış görevi olarak çalışır):

| Düğme | Ne yapar |
|---|---|
| İnternetten güncelle | Git kurulumunda `git pull`; zip kurulumunda GitHub'daki son Release'in `plaka-guncelleme-*.zip` paketini indirir |
| Zip yükle | İnternet yoksa: Releases sayfasından başka bir bilgisayarda indirilen zip'i yükler |
| Önceki sürüme dön | Zip ile yapılan son güncellemeyi geri alır |
| Servisi yeniden başlat | `net stop/start PlakaBariyer` |
| Yedekler: Şimdi yedek al / İndir / Geri yükle | Veritabanı yedekleri (`dataackups`). Uygulama her gün kendisi yedek alır; her türden son 14 tutulur. Geri yüklemeden önce mevcut veritabanının yedeği alınır |

Her güncellemeden önce veritabanı yedeklenir. Yeni sürüm açılmazsa (şema güncellemesi hatası dahil) eski koda **ve** o yedeğe kendiliğinden dönülür. Sonuç sayfada, ayrıntı `data\logs\guncelleme.log` dosyasında. `data\`, `config.yaml` ve fotoğraflara dokunulmaz.

Yeni sürüm yayınlamak (geliştirme PC'si): commit + push → `deploy\windows\paket-yap.ps1 -Yayinla` (gh CLI ile GitHub Release).

Veritabanı şeması değişirse `backendpp\db\migrations.py` listesinin sonuna adım eklenir; açılışta önce yedek alınır, adımlar tek tek ve geri alınabilir şekilde uygulanır.

### Sunucu PC'de arayüzün açılışta tam ekran başlaması

1. Sunucu PC'de Chrome ile `http://localhost:8585` açın → adres çubuğunun sağındaki **Yükle** simgesine (veya ⋮ → *Yayınla, kaydet ve paylaş* → *Yükle*) tıklayın. Masaüstüne "Plaka Bariyer" kısayolu gelir; arayüz tarayıcı değil, ayrı bir pencere olarak açılır.
2. `deploy\windows\baslangic-kisayolu.ps1` → sağ tık "PowerShell ile çalıştır". Bilgisayar açılınca uygulama tam ekran başlar (F11: pencere, Alt+F4: kapat). Kaldırmak için `-Kaldir` ile çalıştırın.

Servis henüz açılmamışsa arayüz önbellekten açılır ve "Lütfen bekleyin, program açılıyor" yazar; servis gelince kendiliğinden giriş ekranına geçer. Windows'un şifresiz otomatik oturum açması gerekir. Başka PC'lerden "Yükle" seçeneği HTTPS olmadan çıkmaz (o PC'lerde normal tarayıcıyla girin).

## 8. Sorun giderme

| Belirti | Çözüm |
|---|---|
| `DLL load failed` (onnxruntime / cv2) | VC++ Runtime eksik: `installers\vc_redist.x64.exe` dosyasını kurun |
| `ALPR yüklenemedi` | İlk kurulumda modeller indirilemedi. İnternetle `install.ps1` dosyasını tekrar çalıştırın. Modeller `data\models` klasörüne iner. |
| Arayüz "derlenmemiş" diyor | `cd frontend; npm ci; npm run build` |
| Kamera "kapalı" görünüyor | RTSP adresini VLC ile deneyin (Medya → Ağ akışı aç) |
| Röle "kapalı" görünüyor | Tarayıcıdan `http://RÖLE_IP/status` adresini açın (401 dönmesi röleye ulaşıldığını gösterir) |
| 8585 portu dolu | `config.yaml` → `http.port` değerini değiştirin |
| Arayüze başka bilgisayardan erişilemiyor | Windows Güvenlik Duvarı'nda 8585 portuna izin verin: `New-NetFirewallRule -DisplayName "Plaka Bariyer" -Direction Inbound -Protocol TCP -LocalPort 8585 -Action Allow` |

## 9. Geliştirme ortamı

```powershell
# Backend (otomatik yeniden yükleme yok; değişiklikten sonra yeniden başlatın)
cd backend; .\.venv\Scripts\activate; python -m app

# Arayüz (canlı yenileme, http://localhost:5173; API istekleri 8585'e yönlenir)
cd frontend; npm run dev

# Testler
cd backend; pip install -e ".[dev]"; pytest
```
