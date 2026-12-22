# Покрывает все модули проекта: конфиг, логгер, fetcher, parsers, db, analysis и cli.
import json
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
import requests

import analysis
import cli
import config
import db
import fetcher
import logger
import parsers


# --- Тесты конфигурации и логирования ---

def test_load_config_valid(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps({
        "opensky_url": "https://example.com/api",
        "airports_csv_url": "https://example.com/airports.csv",
        "db_path": "data/test.db",
        "cache_dir": "cache",
        "reports_dir": "reports",
        "log_file": "logs/test.log",
    }), encoding="utf-8")

    cfg = config.load_config(cfg_file)
    assert cfg.opensky_url == "https://example.com/api"
    assert cfg.http_timeout == 15
    assert cfg.rolling_window == 3


def test_load_config_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        config.load_config(tmp_path / "nope.json")


def test_setup_logger_writes_file(tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "app.log"
    log = logger.setup_logger(name="test_logger_unique", log_file=log_path, level="INFO")
    log.info("Тестовое сообщение")
    assert log_path.exists()
    assert "Тестовое сообщение" in log_path.read_text(encoding="utf-8")


# --- Тесты fetcher.py (кэш, ошибки, retry) ---

def test_fetch_text_saves_and_uses_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetcher, "CACHE_DIR", tmp_path)
    fake_resp = MagicMock(text='{"ok": true}')
    fake_resp.raise_for_status.return_value = None
    mock_get = MagicMock(return_value=fake_resp)
    monkeypatch.setattr(fetcher.requests, "get", mock_get)

    first = fetcher.fetch_text("https://example.com/data", cache_ttl=300)
    second = fetcher.fetch_text("https://example.com/data", cache_ttl=300)

    assert first == '{"ok": true}'
    assert second == '{"ok": true}'
    assert mock_get.call_count == 1  # второй раз взят из кэша


def test_fetch_text_retries_then_succeeds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetcher, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(fetcher.time, "sleep", lambda _: None)

    fake_resp = MagicMock(text="ok")
    fake_resp.raise_for_status.return_value = None
    mock_get = MagicMock(side_effect=[requests.exceptions.Timeout("timeout"), fake_resp])
    monkeypatch.setattr(fetcher.requests, "get", mock_get)

    result = fetcher.fetch_text("https://example.com/retry", retries=2, cache_ttl=0)
    assert result == "ok"
    assert mock_get.call_count == 2


def test_fetch_text_all_retries_fail(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetcher, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(fetcher.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        fetcher.requests,
        "get",
        MagicMock(side_effect=requests.exceptions.ConnectionError("no net")),
    )

    with pytest.raises(RuntimeError):
        fetcher.fetch_text("https://example.com/fail", retries=2, cache_ttl=0)


# --- Тесты parsers.py ---

def test_parse_opensky_states_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "time": 1700000000,
        "states": [
            ["abc123", "AFL101  ", "Russia", 0, 0, 60.5, 51.1, 10000.0, False, 230.0]
        ],
    }
    monkeypatch.setattr(parsers, "fetch_text", lambda *args, **kwargs: json.dumps(payload))

    res = parsers.parse_opensky_states()
    assert res["timestamp"] == 1700000000
    assert res["count"] == 1
    assert res["aircrafts"][0]["callsign"] == "AFL101"


def test_parse_opensky_states_bad_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parsers, "fetch_text", lambda *args, **kwargs: "not-json")
    with pytest.raises(ValueError):
        parsers.parse_opensky_states()


def test_parse_opensky_states_missing_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parsers, "fetch_text", lambda *args, **kwargs: '{"foo": "bar"}')
    with pytest.raises(ValueError):
        parsers.parse_opensky_states()


def test_parse_airports_csv_filters_country(monkeypatch: pytest.MonkeyPatch) -> None:
    csv_text = (
        "ident,name,type,municipality,iso_country,latitude_deg,longitude_deg\n"
        "UACC,Nursultan,large_airport,Astana,KZ,51.0222,71.4669\n"
        "UUEE,Sheremetyevo,large_airport,Moscow,RU,55.9726,37.4146\n"
    )
    monkeypatch.setattr(parsers, "fetch_text", lambda *args, **kwargs: csv_text)

    kz = parsers.parse_airports_csv(country_code="KZ")
    assert len(kz) == 1
    assert kz[0]["ident"] == "UACC"


