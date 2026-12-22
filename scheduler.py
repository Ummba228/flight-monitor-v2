import os
import time
from pathlib import Path

from db import apply_migrations, get_or_create_zone, save_snapshot, save_airports
from parsers import parse_opensky_states, parse_airports_csv
from analysis import run_analysis
from logger import setup_logger
from notifier import load_env_file, send_telegram_message, send_telegram_photo

# Координаты зоны мониторинга (север/центр Казахстана)
ZONE_BOUNDS = (45.0, 50.0, 55.0, 70.0)


def run_cycle(zone_name: str, log) -> None:
    """Один полный цикл: миграции -> сбор -> сохранение -> анализ -> уведомление в Telegram."""
    apply_migrations()
    zone_id = get_or_create_zone(
        name=zone_name,
        lamin=ZONE_BOUNDS[0],
        lomin=ZONE_BOUNDS[1],
        lamax=ZONE_BOUNDS[2],
        lomax=ZONE_BOUNDS[3],
        notes="Автоматический мониторинг по расписанию",
    )

    # 1. Сбор самолётов из OpenSky
    flights = parse_opensky_states(*ZONE_BOUNDS)
    snapshot_id = save_snapshot(zone_id, flights)
    status_line = (
        f"новый снимок #{snapshot_id}"
        if snapshot_id is not None
        else "снимок уже был в БД"
    )

    # 2. Обновление справочника аэропортов (в кэше живёт 24 часа, поэтому быстро)
    airports = parse_airports_csv(country_code="KZ")
    airports_count = save_airports(airports, zone_id, ZONE_BOUNDS)

    # 3. Анализ в pandas и перерисовка 3 графиков в matplotlib
    res = run_analysis()
    s = res["summary"]

    # 4. Формируем текст уведомления и отправляем в Telegram
    message = (
        f"Мониторинг авиарейсов: {zone_name}\n"
        f"Самолётов сейчас: {flights['count']} ({status_line})\n"
        f"Всего снимков в БД: {s['snapshots_count']}\n"
        f"Мин / Среднее / Макс: {s['min_aircrafts']} / {s['mean_aircrafts']} / {s['max_aircrafts']}\n"
        f"Выбросов (IQR): {s['outliers_count']}\n"
        f"Аэропортов KZ в справочнике: {airports_count}"
    )

    log.info(message.replace("\n", " | "))
    send_telegram_message(message)

    # Отправляем главный график динамики
    dynamics_chart = Path("reports/dynamics_and_ma.png")
    send_telegram_photo(dynamics_chart, caption=f"Динамика трафика ({zone_name})")


def main() -> None:
    load_env_file()
    log = setup_logger()
    zone_name = os.getenv("ZONE_NAME", "Kazakhstan-North")
    interval = int(os.getenv("SCHEDULE_INTERVAL_SECONDS", "300"))

    log.info(f"Планировщик запущен. Зона: {zone_name}, интервал: {interval} сек.")
    send_telegram_message(f"Бот мониторинга авиарейсов запущен. Интервал: {interval} сек.")

    # Бесконечный цикл: выполнил работу -> уснул на interval секунд -> снова
    while True:
        try:
            run_cycle(zone_name, log)
        except Exception as err:
            log.error(f"Ошибка цикла мониторинга: {err}")
            send_telegram_message(f"Ошибка в цикле мониторинга: {err}")

        log.info(f"Сон {interval} сек до следующего запуска...")
        time.sleep(interval)


if __name__ == "__main__":
    main()