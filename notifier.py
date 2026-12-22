import os
from pathlib import Path
import requests


def load_env_file(env_path: Path = Path(".env")) -> None:
    """
    Читает переменные из файла .env, если программа запущена локально (вне Docker).
    Внутри Docker эти переменные автоматически подставляются из docker-compose.yml.
    """
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        # Пропускаем пустые строки и комментарии
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        # setdefault не перезаписывает переменную, если она уже задана в Docker
        os.environ.setdefault(key.strip(), value.strip())


def send_telegram_message(text: str, timeout: int = 15) -> bool:
    """Отправляет текстовое сообщение в Telegram через Bot API."""
    load_env_file()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        print("[TG] Не заданы TELEGRAM_BOT_TOKEN или TELEGRAM_CHAT_ID — отправка пропущена.")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        response = requests.post(
            url,
            json={"chat_id": chat_id, "text": text},
            timeout=timeout,
        )
        response.raise_for_status()
        print("[TG] Сообщение отправлено.")
        return True
    except requests.exceptions.RequestException as err:
        print(f"[TG][ERR] Не удалось отправить сообщение: {err}")
        return False


def send_telegram_photo(photo_path: Path, caption: str = "", timeout: int = 20) -> bool:
    """Отправляет график (.png) в Telegram."""
    load_env_file()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id or not photo_path.exists():
        return False

    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    try:
        with photo_path.open("rb") as f:
            response = requests.post(
                url,
                data={"chat_id": chat_id, "caption": caption},
                files={"photo": f},
                timeout=timeout,
            )
        response.raise_for_status()
        print(f"[TG] График {photo_path.name} отправлен.")
        return True
    except requests.exceptions.RequestException as err:
        print(f"[TG][ERR] Не удалось отправить график: {err}")
        return False