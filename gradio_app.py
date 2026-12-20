"""UI chat alternatif (Gradio).  Jalankan: uv run python gradio_app.py"""
import json

import gradio as gr

import mcp_chat
from kebun import config

_store = None


def get_store():
    global _store
    if _store is None:
        from kebun.rag import DocStore

        _store = DocStore()
        _store.index()
    return _store


def _text(content) -> str:
    """Gradio 6 bisa memberi isi pesan berupa string atau daftar blok."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content)


def format_evidence(trace: list) -> str:
    if not trace:
        return ""
    lines = [f"\n\n<details><summary>Bukti sumber ({len(trace)} pemanggilan tool)</summary>\n"]
    for t in trace:
        kind = "RAG" if t["tool"] == "search_docs" else "MCP"
        lines.append(f"**{kind} · `{t['tool']}`** `{json.dumps(t['args'], ensure_ascii=False)}`\n")
        lines.append(f"```json\n{t['result']}\n```\n")
    lines.append("</details>")
    return "\n".join(lines)


async def respond(message, history, endpoint):
    past = [{"role": m["role"], "content": _text(m["content"])} for m in history][-6:]
    # hanya teks jawaban (tanpa blok bukti) yang dikirim kembali sebagai riwayat
    past = [{**m, "content": m["content"].split("\n\n<details>")[0]} for m in past]
    try:
        result = await mcp_chat.ask(message, past, get_store(), endpoint)
    except Exception as e:
        return (f"Terjadi kesalahan: {e}. Periksa API key, endpoint MCP, dan koneksi PostgreSQL.")
    return result["answer"] + format_evidence(result["trace"])


demo = gr.ChatInterface(
    fn=respond,
    title="🌱 Asisten Kebun Pintar",
    description="RAG (panduan tanaman) + MCP (sensor & jadwal penyiraman dari PostgreSQL)",
    additional_inputs=[gr.Textbox(value=config.MCP_ENDPOINT, label="Endpoint MCP")],
    examples=[
        ["Apakah cabai saya perlu disiram sekarang?", config.MCP_ENDPOINT],
        ["Rangkum data sensor tomat 12 jam terakhir.", config.MCP_ENDPOINT],
        ["Suhu ideal untuk selada berapa?", config.MCP_ENDPOINT],
        ["Bagaimana kondisi sensor kangkung?", config.MCP_ENDPOINT],
        ["Bagaimana cara merawat tanaman mawar?", config.MCP_ENDPOINT],
        ["Siapa presiden pertama Indonesia?", config.MCP_ENDPOINT],
    ],
)

if __name__ == "__main__":
    demo.launch()
