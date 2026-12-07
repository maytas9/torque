import sys
from pypdf import PdfReader

path = sys.argv[1]
r = PdfReader(path)
n = len(r.pages)
empty = 0
for i in range(n):
    t = " ".join((r.pages[i].extract_text() or "").split())
    if len(t) < 50:
        empty += 1
print(f"{path}: {n} pages, {empty} pages with almost no text")
for i in [n // 4, n // 2, (3 * n) // 4]:
    t = " ".join((r.pages[i].extract_text() or "").split())
    print(f"--- page {i + 1} sample ---")
    print(t[:200])
