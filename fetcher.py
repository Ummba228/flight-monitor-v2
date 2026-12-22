import time
import hashlib
from pathlib import Path
import requests

# fetcher.py ничего не знает про самолёты и аэропорты. Если нужно добавить 3-й источник, его не придётся менять.


# Папка для сохранения кэша на диске
CACHE_DIR = Path("cache")


def _get_cache_path(url: str, params: dict | None) -> Path:
    """Формирует уникальное имя файла кэша из URL и параметров запроса."""
    # Склеиваем URL и параметры в одну строку
    key = f"{url}|{sorted((params or {}).items())}"
    # Превращаем строку в короткий уникальный код (хэш), чтобы не было запрещённых символов в имени файла
    digest = hashlib.md5(key.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.cache"


def fetch_text(
    url: str,
    params: dict | None = None,
    timeout: int = 15,
    retries: int = 3,
    backoff: float = 2.0,
    cache_ttl: int = 300,
) -> str:
    """
    Скачивает текст по URL с кэшированием, обработкой ошибок и повторными попытками.
    - cache_ttl: сколько секунд кэш считается свежим (300 сек = 5 минут).
    - retries: сколько всего попыток сделать при сбое.
    - backoff: пауза перед повтором (будет расти: 2 сек, 4 сек...).
    """
    CACHE_DIR.mkdir(exist_ok=True)  # создаёт папку cache, если её ещё нет
    cache_file = _get_cache_path(url, params)

    # 1. Проверяем кэш: существует ли файл и не устарел ли он
    if cache_file.exists():
        age = time.time() - cache_file.stat().st_mtime  # возраст файла в секундах
        if age < cache_ttl:
            print(f"[CACHE] Читаю из кэша (возраст {int(age)} сек): {url}")
            return cache_file.read_text(encoding="utf-8")

    # 2. Если кэша нет или он старый — идём в интернет с повторными попытками
    last_error = None

    for attempt in range(1, retries + 1):
        try:
            print(f"[NET] Попытка {attempt}/{retries}: {url}")
            response = requests.get(url, params=params, timeout=timeout)
            # Если сервер вернул ошибку (404, 429, 500 и т.д.) — выбрасываем исключение
            response.raise_for_status()

            text = response.text
            # Сохраняем успешный ответ в кэш
            cache_file.write_text(text, encoding="utf-8")
            return text

        except requests.exceptions.Timeout as err:
            # Сервер не ответил вовремя
            print(f"[ERR] Таймаут ({timeout} сек): {err}")
            last_error = err

        except requests.exceptions.ConnectionError as err:
            # Нет интернета, не работает DNS или сервер недоступен
            print(f"[ERR] Ошибка соединения: {err}")
            last_error = err

        except requests.exceptions.HTTPError as err:
            # Сервер ответил, но с кодом ошибки (например, 503 или 429 Too Many Requests)
            print(f"[ERR] HTTP-ошибка: {err}")
            last_error = err

        except requests.exceptions.RequestException as err:
            # Любая другая сетевая ошибка из библиотеки requests
            print(f"[ERR] Сбой запроса: {err}")
            last_error = err

        # Если это была не последняя попытка — ждём перед повтором
        if attempt < retries:
            sleep_time = backoff * attempt
            print(f"[RETRY] Пауза {sleep_time} сек перед следующей попыткой...")
            time.sleep(sleep_time)

    # 3. Если все попытки провалились, пробуем отдать старый кэш (если он есть)
    if cache_file.exists():
        print("[WARN] Сеть недоступна, использую устаревший кэш.")
        return cache_file.read_text(encoding="utf-8")

    # Если и кэша нет — честно останавливаемся с ошибкой
    raise RuntimeError(f"Не удалось получить данные с {url} после {retries} попыток: {last_error}")