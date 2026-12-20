import asyncio
import json

import pytest

import mcp_chat
from kebun.config import DOCS_DIR
from kebun.rag import chunk_markdown, load_chunks


def run(coro):
    return asyncio.run(coro)


# ---------- RAG chunking ----------
def test_chunk_markdown():
    md = "# Panduan X\n\npembuka\n\n## A\nisi a\n\n## B\nisi b\n"
    ch = chunk_markdown("x.md", md)
    assert [c.section for c in ch] == ["A", "B"]
    assert ch[0].text.startswith("Panduan X - A")


def test_real_docs_chunked():
    ch = load_chunks(DOCS_DIR)
    assert len(ch) >= 10
    assert {c.source for c in ch} >= {"tomat.md", "cabai.md", "selada.md"}


# ---------- Agent loop (LLM palsu) ----------
def test_rejects_empty():
    r = run(mcp_chat.agent_loop("   ", [], None, None, []))
    assert "kosong" in r["answer"] and r["trace"] == []


def test_rejects_too_long():
    r = run(mcp_chat.agent_loop("a" * 5000, [], None, None, []))
    assert "terlalu panjang" in r["answer"]


def test_calls_both_tools_then_answers():
    script = iter([
        {"content": None, "tool_calls": [
            {"id": "1", "name": "get_latest_reading", "arguments": {"plant": "cabai"}},
            {"id": "2", "name": "search_docs", "arguments": {"query": "kelembapan tanah cabai"}}]},
        {"content": "Cabai perlu disiram.", "tool_calls": []},
    ])
    seen = {}

    def chat(messages, tools):
        seen["roles"] = [m["role"] for m in messages]
        return next(script)

    async def call_tool(name, args):
        return json.dumps({"status": "ok", "tool": name})

    r = run(mcp_chat.agent_loop("Cabai perlu disiram?", [], chat, call_tool,
                                [mcp_chat.SEARCH_DOCS_SPEC]))
    assert r["answer"] == "Cabai perlu disiram."
    assert [t["tool"] for t in r["trace"]] == ["get_latest_reading", "search_docs"]
    assert seen["roles"].count("tool") == 2


def test_tool_error_is_handled():
    script = iter([
        {"content": None, "tool_calls": [{"id": "1", "name": "get_latest_reading", "arguments": {}}]},
        {"content": "Data tidak tersedia.", "tool_calls": []},
    ])

    async def call_tool(name, args):
        raise ConnectionError("db down")

    r = run(mcp_chat.agent_loop("Cek sensor", [], lambda m, t: next(script), call_tool, []))
    assert json.loads(r["trace"][0]["result"])["status"] == "error"
    assert r["answer"] == "Data tidak tersedia."


def test_step_limit():
    def chat(messages, tools):
        return {"content": None, "tool_calls": [{"id": "x", "name": "t", "arguments": {}}]}

    async def call_tool(name, args):
        return "{}"

    r = run(mcp_chat.agent_loop("loop terus", [], chat, call_tool, []))
    assert len(r["trace"]) == mcp_chat.MAX_STEPS and "belum bisa" in r["answer"]


def test_mcp_server_down_gives_clear_message():
    r = run(mcp_chat.ask("Cek sensor cabai", [], store=None,
                         endpoint="http://127.0.0.1:9/sse",
                         chat=lambda m, t: {"content": "x", "tool_calls": []}))
    assert "Server MCP tidak dapat dihubungi" in r["answer"]


# ---------- Data PostgreSQL (dilewati jika database tidak tersedia) ----------
@pytest.fixture(scope="module")
def pg():
    import db
    import seed_db

    try:
        seed_db.seed()
    except Exception as e:
        pytest.skip(f"PostgreSQL tidak tersedia: {e}")
    return db


def test_seed_is_idempotent(pg):
    import seed_db

    a = seed_db.seed()["readings_total"]
    b = seed_db.seed()["readings_total"]
    assert a == b


def test_latest_ok(pg):
    r = pg.get_latest_reading("Cabai")
    assert r["status"] == "ok" and isinstance(r["soil_moisture"], float)


def test_latest_no_data(pg):
    assert pg.get_latest_reading("kangkung")["status"] == "no_data"


def test_latest_unknown_plant(pg):
    assert pg.get_latest_reading("mawar")["status"] == "plant_not_found"


def test_summary(pg):
    r = pg.get_data_summary("tomat", 12)
    assert r["status"] == "ok" and r["samples"] >= 12
    assert r["soil_min"] <= r["soil_avg"] <= r["soil_max"]


def test_sql_injection_is_inert(pg):
    assert pg.get_latest_reading("x'; DROP TABLE kebun.plants;--")["status"] == "plant_not_found"
    assert pg.list_tables()["status"] == "ok"


def test_schedule(pg):
    assert pg.get_watering_schedule("selada")["times"] == "07:00,16:30"
