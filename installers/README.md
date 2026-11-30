# Kurulum dosyaları

Bu klasör Windows ön koşullarının kurulum dosyalarını tutar:

| Dosya | Ne için |
|---|---|
| `python-3.13.x-amd64.exe` | Backend (FastAPI, ALPR modelleri) |
| `node-vXX.x.x-x64.msi` | React arayüzünü derlemek için (Node.js LTS) |
| `vc_redist.x64.exe` | Microsoft Visual C++ Runtime: onnxruntime ve OpenCV'nin Windows'ta çalışması için gerekli |

## Dosyaları indirme
```powershell
powershell -ExecutionPolicy Bypass -File installers\indir.ps1
```
Script her zaman resmi kaynaklardan (python.org, nodejs.org, Microsoft) **güncel sürümü** indirir ve şunları doğrular:
- Python ve VC++ Runtime için dijital imza (Authenticode),
- Node.js için SHA256 özeti.

İndirilen sürümler `surumler.txt` dosyasına yazılır.

`kurulum.cmd` dosyaları bu klasörde bulamazsa bu scripti kendisi çalıştırır.

## İnternetsiz kurulum (saha)
Script ayrıca sahada internet gerektiren her şeyi buraya hazırlar:

| Ne | Nereye | Neden |
|---|---|---|
| NSSM (SHA256 doğrulanır) | `nssm.exe` | Windows servisi; `winget` gerekmez |
| Python paketleri (fastapi, onnxruntime, opencv, hidapi…) | `wheels\` | `pip install --no-index` ile internetsiz kurulum (Python 3.13, 64 bit) |
| ALPR modelleri | `models\` | Kurulumda `data\models`'e kopyalanır, indirilmez |
| Derlenmiş arayüz | `..\frontend\dist` | Sahada Node.js/npm gerekmez |

Sahaya götürülecek zip'leri (ilk kurulum / güncelleme / hafif güncelleme) `deploy\windows\paket-yap.ps1` hazırlar ve bu scripti kendisi çalıştırır. Ayrıntı: `docs\KURULUM.md` → *İnternet olmayan sahaya kurulum ve güncelleme*.

> `install.ps1 -DirectML` seçeneği internetsiz çalışmaz (`onnxruntime-directml` pakete konmadı).

> Kurulum dosyaları büyük (toplam ~80 MB) olduğu için `.gitignore` ile git dışında tutulur. Repoda saklamak isterseniz `.gitignore` dosyasındaki `installers/*.exe` ve `installers/*.msi` satırlarını silin.
