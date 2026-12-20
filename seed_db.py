"""Membuat skema, tabel, indeks, dan data contoh di PostgreSQL.

Aman dijalankan berulang: setiap pembacaan punya sample_key tetap, sehingga
menjalankan ulang hanya memperbarui baris yang sama (tidak menambah duplikat).
Data dibuat relatif terhadap waktu sekarang agar "terbaru" selalu terasa baru.

    uv run python seed_db.py
"""
from datetime import datetime, timedelta

from db import SCHEMA, connect

PLANTS = [
    # nama, lokasi, jam siram, hari, durasi detik, kelembapan tanah dasar, suhu dasar, kelembapan udara dasar
    ("tomat", "Bedeng A", "07:00", "setiap hari", 120, 65, 29, 68),
    ("cabai", "Bedeng B", "07:30", "setiap hari", 90, 42, 30, 66),  # sengaja kering -> demo
    ("selada", "Rak Hidroponik", "07:00,16:30", "setiap hari", 60, 72, 24, 62),
    # kangkung terdaftar tetapi SENGAJA tanpa data sensor -> demo "informasi tidak tersedia"
    ("kangkung", "Bedeng C", "07:00,16:00", "setiap hari", 150, None, None, None),
]
HOURS = 48  # jam data per tanaman

DDL = f"""
CREATE SCHEMA IF NOT EXISTS {SCHEMA};
CREATE TABLE IF NOT EXISTS {SCHEMA}.plants (
    id SERIAL PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    location TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS {SCHEMA}.sensor_readings (
    id SERIAL PRIMARY KEY,
    sample_key TEXT UNIQUE NOT NULL,
    plant_id INTEGER NOT NULL REFERENCES {SCHEMA}.plants(id),
    recorded_at TIMESTAMP NOT NULL,
    soil_moisture NUMERIC(5,1),
    temperature NUMERIC(4,1),
    humidity NUMERIC(5,1)
);
CREATE INDEX IF NOT EXISTS idx_readings_plant_time
    ON {SCHEMA}.sensor_readings (plant_id, recorded_at DESC);
CREATE TABLE IF NOT EXISTS {SCHEMA}.watering_schedule (
    plant_id INTEGER PRIMARY KEY REFERENCES {SCHEMA}.plants(id),
    times TEXT NOT NULL,
    days TEXT NOT NULL,
    duration_sec INTEGER NOT NULL,
    last_watered TIMESTAMP
);
"""


def _wave(i: int, amp: float) -> float:
    """Variasi deterministik kecil (tanpa random) agar data stabil antar-seed."""
    return amp * (((i * 37) % 11) - 5) / 5


def seed(now: datetime | None = None) -> dict:
    now = (now or datetime.now()).replace(second=0, microsecond=0, minute=0)
    with connect() as conn:
        conn.execute(DDL)
        n_readings = 0
        for idx, (name, loc, times, days, dur, soil, temp, hum) in enumerate(PLANTS):
            pid = conn.execute(
                f"INSERT INTO {SCHEMA}.plants(name, location) VALUES (%s, %s) "
                f"ON CONFLICT (name) DO UPDATE SET location = EXCLUDED.location RETURNING id",
                (name, loc),
            ).fetchone()["id"]
            conn.execute(
                f"INSERT INTO {SCHEMA}.watering_schedule(plant_id, times, days, duration_sec, last_watered) "
                f"VALUES (%s,%s,%s,%s,%s) ON CONFLICT (plant_id) DO UPDATE SET "
                f"times=EXCLUDED.times, days=EXCLUDED.days, duration_sec=EXCLUDED.duration_sec, "
                f"last_watered=EXCLUDED.last_watered",
                (pid, times, days, dur, now - timedelta(hours=6 + idx * 3)),
            )
            if soil is None:
                continue
            for h in range(HOURS, -1, -1):
                ts = now - timedelta(hours=h)
                daytime = 1 if 9 <= ts.hour <= 16 else -1
                conn.execute(
                    f"INSERT INTO {SCHEMA}.sensor_readings"
                    f"(sample_key, plant_id, recorded_at, soil_moisture, temperature, humidity) "
                    f"VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (sample_key) DO UPDATE SET "
                    f"recorded_at=EXCLUDED.recorded_at, soil_moisture=EXCLUDED.soil_moisture, "
                    f"temperature=EXCLUDED.temperature, humidity=EXCLUDED.humidity",
                    (
                        f"{name}-h{h:03d}", pid, ts,
                        round(soil - 0.12 * (HOURS - h) / 2 + _wave(h + idx, 1.5), 1),
                        round(temp + 2 * daytime + _wave(h, 0.6), 1),
                        round(hum - 4 * daytime + _wave(h + 3, 1.5), 1),
                    ),
                )
                n_readings += 1
        conn.commit()
        total = conn.execute(f"SELECT count(*) AS n FROM {SCHEMA}.sensor_readings").fetchone()["n"]
    return {"plants": len(PLANTS), "readings_written": n_readings, "readings_total": total}


if __name__ == "__main__":
    try:
        result = seed()
    except Exception as e:  # koneksi gagal -> pesan yang bisa dipahami
        raise SystemExit(
            f"Gagal terhubung/mengisi PostgreSQL: {e}\n"
            "Periksa: PostgreSQL berjalan, role & database sudah dibuat, dan DATABASE_URL di .env benar."
        )
    print(f"Selesai: {result['plants']} tanaman, {result['readings_total']} pembacaan sensor.")
