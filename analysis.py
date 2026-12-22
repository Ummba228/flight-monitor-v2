from pathlib import Path
import sqlite3
import pandas as pd
import matplotlib

# Отключаем всплывающие окна — графики сразу сохраняем в PNG-файлы
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DB_PATH = Path("data/flights.db")
REPORTS_DIR = Path("reports")


def load_snapshots(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Загружает историю снимков из SQLite в таблицу pandas (DataFrame)."""
    with sqlite3.connect(db_path) as conn:
        query = """
            SELECT s.id, z.name AS zone_name, s.timestamp, s.aircraft_count
            FROM snapshots s
            JOIN zones z ON z.id = s.zone_id
            ORDER BY s.timestamp ASC
        """
        df = pd.read_sql_query(query, conn)

    if not df.empty:
        # Переводим Unix timestamp (секунды) в нормальную дату и время (UTC)
        df["dt"] = pd.to_datetime(df["timestamp"], unit="s")
    return df


def load_aircraft_states(db_path: Path = DB_PATH) -> pd.DataFrame:
    """Загружает все зафиксированные самолёты из базы."""
    with sqlite3.connect(db_path) as conn:
        query = """
            SELECT
                a.snapshot_id,
                a.icao24,
                a.callsign,
                a.origin_country,
                a.baro_altitude,
                a.on_ground,
                a.velocity
            FROM aircraft_states a
        """
        return pd.read_sql_query(query, conn)


def analyze_snapshots(df: pd.DataFrame, window: int = 3) -> dict:
    """
    Считает в pandas:
    1. Динамику (разница и процентное изменение к прошлому снимку).
    2. Скользящее среднее за `window` последних снимков.
    3. Выбросы по методу межквартильного размаха (IQR).
    """
    if df.empty:
        raise ValueError("В таблице snapshots нет данных. Сначала запусти сбор: python main.py")

    df = df.copy()  # не портим исходную таблицу

    # 1. Динамика показателей
    df["diff"] = df["aircraft_count"].diff()                    # изменение в штуках
    df["pct_change"] = df["aircraft_count"].pct_change() * 100  # изменение в процентах

    # 2. Скользящее среднее (min_periods=1 позволяет считать даже если снимков меньше window)
    df["rolling_mean"] = df["aircraft_count"].rolling(window=window, min_periods=1).mean()

    # 3. Поиск выбросов методом IQR
    q1 = df["aircraft_count"].quantile(0.25)
    q3 = df["aircraft_count"].quantile(0.75)
    iqr = q3 - q1

    if iqr > 0:
        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr
        df["is_outlier"] = (df["aircraft_count"] < lower_bound) | (df["aircraft_count"] > upper_bound)
    else:
        # Если снимков мало или все значения одинаковы, IQR=0 — выбросов нет
        lower_bound = q1
        upper_bound = q3
        df["is_outlier"] = False

    outliers = df[df["is_outlier"]]

    return {
        "df": df,
        "outliers": outliers,
        "bounds": (float(lower_bound), float(upper_bound)),
        "summary": {
            "snapshots_count": len(df),
            "min_aircrafts": int(df["aircraft_count"].min()),
            "max_aircrafts": int(df["aircraft_count"].max()),
            "mean_aircrafts": round(float(df["aircraft_count"].mean()), 2),
            "outliers_count": int(len(outliers)),
        },
    }


def plot_dynamics(df: pd.DataFrame, output_path: Path) -> Path:
    """График 1: динамика числа самолётов, скользящее среднее и выбросы."""
    plt.figure(figsize=(10, 5))
    plt.plot(df["dt"], df["aircraft_count"], marker="o", label="Число самолётов")
    plt.plot(df["dt"], df["rolling_mean"], linestyle="--", linewidth=2, label="Скользящее среднее (окно=3)")

    # Отмечаем выбросы красными точками, если они есть
    outliers = df[df["is_outlier"]]
    if not outliers.empty:
        plt.scatter(
            outliers["dt"],
            outliers["aircraft_count"],
            color="red",
            s=80,
            zorder=5,
            label="Выбросы (IQR)",
        )

    plt.title("Динамика числа самолётов в зоне")
    plt.xlabel("Время (UTC)")
    plt.ylabel("Количество самолётов")
    plt.xticks(rotation=30)
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close()  # освобождаем память
    return output_path


def plot_top_countries(aircraft_df: pd.DataFrame, output_path: Path, top_n: int = 10) -> Path:
    """График 2: топ стран регистрации самолётов (структура трафика)."""
    counts = aircraft_df["origin_country"].value_counts().head(top_n).sort_values()

    plt.figure(figsize=(9, 5))
    plt.barh(counts.index, counts.values)
    plt.title(f"Топ-{top_n} стран регистрации самолётов")
    plt.xlabel("Число фиксаций в снимках")
    plt.ylabel("Страна")
    plt.grid(axis="x", alpha=0.3)
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close()
    return output_path


def plot_altitude_distribution(aircraft_df: pd.DataFrame, output_path: Path) -> Path:
    """График 3: гистограмма высот полёта (только самолёты в воздухе)."""
    in_air = aircraft_df[(aircraft_df["on_ground"] == 0) & (aircraft_df["baro_altitude"].notna())]

    plt.figure(figsize=(9, 5))
    if in_air.empty:
        plt.text(0.5, 0.5, "Нет данных о высотах", ha="center", va="center")
    else:
        plt.hist(in_air["baro_altitude"], bins=15, edgecolor="black", alpha=0.75)

    plt.title("Распределение высот полёта самолётов в воздухе")
    plt.xlabel("Высота (метры)")
    plt.ylabel("Количество фиксаций")
    plt.grid(axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close()
    return output_path


def run_analysis(db_path: Path = DB_PATH, reports_dir: Path = REPORTS_DIR) -> dict:
    """Запускает полный анализ и сохраняет все 3 графика в папку reports/."""
    reports_dir.mkdir(parents=True, exist_ok=True)

    snapshots_df = load_snapshots(db_path)
    aircraft_df = load_aircraft_states(db_path)

    result = analyze_snapshots(snapshots_df)

    charts = [
        plot_dynamics(result["df"], reports_dir / "dynamics_and_ma.png"),
        plot_top_countries(aircraft_df, reports_dir / "top_countries.png"),
        plot_altitude_distribution(aircraft_df, reports_dir / "altitude_distribution.png"),
    ]

    result["charts"] = charts
    return result


if __name__ == "__main__":
    res = run_analysis()
    print("=== Сводка анализа (pandas) ===")
    for k, v in res["summary"].items():
        print(f"  {k}: {v}")
    print(f"  Границы нормы IQR: {res['bounds'][0]:.2f} .. {res['bounds'][1]:.2f}")
    print("\n=== Сохранённые графики ===")
    for path in res["charts"]:
        print(f"  - {path}")