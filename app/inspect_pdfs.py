import glob, os
from pypdf import PdfReader

for path in sorted(glob.glob("data/*.pdf")):
    try:
        r = PdfReader(path)
        n = len(r.pages)
        text = " ".join((r.pages[i].extract_text() or "") for i in range(min(3, n)))
        text = " ".join(text.split())
        print(f"{os.path.basename(path)} | pages={n} | chars_in_first_3={len(text)}")
        print("   ", text[:110])
    except Exception as e:
        print(f"{os.path.basename(path)} | ERROR: {e}")
