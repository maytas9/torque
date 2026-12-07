import json
import chromadb
from sentence_transformers import SentenceTransformer

chunks = [json.loads(line) for line in open("data/chunks.jsonl", encoding="utf-8")]
print("chunks loaded:", len(chunks), flush=True)

model = SentenceTransformer("all-MiniLM-L6-v2")
client = chromadb.PersistentClient(path="chroma_db")
try:
    client.delete_collection("mining_laws")
except Exception:
    pass
col = client.create_collection("mining_laws", metadata={"hnsw:space": "cosine"})

BATCH = 64
for i in range(0, len(chunks), BATCH):
    batch = chunks[i:i + BATCH]
    texts = [f"{c['title']}: {c['text']}" for c in batch]
    emb = model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()
    col.add(
        ids=[c["id"] for c in batch],
        embeddings=emb,
        documents=[c["text"] for c in batch],
        metadatas=[{
            "doc": c["doc"],
            "title": c["title"],
            "version": c.get("version", ""),
            "page_start": c["page_start"],
            "page_end": c["page_end"],
        } for c in batch],
    )
    print(f"{i + len(batch)}/{len(chunks)}", flush=True)

print("chunks stored in database:", col.count())
