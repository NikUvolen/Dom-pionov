"""Проверка входа в собранной витрине. Внешняя сеть Telegram отключена."""

import asyncio
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.engine import make_url


async def contact(code):
    from backend.app.telegram import handle

    user_id = 9876543210
    base = {
        "chat": {"id": user_id},
        "from": {"id": user_id, "first_name": "Покупатель"},
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True}))
    async with httpx.AsyncClient(transport=transport) as client:
        for msg in (
            {"text": "/start " + code},
            {"contact": {"user_id": user_id, "phone_number": "+79990000881"}},
        ):
            await handle({"message": {**base, **msg}}, client, "test")


def main():
    url = make_url(os.environ["DATABASE_URL"])
    if url.host not in ("127.0.0.1", "localhost") or not (url.database or "").endswith(
        "_demo"
    ):
        raise SystemExit("Требуется локальная учебная база с суффиксом _demo")
    os.environ.update(
        COOKIE_SECURE="false",
        TELEGRAM_BOT_USERNAME="kiosk_test_bot",
        TELEGRAM_POLLING="false",
        TELEGRAM_NOTIFICATIONS="false",
        TELEGRAM_BOT_TOKEN="",
        TELEGRAM_WEBHOOK_SECRET="",
    )
    from backend.app.main import app

    dist = Path("frontend/dist")
    app.mount("/assets", StaticFiles(directory=dist / "assets"))
    app.get("/login")(lambda: FileResponse(dist / "index.html"))
    Path(".runtime/kiosk/shots").mkdir(parents=True, exist_ok=True)
    os.umask(0o077)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            if not server.started:
                raise RuntimeError("Не запущен сервер испытаний")
            with subprocess.Popen(
                ["node", "scripts/telegram-smoke.cjs", str(port)],
                stdout=subprocess.PIPE,
                text=True,
            ) as proc:
                code = proc.stdout.readline().strip()
                if not code:
                    raise RuntimeError("Браузер не получил ссылку для входа")
                asyncio.run(contact(code))
                if proc.wait(timeout=30):
                    raise RuntimeError("Не подтверждён переход в кабинет")
        finally:
            server.should_exit = True
            thread.join(timeout=3)
    print("Вход в кабинет через тестовые события Telegram проверен")


if __name__ == "__main__":
    main()
