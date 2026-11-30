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

`kurulum.cmd` dosyaları bu klasörde bulamazsa bu scripti kendisi çalıştırır. **İnternet olmayan bir bilgisayara** kurulum yapacaksanız, scripti önce internetli bir bilgisayarda çalıştırın, sonra proje klasörünü kopyalayın.

> Kurulum dosyaları büyük (toplam ~80 MB) olduğu için `.gitignore` ile git dışında tutulur. Repoda saklamak isterseniz `.gitignore` dosyasındaki `installers/*.exe` ve `installers/*.msi` satırlarını silin.
