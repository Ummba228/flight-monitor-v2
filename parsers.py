import csv
import io
import json
from fetcher import fetch_text

# parsers.py ничего не знает про таймауты и кэш. Он просто получает строку и превращает её в удобные словари.

OPENSKY_URL = "https://opensky-network.org/api/states/all"
AIRPORTS_CSV_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"


def parse_opensky_states(
    lamin: float = 45.0,
    lomin: float = 50.0,
    lamax: float = 55.0,
    lomax: float = 70.0,
) -> dict:
    """
    Парсер №1 (API / JSON): получает самолёты в заданной географической зоне.
    lamin/lamax — широта (юг/север), lomin/lomax — долгота (запад/восток).
    """
    params = {
        "lamin": lamin,
        "lomin": lomin,
        "lamax": lamax,
        "lomax": lomax,
    }
    # Самолёты двигаются быстро, поэтому кэшируем на 60 секунд
    raw_text = fetch_text(OPENSKY_URL, params=params, cache_ttl=60)

    # Защита от неожиданного формата ответа (например, сервер вернул HTML вместо JSON)
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as err:
        raise ValueError(f"OpenSky вернул невалидный JSON: {err}")

    if not isinstance(data, dict) or "time" not in data or "states" not in data:
        raise ValueError("Неожиданный формат ответа OpenSky: нет ключей 'time' или 'states'")

    raw_states = data["states"] or []  # если в зоне 0 самолётов, API может вернуть None
    aircrafts = []

    for row in raw_states:
        # В OpenSky каждый самолёт — это список минимум из 17 элементов
        if not isinstance(row, list) or len(row) < 10:
            continue  # пропускаем битую запись

        aircrafts.append({
            "icao24": row[0],                                 # уникальный код борта
            "callsign": (row[1] or "").strip() or "UNKNOWN",  # позывной рейса
            "origin_country": row[2],                         # страна регистрации
            "longitude": row[5],                              # долгота
            "latitude": row[6],                               # широта
            "baro_altitude": row[7],                          # высота (метры)
            "on_ground": bool(row[8]),                        # на земле ли самолёт
            "velocity": row[9],                               # скорость (м/с)
        })

    return {
        "timestamp": data["time"],
        "count": len(aircrafts),
        "aircrafts": aircrafts,
    }


def parse_airports_csv(country_code: str = "KZ") -> list[dict]:
    """
    Парсер №2 (CSV): скачивает справочник аэропортов OurAirports и фильтрует по стране.
    """
    # Аэропорты почти не меняются — кэшируем на 24 часа (86400 секунд)
    raw_text = fetch_text(AIRPORTS_CSV_URL, cache_ttl=86400)

    # io.StringIO превращает обычную строку в «виртуальный файл», чтобы модуль csv мог её читать построчно
    reader = csv.DictReader(io.StringIO(raw_text))

    required_columns = {"ident", "name", "type", "iso_country", "latitude_deg", "longitude_deg"}
    if not reader.fieldnames or not required_columns.issubset(set(reader.fieldnames)):
        raise ValueError("Неожиданный формат CSV аэропортов: отсутствуют обязательные колонки")

    airports = []
    for row in reader:
        if row["iso_country"] != country_code:
            continue

        airports.append({
            "ident": row["ident"],
            "name": row["name"],
            "type": row["type"],
            "municipality": row["municipality"],
            "country": row["iso_country"],
            "latitude": float(row["latitude_deg"]) if row["latitude_deg"] else None,
            "longitude": float(row["longitude_deg"]) if row["longitude_deg"] else None,
        })

    return airports