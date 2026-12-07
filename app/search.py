import sys
import chromadb
from sentence_transformers import SentenceTransformer

model = SentenceTransformer("all-MiniLM-L6-v2")
col = chromadb.PersistentClient(path="chroma_db").get_collection("mining_laws")

for q in sys.argv[1:]:
    emb = model.encode([q], normalize_embeddings=True).tolist()
    r = col.query(query_embeddings=emb, n_results=3)
    print("\nQ:", q)
    for doc, meta, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]):
        print(f"  [{dist:.2f}] {meta['title']}, page {meta['page_start']}")
        print("     ", doc[:220].replace("\n", " "))
