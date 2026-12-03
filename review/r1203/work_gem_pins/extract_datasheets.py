import fitz
import re

def search_pdf(path, keywords, max_pages=None):
    doc = fitz.open(path)
    print(f"\n================ {path} ({len(doc)} pages) ================")
    hits = []
    for i, page in enumerate(doc):
        if max_pages and i >= max_pages:
            break
        txt = page.get_text()
        if any(k.lower() in txt.lower() for k in keywords):
            hits.append(i + 1)
    print(f"Pages matching {keywords}: {hits[:20]}")
    return doc, hits

# 1. SN74LVC1G17DBVR_UMW(C7394021).pdf - small PDF, dump all text
doc = fitz.open("datasheet/SN74LVC1G17DBVR_UMW(C7394021).pdf")
print(f"=== SN74LVC1G17DBVR_UMW ({len(doc)} pages) ===")
for i in range(min(3, len(doc))):
    print(f"--- Page {i+1} ---")
    print(doc[i].get_text()[:2000])

# 2. ISO1044(絶縁CANトランシーバ).pdf - find Pin Configuration
doc, hits = search_pdf("datasheet/ISO1044(絶縁CANトランシーバ).pdf", ["Pin Configuration", "Pin Functions"], max_pages=10)
for p in hits[:3]:
    print(f"--- ISO1044 Page {p} ---")
    print(doc[p-1].get_text()[:2500])

# 3. L78M05(CAN側5V).pdf - find DPAK pinout
doc, hits = search_pdf("datasheet/L78M05(CAN側5V).pdf", ["Pin connection", "DPAK", "TO-252"], max_pages=10)
for p in hits[:3]:
    print(f"--- L78M05 Page {p} ---")
    print(doc[p-1].get_text()[:2000])

# 4. C145537(MOSFET).pdf - find pinout
doc, hits = search_pdf("datasheet/C145537(MOSFET).pdf", ["Pin", "SO-8FL", "Drain", "Gate", "Source"], max_pages=5)
for p in hits[:2]:
    print(f"--- MOSFET Page {p} ---")
    print(doc[p-1].get_text()[:2000])
