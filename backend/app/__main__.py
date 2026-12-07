import argparse
import socket
import threading
import time
import webbrowser

import uvicorn

from .core.config import load_settings
from .main import create_app


def urls(host: str, port: int) -> list[str]:
    """Tarayıcıda açılabilen adresler: 0.0.0.0 tıklanmaz, yerine localhost + ağdaki IP'ler."""
    if host not in ("0.0.0.0", "::", ""):
        return [f"http://{host}:{port}/"]
    try:
        ips = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        ips = []
    return [f"http://localhost:{port}/"] + [f"http://{ip}:{port}/" for ip in ips
                                         if not ip.startswith(("127.", "169.254."))]   # 169.254: kablo takılı değil


def _announce(port: int, links: list[str], browser: bool) -> None:
    for _ in range(600):   # ALPR modelleri yüklenene kadar bekle
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            break
        except OSError:
            time.sleep(0.5)
    else:
        return
    print("\nArayüz hazır:\n" + "\n".join(f"  {u}" for u in links) + "\nDurdurmak: Ctrl+C\n", flush=True)
    if browser:
        webbrowser.open(links[0])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser", action="store_true", help="hazır olunca tarayıcıyı aç")
    a = ap.parse_args()
    settings = load_settings()
    app = create_app(settings)
    port = settings.http.port
    threading.Thread(target=_announce, args=(port, urls(settings.http.host, port), a.browser),
                     daemon=True).start()
    uvicorn.run(app, host=settings.http.host, port=port, log_config=None,
                ws_ping_interval=None,
                timeout_graceful_shutdown=3)   # açık canlı görüntü akışları servis durdurmayı bekletmesin


if __name__ == "__main__":
    main()
