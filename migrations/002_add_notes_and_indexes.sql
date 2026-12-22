-- Добавляем необязательное поле описания зоны
ALTER TABLE zones ADD COLUMN notes TEXT DEFAULT '';

-- Индексы для быстрого поиска (пригодятся в Задании 3 при анализе в pandas)
CREATE INDEX IF NOT EXISTS idx_snapshots_zone_time
    ON snapshots (zone_id, timestamp);

CREATE INDEX IF NOT EXISTS idx_aircraft_snapshot
    ON aircraft_states (snapshot_id);