-- Таблица 1: географические зоны мониторинга
CREATE TABLE IF NOT EXISTS zones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,   -- уникальное имя, например 'Kazakhstan'
    lamin REAL NOT NULL,         -- южная граница (широта)
    lomin REAL NOT NULL,         -- западная граница (долгота)
    lamax REAL NOT NULL,         -- северная граница (широта)
    lomax REAL NOT NULL          -- восточная граница (долгота)
);

-- Таблица 2: снимки состояния неба (один запуск сбора OpenSky = одна строка)
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    zone_id INTEGER NOT NULL,
    timestamp INTEGER NOT NULL,       -- время снимка (Unix timestamp)
    aircraft_count INTEGER NOT NULL,  -- сколько самолётов было в зоне
    UNIQUE (zone_id, timestamp),      -- защита от дублей одного и того же снимка
    FOREIGN KEY (zone_id) REFERENCES zones (id) ON DELETE CASCADE
);

-- Таблица 3: конкретные самолёты внутри снимка
CREATE TABLE IF NOT EXISTS aircraft_states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    snapshot_id INTEGER NOT NULL,
    icao24 TEXT NOT NULL,             -- уникальный код борта
    callsign TEXT,                    -- позывной рейса
    origin_country TEXT,              -- страна регистрации
    latitude REAL,
    longitude REAL,
    baro_altitude REAL,               -- высота в метрах
    on_ground INTEGER NOT NULL,       -- 0 = в воздухе, 1 = на земле (в SQLite нет типа bool)
    velocity REAL,                    -- скорость в м/с
    FOREIGN KEY (snapshot_id) REFERENCES snapshots (id) ON DELETE CASCADE
);

-- Таблица 4: справочник аэропортов из OurAirports CSV
CREATE TABLE IF NOT EXISTS airports (
    ident TEXT PRIMARY KEY,           -- код аэропорта (например, UACC)
    zone_id INTEGER,                  -- к какой зоне относится (может быть NULL)
    name TEXT NOT NULL,
    type TEXT,
    municipality TEXT,
    country TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    FOREIGN KEY (zone_id) REFERENCES zones (id) ON DELETE SET NULL
);