def test_parse_airports_csv_bad_columns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parsers, "fetch_text", lambda *args, **kwargs: "a,b,c\n1,2,3\n")
    with pytest.raises(ValueError):
        parsers.parse_airports_csv()


# --- Тесты db.py (временная SQLite БД + миграции) ---

def _migrations_dir() -> Path:
    return Path("migrations")


def test_db_migrations_are_idempotent(tmp_path: Path) -> None:
    test_db = tmp_path / "flights.db"
    first = db.apply_migrations(test_db, _migrations_dir())
    second = db.apply_migrations(test_db, _migrations_dir())
    assert len(first) >= 2
    assert second == []


def test_db_save_zone_snapshot_and_airports(tmp_path: Path) -> None:
    test_db = tmp_path / "flights.db"
    db.apply_migrations(test_db, _migrations_dir())

    zone_id = db.get_or_create_zone("KZ-Test", 45.0, 50.0, 55.0, 75.0, "note", db_path=test_db)
    assert zone_id == db.get_or_create_zone("KZ-Test", 45.0, 50.0, 55.0, 75.0, db_path=test_db)

    snap = {
        "timestamp": 1700000100,
        "count": 1,
        "aircrafts": [{
            "icao24": "aaa111", "callsign": "KZR1", "origin_country": "Kazakhstan",
            "latitude": 51.0, "longitude": 71.0, "baro_altitude": 9000.0,
            "on_ground": False, "velocity": 220.0,
        }],
    }
    snap_id = db.save_snapshot(zone_id, snap, db_path=test_db)
    assert snap_id is not None
    # Повторное сохранение того же снимка пропускается
    assert db.save_snapshot(zone_id, snap, db_path=test_db) is None

    airports = [{
        "ident": "UACC", "name": "Astana", "type": "large_airport",
        "municipality": "Astana", "country": "KZ", "latitude": 51.02, "longitude": 71.46,
    }]
    assert db.save_airports(airports, zone_id, (45.0, 50.0, 55.0, 75.0), db_path=test_db) == 1

    summary = db.get_db_summary(test_db)
    assert summary == {"zones": 1, "snapshots": 1, "aircraft_states": 1, "airports": 1}


# --- Тесты analysis.py ---

def test_analyze_snapshots_detects_outlier() -> None:
    df = pd.DataFrame({
        "id": [1, 2, 3, 4, 5, 6],
        "zone_name": ["KZ"] * 6,
        "timestamp": [100, 200, 300, 400, 500, 600],
        "aircraft_count": [10, 11, 10, 12, 11, 100],
    })
    df["dt"] = pd.to_datetime(df["timestamp"], unit="s")

    res = analysis.analyze_snapshots(df, window=3)
    assert res["summary"]["outliers_count"] == 1
    assert "rolling_mean" in res["df"].columns


def test_run_analysis_creates_3_charts(tmp_path: Path) -> None:
    test_db = tmp_path / "flights.db"
    db.apply_migrations(test_db, _migrations_dir())
    zone_id = db.get_or_create_zone("KZ", 45.0, 50.0, 55.0, 75.0, db_path=test_db)
    for i, cnt in enumerate([10, 12, 15]):
        db.save_snapshot(zone_id, {
            "timestamp": 1700000000 + i * 60,
            "count": cnt,
            "aircrafts": [{
                "icao24": f"id{i}", "callsign": "KZR1", "origin_country": "Kazakhstan",
                "latitude": 51.0, "longitude": 71.0, "baro_altitude": 8000.0 + i * 500,
                "on_ground": False, "velocity": 210.0,
            }],
        }, db_path=test_db)

    res = analysis.run_analysis(db_path=test_db, reports_dir=tmp_path / "reports")
    assert len(res["charts"]) == 3
    for chart in res["charts"]:
        assert chart.exists()


# --- Тесты cli.py ---

def test_cli_build_parser_commands() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["add-zone", "--name", "Z1", "--lamin", "1", "--lomin", "2", "--lamax", "3", "--lomax", "4"])
    assert args.command == "add-zone"
    assert args.name == "Z1"