"""Koneksi PostgreSQL dan query baca untuk data kebun.

Dipakai oleh mcp_server.py. Semua nilai dikembalikan dalam bentuk yang aman untuk JSON
(datetime -> string ISO, Decimal -> float).
"""
from datetime import datetime
from decimal import Decimal

import psycopg
from psycopg.rows import dict_row

from kebun import config

SCHEMA = "kebun"


def connect() -> psycopg.Connection:
    return psycopg.connect(config.DATABASE_URL, row_factory=dict_row, connect_timeout=5)


def jsonable(value):
    if isinstance(value, datetime):
        return value.isoformat(timespec="minutes")
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


def _find_plant(conn, name: str):
    return conn.execute(
        f"SELECT id, name, location FROM {SCHEMA}.plants WHERE lower(name) = lower(%s)",
        (name.strip(),),
    ).fetchone()


def _not_found(plant: str) -> dict:
    return {"status": "plant_not_found", "plant": plant,
            "message": f"Tanaman '{plant}' tidak terdaftar di sistem."}


def list_tables() -> dict:
    with connect() as conn:
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = %s ORDER BY table_name", (SCHEMA,),
        ).fetchall()
    if not rows:
        return {"status": "no_data", "message": f"Skema '{SCHEMA}' belum berisi tabel. "
                "Jalankan: uv run python seed_db.py"}
    return {"status": "ok", "schema": SCHEMA, "tables": [r["table_name"] for r in rows]}


def list_plants() -> dict:
    with connect() as conn:
        rows = conn.execute(
            f"SELECT name, location FROM {SCHEMA}.plants ORDER BY name"
        ).fetchall()
    return {"status": "ok", "plants": rows}


def get_latest_reading(plant: str) -> dict:
    with connect() as conn:
        p = _find_plant(conn, plant)
        if not p:
            return _not_found(plant)
        r = conn.execute(
            f"SELECT recorded_at, soil_moisture, temperature, humidity "
            f"FROM {SCHEMA}.sensor_readings WHERE plant_id = %s "
            f"ORDER BY recorded_at DESC LIMIT 1", (p["id"],),
        ).fetchone()
    if not r:
        return {"status": "no_data", "plant": p["name"],
                "message": f"Belum ada data sensor untuk '{p['name']}'."}
    return jsonable({"status": "ok", "plant": p["name"], "location": p["location"], **r})


def get_data_summary(plant: str, hours: int = 24) -> dict:
    hours = max(1, min(int(hours), 168))
    with connect() as conn:
        p = _find_plant(conn, plant)
        if not p:
            return _not_found(plant)
        s = conn.execute(
            f"""
            WITH last AS (SELECT max(recorded_at) AS t FROM {SCHEMA}.sensor_readings
                          WHERE plant_id = %(pid)s)
            SELECT count(*) AS samples,
                   min(r.recorded_at) AS from_ts, max(r.recorded_at) AS to_ts,
                   min(soil_moisture) AS soil_min, max(soil_moisture) AS soil_max,
                   round(avg(soil_moisture)::numeric, 1) AS soil_avg,
                   min(temperature) AS temp_min, max(temperature) AS temp_max,
                   round(avg(temperature)::numeric, 1) AS temp_avg,
                   round(avg(humidity)::numeric, 1) AS hum_avg
            FROM {SCHEMA}.sensor_readings r, last
            WHERE r.plant_id = %(pid)s
              AND r.recorded_at >= last.t - make_interval(hours => %(h)s)
            """,
            {"pid": p["id"], "h": hours},
        ).fetchone()
    if not s or s["samples"] == 0:
        return {"status": "no_data", "plant": p["name"],
                "message": f"Belum ada data sensor untuk '{p['name']}'."}
    return jsonable({"status": "ok", "plant": p["name"], "hours": hours, **s})


def get_watering_schedule(plant: str) -> dict:
    with connect() as conn:
        p = _find_plant(conn, plant)
        if not p:
            return _not_found(plant)
        s = conn.execute(
            f"SELECT times, days, duration_sec, last_watered "
            f"FROM {SCHEMA}.watering_schedule WHERE plant_id = %s", (p["id"],),
        ).fetchone()
    if not s:
        return {"status": "no_data", "plant": p["name"],
                "message": f"Belum ada jadwal penyiraman untuk '{p['name']}'."}
    return jsonable({"status": "ok", "plant": p["name"], **s})
