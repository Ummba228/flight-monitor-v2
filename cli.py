import argparse
import csv
from pathlib import Path

from db import (
    apply_migrations,
    get_connection,
    get_or_create_zone,
    get_db_summary,
    save_snapshot,
    save_airports,
)
from parsers import parse_opensky_states, parse_airports_csv
from analysis import run_analysis


def cmd_init(args: argparse.Namespace) -> None:
    """Команда 1: применяет миграции БД."""
    applied = apply_migrations()
    if applied:
        print(f"[OK] Применены миграции: {', '.join(applied)}")
    else:
        print("[OK] База данных актуальна, новых миграций нет.")


def cmd_add_zone(args: argparse.Namespace) -> None:
    """Команда 2: добавляет новую зону мониторинга в таблицу zones."""
    apply_migrations()
    zone_id = get_or_create_zone(
        name=args.name,
        lamin=args.lamin,
        lomin=args.lomin,
        lamax=args.lamax,
        lomax=args.lomax,
        notes=args.notes,
    )
    print(f"[OK] Зона '{args.name}' готова (id={zone_id}).")


def cmd_list_zones(args: argparse.Namespace) -> None:
    """Команда 3: выводит все зоны из БД и число записей в таблицах."""
    apply_migrations()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, name, lamin, lomin, lamax, lomax, notes FROM zones ORDER BY id"
        ).fetchall()

    if not rows:
        print("Зон пока нет. Добавь первую через: python cli.py add-zone ...")
        return

    print("=== Зоны мониторинга ===")
    for r in rows:
        print(
            f"  [{r['id']}] {r['name']}: "
            f"lat [{r['lamin']}..{r['lamax']}], lon [{r['lomin']}..{r['lomax']}]"
            f"{' | ' + r['notes'] if r['notes'] else ''}"
        )

    print("\n=== Статистика БД ===")
    for table, count in get_db_summary().items():
        print(f"  {table}: {count}")


def cmd_collect(args: argparse.Namespace) -> None:
    """Команда 4: собирает данные OpenSky (и опционально аэропорты) для зоны."""
    apply_migrations()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, name, lamin, lomin, lamax, lomax FROM zones WHERE name = ?",
            (args.zone,),
        ).fetchone()

    if not row:
        print(f"[ERR] Зона '{args.zone}' не найдена. Сначала добавь её через add-zone.")
        return

    bounds = (row["lamin"], row["lomin"], row["lamax"], row["lomax"])

    # Сбор самолётов из OpenSky API
    flights = parse_opensky_states(*bounds)
    snapshot_id = save_snapshot(row["id"], flights)
    if snapshot_id is None:
        print(f"[SKIP] Снимок {flights['timestamp']} для '{row['name']}' уже есть в базе.")
    else:
        print(f"[OK] Сохранён снимок #{snapshot_id} для '{row['name']}': {flights['count']} самолётов.")

    # Сбор аэропортов (если не передан флаг --skip-airports)
    if not args.skip_airports:
        airports = parse_airports_csv(country_code=args.country)
        count = save_airports(airports, row["id"], bounds)
        print(f"[OK] Обновлено аэропортов ({args.country}): {count}.")


def cmd_report(args: argparse.Namespace) -> None:
    """Команда 5: запускает анализ pandas и сохраняет 3 графика в reports/."""
    apply_migrations()
    res = run_analysis()

    print("=== Отчёт по данным (pandas) ===")
    for k, v in res["summary"].items():
        print(f"  {k}: {v}")
    print(f"  Норма IQR: {res['bounds'][0]:.2f} .. {res['bounds'][1]:.2f}")

    print("\n=== Построенные графики ===")
    for path in res["charts"]:
        print(f"  - {path}")


def cmd_export(args: argparse.Namespace) -> None:
    """Команда 6: экспортирует таблицу снимков snapshots в CSV-файл."""
    apply_migrations()
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT s.id, z.name AS zone_name, s.timestamp, s.aircraft_count
            FROM snapshots s
            JOIN zones z ON z.id = s.zone_id
            ORDER BY s.timestamp ASC
            """
        ).fetchall()

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "zone_name", "timestamp", "aircraft_count"])
        for r in rows:
            writer.writerow([r["id"], r["zone_name"], r["timestamp"], r["aircraft_count"]])

    print(f"[OK] Экспортировано {len(rows)} строк в {out_path}")


def build_parser() -> argparse.ArgumentParser:
    """Создаёт главный парсер аргументов и регистрирует все 6 подкоманд."""
    parser = argparse.ArgumentParser(
        prog="flight-monitor",
        description="CLI для сервиса мониторинга авиарейсов (OpenSky + OurAirports)",
    )
    # dest="command" сохраняет имя выбранной команды, required=True не даёт запустить без неё
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. init
    p_init = subparsers.add_parser("init", help="Применить миграции и инициализировать БД")
    p_init.set_defaults(func=cmd_init)

    # 2. add-zone
    p_add = subparsers.add_parser("add-zone", help="Добавить зону мониторинга")
    p_add.add_argument("--name", required=True, help="Название зоны (например, Kazakhstan-North)")
    p_add.add_argument("--lamin", type=float, required=True, help="Южная широта")
    p_add.add_argument("--lomin", type=float, required=True, help="Западная долгота")
    p_add.add_argument("--lamax", type=float, required=True, help="Северная широта")
    p_add.add_argument("--lomax", type=float, required=True, help="Восточная долгота")
    p_add.add_argument("--notes", default="", help="Необязательная заметка")
    p_add.set_defaults(func=cmd_add_zone)

    # 3. list-zones
    p_list = subparsers.add_parser("list-zones", help="Показать зоны и статистику БД")
    p_list.set_defaults(func=cmd_list_zones)

    # 4. collect
    p_collect = subparsers.add_parser("collect", help="Собрать данные OpenSky и аэропорты")
    p_collect.add_argument("--zone", required=True, help="Имя зоны из базы")
    p_collect.add_argument("--country", default="KZ", help="Код страны для аэропортов (по умолчанию KZ)")
    p_collect.add_argument(
        "--skip-airports",
        action="store_true",
        help="Не обновлять справочник аэропортов (быстрее)",
    )
    p_collect.set_defaults(func=cmd_collect)

    # 5. report
    p_report = subparsers.add_parser("report", help="Построить отчёт pandas и 3 графика")
    p_report.set_defaults(func=cmd_report)

    # 6. export
    p_export = subparsers.add_parser("export", help="Экспортировать снимки в CSV")
    p_export.add_argument("--out", default="exports/snapshots.csv", help="Путь к выходному CSV")
    p_export.set_defaults(func=cmd_export)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    # Вызываем функцию, привязанную к выбранной подкоманде через set_defaults(func=...)
    try:
        args.func(args)
    except Exception as err:
        print(f"[ERR] {err}")


if __name__ == "__main__":
    main()