import os

import uvicorn


def main() -> None:
    host = os.getenv("TRADINGAGENTS_WEB_HOST", "127.0.0.1")
    port = int(os.getenv("TRADINGAGENTS_WEB_PORT", "8000"))
    reload = os.getenv("TRADINGAGENTS_WEB_RELOAD", "0").strip() in ("1", "true", "yes", "on")
    uvicorn.run("tradingagents.webapp.app:app", host=host, port=port, reload=reload)


if __name__ == "__main__":
    main()
