from parsers import parse_opensky_states, parse_airports_csv


def main():
    print("=== Проверка парсера OpenSky (API) ===")
    try:
        flights = parse_opensky_states()
        print(f"Время снимка (Unix): {flights['timestamp']}")
        print(f"Самолётов в зоне: {flights['count']}")
        for plane in flights["aircrafts"][:5]:  # выводим первые 5 для примера
            print(f"  - {plane['callsign']} ({plane['origin_country']}), высота: {plane['baro_altitude']} м")
    except Exception as err:
        print(f"Ошибка OpenSky: {err}")

    print("\n=== Проверка парсера OurAirports (CSV) ===")
    try:
        airports = parse_airports_csv(country_code="KZ")
        print(f"Найдено аэропортов KZ: {len(airports)}")
        for ap in airports[:5]:
            print(f"  - {ap['ident']}: {ap['name']} ({ap['type']})")
    except Exception as err:
        print(f"Ошибка OurAirports: {err}")


if __name__ == "__main__":
    main()