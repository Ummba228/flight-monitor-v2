import sqlite3
from pathlib import Path

DB_PATH = Path("data/flights.db")
MIGRATIONS_DIR = Path("migrations")


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Открывает соединение с SQLite и включает проверку внешних ключей."""
    db_path.parent.mkdir(parents=True, exist_ok=True)  # создаём папку data/, если её нет
    conn = sqlite3.connect(db_path)
    # В SQLite проверка FOREIGN KEY по умолчанию выключена — включаем вручную!
    conn.execute("PRAGMA foreign_keys = ON;")
    # Чтобы строки возвращались почти как словари (row["name"] вместо row[1])
    conn.row_factory = sqlite3.Row
    return conn


def apply_migrations(db_path: Path = DB_PATH, migrations_dir: Path = MIGRATIONS_DIR) -> list[str]:
    """
    Применяет все новые .sql-файлы из папки migrations/ по порядку имён.
    Возвращает список миграций, которые были применены в этот раз.
    """
    applied_now = []

    with get_connection(db_path) as conn:
        # Служебная таблица, где база помнит, какие миграции уже выполнены
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                filename TEXT PRIMARY KEY,
                applied_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        # Получаем множество уже применённых файлов
        rows = conn.execute("SELECT filename FROM schema_migrations").fetchall()
        already_applied = {row["filename"] for row in rows}

        # Читаем все .sql файлы по алфавиту: 001_..., 002_...
        sql_files = sorted(migrations_dir.glob("*.sql"))

        for sql_file in sql_files:
            if sql_file.name in already_applied:
                continue  # уже применяли — пропускаем

            sql_script = sql_file.read_text(encoding="utf-8")
            print(f"[DB] Применяю миграцию: {sql_file.name}")

            # executescript выполняет сразу несколько SQL-команд из файла
            conn.executescript(sql_script)
            # Записываем в журнал миграций
            conn.execute(
                "INSERT INTO schema_migrations (filename) VALUES (?)",
                (sql_file.name,),
            )
            applied_now.append(sql_file.name)

    return applied_now


def get_or_create_zone(
    name: str,
    lamin: float,
    lomin: float,
    lamax: float,
    lomax: float,
    notes: str = "",
    db_path: Path = DB_PATH,
) -> int:
    """Возвращает id зоны; если её ещё нет в таблице — создаёт."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT id FROM zones WHERE name = ?", (name,)).fetchone()
        if row:
            return int(row["id"])

        cursor = conn.execute(
            """
            INSERT INTO zones (name, lamin, lomin, lamax, lomax, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (name, lamin, lomin, lamax, lomax, notes),
        )
        return int(cursor.lastrowid)


def save_snapshot(zone_id: int, snapshot: dict, db_path: Path = DB_PATH) -> int | None:
    """
    Сохраняет снимок OpenSky и все самолёты из него.
    Если снимок с таким же (zone_id, timestamp) уже есть — ничего не дублирует.
    """
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM snapshots WHERE zone_id = ? AND timestamp = ?",
            (zone_id, snapshot["timestamp"]),
        ).fetchone()
        if existing:
            return None  # такой снимок уже сохранён

        cursor = conn.execute(
            """
            INSERT INTO snapshots (zone_id, timestamp, aircraft_count)
            VALUES (?, ?, ?)
            """,
            (zone_id, snapshot["timestamp"], snapshot["count"]),
        )
        snapshot_id = int(cursor.lastrowid)

        # Готовим строки для массовой вставки самолётов
        aircraft_rows = [
            (
                snapshot_id,
                plane["icao24"],
                plane["callsign"],
                plane["origin_country"],
                plane["latitude"],
                plane["longitude"],
                plane["baro_altitude"],
                int(plane["on_ground"]),  # bool -> 0 или 1
                plane["velocity"],
            )
            for plane in snapshot["aircrafts"]
        ]

        # executemany вставляет сразу весь список — намного быстрее цикла INSERT
        conn.executemany(
            """
            INSERT INTO aircraft_states (
                snapshot_id, icao24, callsign, origin_country,
                latitude, longitude, baro_altitude, on_ground, velocity
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            aircraft_rows,
        )
        return snapshot_id


def save_airports(
    airports: list[dict],
    zone_id: int,
    bounds: tuple[float, float, float, float],
    db_path: Path = DB_PATH,
) -> int:
    """Сохраняет или обновляет аэропорты. Если аэропорт внутри координат зоны — привязывает zone_id."""
    lamin, lomin, lamax, lomax = bounds
    rows = []

    for ap in airports:
        lat, lon = ap["latitude"], ap["longitude"]
        in_zone = (
            lat is not None
            and lon is not None
            and lamin <= lat <= lamax
            and lomin <= lon <= lomax
        )
        rows.append(
            (
                ap["ident"],
                zone_id if in_zone else None,
                ap["name"],
                ap["type"],
                ap["municipality"],
                ap["country"],
                lat,
                lon,
            )
        )

    with get_connection(db_path) as conn:
        # INSERT OR REPLACE обновляет строку, если аэропорт с таким ident уже существует
        conn.executemany(
            """
            INSERT OR REPLACE INTO airports (
                ident, zone_id, name, type, municipality, country, latitude, longitude
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
    return len(rows)


def get_db_summary(db_path: Path = DB_PATH) -> dict:
    """Возвращает количество записей в каждой таблице (для проверки)."""
    with get_connection(db_path) as conn:
        return {
            "zones": conn.execute("SELECT COUNT(*) FROM zones").fetchone()[0],
            "snapshots": conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0],
            "aircraft_states": conn.execute("SELECT COUNT(*) FROM aircraft_states").fetchone()[0],
            "airports": conn.execute("SELECT COUNT(*) FROM airports").fetchone()[0],
        }