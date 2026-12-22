# Flight Monitor v2 (Сервис мониторинга авиарейсов)

Учебный проект по теме **«Авиарейсы» (вариант 12)**:
- **API:** [OpenSky Network](https://opensky-network.org/data/api) — координаты самолётов в реальном времени.
- **CSV:** [OurAirports](https://davidmegginson.github.io/ourairports-data/airports.csv) — справочник аэропортов.
- **Анализ:** число самолётов в зоне, загруженность, динамика, скользящее среднее и выбросы (IQR).

## Установка

1. Клонируй репозиторий и перейди в папку:
   ```powershell
   git clone https://github.com/Ummba228/flight-monitor-v2.git
   cd flight-monitor-v2
   ```
2. Создай и активируй виртуальное окружение (Windows PowerShell):
   ```powershell
   python -m venv venv
   .\venv\Scripts\activate
   ```
3. Установи зависимости:
   ```powershell
   pip install -r requirements.txt
   ```

## Быстрый старт и примеры команд (CLI)

Все операции выполняются через `cli.py` (на базе `argparse`):

```powershell
# Справка по всем командам
python cli.py --help

# 1. Инициализация БД и применение миграций
python cli.py init

# 2. Добавление новой зоны мониторинга
python cli.py add-zone --name Kazakhstan-North --lamin 45.0 --lomin 50.0 --lamax 55.0 --lomax 70.0 --notes "Север и центр KZ"

# 3. Просмотр списка зон и статистики таблиц
python cli.py list-zones

# 4. Сбор данных OpenSky и аэропортов OurAirports
python cli.py collect --zone Kazakhstan-North --country KZ

# Быстрый сбор только самолётов (без повторной проверки CSV)
python cli.py collect --zone Kazakhstan-North --skip-airports

# 5. Анализ данных (pandas) и построение 3 графиков (matplotlib)
python cli.py report

# 6. Экспорт снимков в CSV-файл
python cli.py export --out exports/snapshots.csv
```

Сгенерированные графики сохраняются в папку `reports/`:
- `dynamics_and_ma.png` — динамика числа самолётов, скользящее среднее и выбросы.
- `top_countries.png` — топ-10 стран регистрации самолётов в зоне.
- `altitude_distribution.png` — распределение высот полёта самолётов в воздухе.

## Запуск тестов и проверка покрытия

```powershell
python -m pytest --cov=config --cov=logger --cov=fetcher --cov=parsers --cov=db --cov=analysis --cov=cli --cov-report=term-missing
```

В проекте 16 автоматических тестов (`tests/test_project.py`) с покрытием кода выше 70%.

## Архитектура проекта

```mermaid
flowchart TD
    User["Пользователь (терминал)"] --> CLI["cli.py (argparse: 6 команд)"]
    Config["config.json + config.py"] --> CLI
    Logger["logger.py (консоль + logs/app.log)"] --> CLI

    CLI --> Parsers["parsers.py (OpenSky JSON + OurAirports CSV)"]
    Parsers --> Fetcher["fetcher.py (таймауты, retry, ошибки, кэш)"]
    Fetcher --> OpenSky["OpenSky Network API"]
    Fetcher --> OurAirports["OurAirports CSV"]

    CLI --> DB["db.py (SQLite + миграции)"]
    Migrations["migrations/*.sql"] --> DB
    DB --> SQLite[("data/flights.db: 4 таблицы")]

    CLI --> Analysis["analysis.py (pandas + matplotlib)"]
    SQLite --> Analysis
    Analysis --> Reports["reports/*.png (3 графика)"]
    CLI --> Export["exports/snapshots.csv"]
```

## Структура файлов

```text
flight-monitor-v2/
├── config.json          # Настройки URL, путей, таймаутов, кэша
├── config.py            # Типизированный загрузчик конфигурации
├── logger.py            # Настройка логирования в консоль и файл
├── fetcher.py           # HTTP-клиент: обработка ошибок, retry, кэширование
├── parsers.py           # Парсеры OpenSky (JSON) и OurAirports (CSV)
├── db.py                # Работа с SQLite и запуск миграций
├── analysis.py          # Расчёт метрик pandas и 3 графика matplotlib
├── cli.py               # Командный интерфейс (6 команд)
├── main.py              # Базовый сценарий сбора данных
├── migrations/          # SQL-миграции схемы БД
│   ├── 001_initial.sql
│   └── 002_add_notes_and_indexes.sql
├── tests/
│   └── test_project.py  # 16 тестов pytest
├── requirements.txt     # Зависимости проекта
└── README.md            # Документация
```

## База данных (4 связанные таблицы)

```mermaid
erDiagram
    zones ||--o{ snapshots : "has"
    snapshots ||--o{ aircraft_states : "contains"
    zones ||--o{ airports : "includes"

    zones {
        INTEGER id PK
        TEXT name UK
        REAL lamin
        REAL lomin
        REAL lamax
        REAL lomax
        TEXT notes
    }

    snapshots {
        INTEGER id PK
        INTEGER zone_id FK
        INTEGER timestamp
        INTEGER aircraft_count
    }

    aircraft_states {
        INTEGER id PK
        INTEGER snapshot_id FK
        TEXT icao24
        TEXT callsign
        TEXT origin_country
        REAL latitude
        REAL longitude
        REAL baro_altitude
        INTEGER on_ground
        REAL velocity
    }

    airports {
        TEXT ident PK
        INTEGER zone_id FK
        TEXT name
        TEXT type
        TEXT municipality
        TEXT country
        REAL latitude
        REAL longitude
    }
```