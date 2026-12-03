import fitz

def dump_pages(pdf_path, keywords, max_hits=15):
    doc = fitz.open(pdf_path)
    print(f"=== {pdf_path} (pages={len(doc)}) ===")
    hits = 0
    for i, page in enumerate(doc):
        txt = page.get_text()
        if any(k.lower() in txt.lower() for k in keywords):
            print(f"--- Page {i+1} ---")
            for line in txt.splitlines():
                if any(k.lower() in line.lower() for k in keywords):
                    print("  ", line)
            hits += 1
            if hits >= max_hits:
                break

# 1. SN74LVC1G17DBVR UMW: dump all text (probably short)
doc_buf = fitz.open("datasheet/SN74LVC1G17DBVR_UMW(C7394021).pdf")
print(f"=== SN74LVC1G17DBVR_UMW (pages={len(doc_buf)}) ===")
for i, page in enumerate(doc_buf):
    if i < 5:
        print(f"--- Page {i+1} ---")
        print(page.get_text()[:2500])

# 2. DRV8323R: pull-down resistors on INHx/INLx, ENABLE, CAL, nFAULT, absolute max ratings
dump_pages("datasheet/drv8323r.pdf", ["RPD", "pull-down", "pulldown", "INHA", "ENABLE", "CAL", "nFAULT", "tWAKE", "7.1 Absolute"], max_hits=10)
