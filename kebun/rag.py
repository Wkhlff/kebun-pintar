"""RAG: chunking dokumen Markdown per bagian, indexing ke ChromaDB, dan pencarian."""
import re
from dataclasses import dataclass
from pathlib import Path

from kebun import config


@dataclass
class Chunk:
    id: str
    source: str   # nama file, contoh "tomat.md"
    section: str  # judul bagian, contoh "Kelembapan Tanah dan Penyiraman"
    text: str


def chunk_markdown(source: str, content: str) -> list[Chunk]:
    """Pecah dokumen per heading '## '. Judul dokumen ('# ') ditambahkan ke teks tiap chunk
    supaya konteks (mis. nama tanaman) ikut terbawa saat embedding."""
    title_match = re.search(r"^# (.+)$", content, flags=re.M)
    title = title_match.group(1).strip() if title_match else source
    parts = re.split(r"^## (.+)$", content, flags=re.M)
    # parts: [pembuka, judul1, isi1, judul2, isi2, ...]
    chunks = []
    for i in range(1, len(parts) - 1, 2):
        section, body = parts[i].strip(), parts[i + 1].strip()
        if not body:
            continue
        chunks.append(
            Chunk(
                id=f"{source}#{len(chunks)}",
                source=source,
                section=section,
                text=f"{title} - {section}\n{body}",
            )
        )
    return chunks


def load_chunks(docs_dir: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for f in sorted(Path(docs_dir).glob("*.md")):
        chunks.extend(chunk_markdown(f.name, f.read_text(encoding="utf-8")))
    return chunks


class DocStore:
    """Vector store ChromaDB (lokal, persisten)."""

    COLLECTION = "kebun_docs"

    def __init__(self, persist_dir=None, docs_dir=None, model_name=None):
        import chromadb
        from chromadb.utils import embedding_functions

        self.docs_dir = Path(docs_dir or config.DOCS_DIR)
        self.client = chromadb.PersistentClient(path=str(persist_dir or config.CHROMA_DIR))
        self.embed = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=model_name or config.EMBEDDING_MODEL
        )
        self.col = self.client.get_or_create_collection(
            self.COLLECTION, embedding_function=self.embed, metadata={"hnsw:space": "cosine"}
        )

    def index(self, force: bool = False) -> int:
        """Indeks ulang semua dokumen. Dilewati jika sudah terisi (kecuali force=True)."""
        if self.col.count() > 0 and not force:
            return self.col.count()
        self.client.delete_collection(self.COLLECTION)
        self.col = self.client.get_or_create_collection(
            self.COLLECTION, embedding_function=self.embed, metadata={"hnsw:space": "cosine"}
        )
        chunks = load_chunks(self.docs_dir)
        if chunks:
            self.col.add(
                ids=[c.id for c in chunks],
                documents=[c.text for c in chunks],
                metadatas=[{"source": c.source, "section": c.section} for c in chunks],
            )
        return len(chunks)

    def search(self, query: str, k: int = 3, min_score: float | None = None) -> list[dict]:
        min_score = config.RAG_MIN_SCORE if min_score is None else min_score
        if self.col.count() == 0 or not query.strip():
            return []
        res = self.col.query(query_texts=[query], n_results=min(k, self.col.count()))
        hits = []
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
            score = round(1 - dist, 3)
            if score >= min_score:
                hits.append({"source": meta["source"], "section": meta["section"],
                             "score": score, "text": doc})
        return hits
