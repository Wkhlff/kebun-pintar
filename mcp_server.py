"""MCP server Kebun Pintar (FastMCP, transport SSE).

Menyediakan tool baca untuk data sensor di PostgreSQL. Endpoint: http://127.0.0.1:8000/sse

    uv run python mcp_server.py
"""
import db
from fastmcp import FastMCP

mcp = FastMCP("kebun-pintar")


def _safe(fn, *args):
    """Bungkus pemanggilan DB: bila PostgreSQL tidak tersedia, kembalikan pesan yang jelas."""
    try:
        return fn(*args)
    except Exception as e:
        return {"status": "error",
                "message": f"Database tidak dapat diakses ({type(e).__name__}). "
                           "Periksa apakah PostgreSQL berjalan dan DATABASE_URL benar."}


@mcp.tool()
def list_tables() -> dict:
    """Menampilkan tabel yang tersedia di skema kebun."""
    return _safe(db.list_tables)


@mcp.tool()
def list_plants() -> dict:
    """Menampilkan daftar tanaman yang terdaftar beserta lokasinya."""
    return _safe(db.list_plants)


@mcp.tool()
def get_latest_reading(plant: str) -> dict:
    """Pembacaan sensor terbaru satu tanaman: kelembapan tanah (%), suhu (°C), kelembapan udara (%).

    Args:
        plant: nama tanaman, contoh "tomat", "cabai", "selada".
    """
    return _safe(db.get_latest_reading, plant)


@mcp.tool()
def get_data_summary(plant: str, hours: int = 24) -> dict:
    """Ringkasan sensor (min, maks, rata-rata) satu tanaman untuk N jam terakhir.

    Args:
        plant: nama tanaman.
        hours: rentang jam ke belakang dari data terakhir (1-168, default 24).
    """
    return _safe(db.get_data_summary, plant, hours)


@mcp.tool()
def get_watering_schedule(plant: str) -> dict:
    """Jadwal penyiraman otomatis dan waktu penyiraman terakhir satu tanaman.

    Args:
        plant: nama tanaman.
    """
    return _safe(db.get_watering_schedule, plant)


if __name__ == "__main__":
    mcp.run(transport="sse", host="127.0.0.1", port=8000)
