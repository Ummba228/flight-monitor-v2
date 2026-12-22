import json
from dataclasses import dataclass
from pathlib import Path

# Путь к файлу настроек по умолчанию
DEFAULT_CONFIG_PATH = Path("config.json")


# @dataclass автоматически создаёт конструктор __init__ для удобного хранения полей
# frozen=True запрещает случайно менять настройки во время работы программы
@dataclass(frozen=True)
class AppConfig:
    """Типизированная модель настроек приложения (каждое поле с типом данных)."""
    opensky_url: str         # ссылка на API OpenSky
    airports_csv_url: str    # ссылка на CSV со списком аэропортов
    db_path: Path            # путь к файлу базы данных SQLite
    cache_dir: Path          # папка для кэша ответов
    reports_dir: Path        # папка для графиков matplotlib
    log_file: Path           # путь к файлу логов
    log_level: str           # уровень логирования (INFO, ERROR и т.д.)
    http_timeout: int        # макс. время ожидания ответа сервера (сек)
    http_retries: int        # число попыток при сбое сети
    http_backoff: float      # базовая пауза между повторами (сек)
    cache_ttl_flights: int   # время жизни кэша самолётов (сек)
    cache_ttl_airports: int  # время жизни кэша аэропортов (сек)
    rolling_window: int      # окно для скользящего среднего в pandas


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> AppConfig:
    """Читает config.json, проверяет и возвращает объект AppConfig."""
    # Если файла нет — сразу останавливаемся с понятной ошибкой
    if not path.exists():
        raise FileNotFoundError(f"Файл конфигурации не найден: {path}")

    # Читаем текст из файла и превращаем JSON в обычный словарь Python
    raw: dict = json.loads(path.read_text(encoding="utf-8"))

    # Собираем объект AppConfig, явно приводя каждое значение к нужному типу
    return AppConfig(
        # Обязательные поля: если их нет в config.json, Python выдаст KeyError
        opensky_url=str(raw["opensky_url"]),
        airports_csv_url=str(raw["airports_csv_url"]),
        db_path=Path(raw["db_path"]),        # строку превращаем в объект пути Path
        cache_dir=Path(raw["cache_dir"]),
        reports_dir=Path(raw["reports_dir"]),
        log_file=Path(raw["log_file"]),

        # Необязательные поля: .get("ключ", запасное_значение) подставит дефолт, если поля нет
        log_level=str(raw.get("log_level", "INFO")).upper(),
        http_timeout=int(raw.get("http_timeout", 15)),
        http_retries=int(raw.get("http_retries", 3)),
        http_backoff=float(raw.get("http_backoff", 2.0)),
        cache_ttl_flights=int(raw.get("cache_ttl_flights", 60)),
        cache_ttl_airports=int(raw.get("cache_ttl_airports", 86400)),
        rolling_window=int(raw.get("rolling_window", 3)),
    )