from parsers import parse_opensky_states, parse_airports_csv
from db import (
    apply_migrations,
    get_or_create_zone,
    save_snapshot,
    save_airports,
    get_db_summary,
)

# Параметры отслеживаемой зоны (север/центр Казахстана)
ZONE_NAME = "Kazakhstan-North"
ZONE_BOUNDS = (45.0, 50.0, 55.0, 70.0)  # lamin, lomin, lamax, lomax


def main():
    # 1. Применяем новые миграции БД (при первом запуске создадутся все таблицы)
    applied = apply_migrations()
    print(f"[DB] Применено новых миграций: {applied or 'нет'}")

    # 2. Получаем или создаём зону в таблице zones
    lamin, lomin, lamax, lomax = ZONE_BOUNDS
    zone_id = get_or_create_zone(
        name=ZONE_NAME,
        lamin=lamin,
        lomin=lomin,
        lamax=lamax,
        lomax=lomax,
        notes="Основная зона мониторинга авиарейсов",
    )

    # 3. Собираем и сохраняем снимок OpenSky
    try:
        flights = parse_opensky_states(*ZONE_BOUNDS)
        snapshot_id = save_snapshot(zone_id, flights)
        if snapshot_id is None:
            print(f"[DB] Снимок {flights['timestamp']} уже есть в базе (пропущен).")
        else:
            print(f"[DB] Сохранён снимок #{snapshot_id}: {flights['count']} самолётов.")
    except Exception as err:
        print(f"[ERR] OpenSky: {err}")

    # 4. Собираем и сохраняем аэропорты OurAirports
    try:
        airports = parse_airports_csv(country_code="KZ")
        saved_count = save_airports(airports, zone_id, ZONE_BOUNDS)
        print(f"[DB] Сохранено/обновлено аэропортов KZ: {saved_count}")
    except Exception as err:
        print(f"[ERR] OurAirports: {err}")

    # 5. Выводим статистику по таблицам
    print("\n=== Статистика БД ===")
    for table, count in get_db_summary().items():
        print(f"  {table}: {count} строк")


if __name__ == "__main__":
    main()