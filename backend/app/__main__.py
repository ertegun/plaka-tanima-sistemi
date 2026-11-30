import uvicorn

from .core.config import load_settings
from .main import create_app


def main() -> None:
    settings = load_settings()
    app = create_app(settings)
    uvicorn.run(app, host=settings.http.host, port=settings.http.port, log_config=None,
                ws_ping_interval=None)


if __name__ == "__main__":
    main()
