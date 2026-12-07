import os, re, sys, time
from dotenv import load_dotenv
import chromadb
from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
from google import genai

load_dotenv()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
from pathlib import Path
ONNXMiniLM_L6_V2.DOWNLOAD_PATH = Path("onnx_cache")
embedder = ONNXMiniLM_L6_V2()
col = chromadb.PersistentClient(path="chroma_db").get_collection("mining_laws")


def reload_collection():
    global col
    col = chromadb.PersistentClient(path="chroma_db").get_collection("mining_laws")
    return col.count()


def get_chunk_count():
    return col.count()
client = genai.Client()

CORE = ["mines_act_1952", "mines_rules_1955", "coal_mines_regulations_2017",
        "metalliferous_mines_regulations_1961", "oil_mines_regulations_2017",
        "mine_rescue_rules_1985", "mines_creche_rules_1966",
        "mines_vocational_training_rules_1966"]

INSTRUCTIONS = """You are Torque, an assistant that explains Indian mining laws in simple English.
Rules:
- Answer ONLY from the numbered excerpts below. If they do not answer the question, say so plainly.
- Use short, simple sentences that a mine worker can understand. Keep the answer under about 120 words.
- If the rule differs by situation (for example underground or surface work, adults or young persons), give each case separately.
- Say who has the duty (for example the owner, the manager or the worker). Do not use "you" for legal duties.
- If the question is general and the excerpts show different limits or cases (for example above ground and underground), include every case you find. Do not add notes in brackets.
- Prefer laws written for mines. If a rule comes from a general law such as the Factories Act, say so clearly.
- After each fact, cite the excerpt number like [2]. Cite ONLY excerpts that actually state that fact.
- End with one line: This is general information, not legal advice."""


def retrieve(question, k_general=6, k_mining=14, per_doc=4, keep=10):
    emb = [v.tolist() if hasattr(v, "tolist") else list(v) for v in embedder([question])]
    found = {}
    for where, k in ((None, k_general), ({"doc": {"$in": CORE}}, k_mining)):
        kwargs = dict(query_embeddings=emb, n_results=k)
        if where:
            kwargs["where"] = where
        r = col.query(**kwargs)
        for id_, d, m, dist in zip(r["ids"][0], r["documents"][0], r["metadatas"][0], r["distances"][0]):
            if id_ not in found or dist < found[id_][2]:
                found[id_] = (d, m, dist)
    picked, skipped, count = [], [], {}
    for h in sorted(found.values(), key=lambda h: h[2]):
        doc = h[1]["doc"]
        if count.get(doc, 0) >= per_doc:
            skipped.append(h)
            continue
        count[doc] = count.get(doc, 0) + 1
        picked.append(h)
        if len(picked) == keep:
            break
    if len(picked) < keep:
        picked.extend(skipped[:keep - len(picked)])
    return picked


FALLBACK_MODELS = list(dict.fromkeys([
    MODEL,
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
]))


def ask_gemini(prompt):
    for attempt in range(2):
        for model_name in FALLBACK_MODELS:
            try:
                return client.models.generate_content(model=model_name, contents=prompt).text
            except Exception as e:
                msg = str(e)
                if "503" in msg or "429" in msg or "404" in msg:
                    print(f"[torque] {model_name} busy, trying fallback...", file=sys.stderr)
                    continue
                raise
        time.sleep(2)
    return "The AI service is busy right now. Please try again in a minute."


def cited_numbers(text, n):
    nums = set()
    for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", text):
        nums.update(int(x) for x in re.split(r"\s*,\s*", group))
    return sorted(i for i in nums if 1 <= i <= n)


def answer(question):
    hits = retrieve(question)
    if hits[0][2] > 0.65:
        return "I couldn't find that in the mining laws I have.", [], hits
    excerpts = "\n\n".join(
        f"[{i + 1}] {m['title']}, page {m['page_start']}:\n{d}"
        for i, (d, m, _) in enumerate(hits)
    )
    prompt = f"{INSTRUCTIONS}\n\nEXCERPTS:\n{excerpts}\n\nQUESTION: {question}\n\nANSWER:"
    text = ask_gemini(prompt)
    used = cited_numbers(text, len(hits))
    sources = [(i, hits[i - 1][1], hits[i - 1][2]) for i in used]
    return text, sources, hits


if __name__ == "__main__":
    for q in sys.argv[1:]:
        text, sources, hits = answer(q)
        print("\n" + "=" * 70)
        print("Q:", q)
        print(text)
        if sources:
            print("\nSources used:")
            for i, m, dist in sources:
                print(f"  [{i}] {m['title']}, page {m['page_start']}  (distance {dist:.2f})")
        elif hits:
            print("\nNo excerpt was cited. Closest passages searched:")
            for d, m, dist in hits[:3]:
                print(f"  {m['title']}, page {m['page_start']}  (distance {dist:.2f})")
