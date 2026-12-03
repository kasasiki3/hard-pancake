import fitz
import sys

sys.stdout.reconfigure(encoding='utf-8')

def search_pdf(path, keywords, max_pages=None):
    print(f"\n================ {path} ================")
    doc = fitz.open(path)
    print(f"Pages: {len(doc)}")
    for i, page in enumerate(doc):
        if max_pages and i >= max_pages:
            break
        txt = page.get_text()
        if any(kw.lower() in txt.lower() for kw in keywords):
            print(f"\n--- Page {i+1} ---")
            for line in txt.splitlines():
                if any(kw.lower() in line.lower() for kw in keywords):
                    print("  " + line)

# ISO1044: Absolute max ratings, recommended operating, pinout, unpowered/power-off, bus fault, VCC2/VCC1, clearance/creepage
doc_iso = fitz.open(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\datasheet\ISO1044(絶縁CANトランシーバ).pdf")
print(f"=== ISO1044 total pages: {len(doc_iso)} ===")
for p in [0, 3, 4, 5, 6, 7, 8, 9, 10, 15, 16, 17, 18, 19, 20, 21, 22, 23]:
    if p < len(doc_iso):
        txt = doc_iso[p].get_text()
        first_line = txt.splitlines()[0] if txt.splitlines() else ""
        # Check for key sections
        for kw in ["Absolute Maximum", "Pin Configuration", "Insulation Specifications", "Recommended Operating", "Unpowered", "Power Supply", "VCC2", "UVLO", "Layout"]:
            if kw.lower() in txt.lower():
                print(f"  Page {p+1} matches '{kw}'")
                break

doc_78 = fitz.open(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\datasheet\L78M05(CAN側5V).pdf")
print(f"\n=== L78M05 total pages: {len(doc_78)} ===")
for p in range(min(len(doc_78), 15)):
    txt = doc_78[p].get_text()
    for kw in ["Absolute maximum", "Pin connection", "L78M05", "Dropout", "Thermal", "reverse", "protection", "Application"]:
        if kw.lower() in txt.lower():
            print(f"  Page {p+1} matches '{kw}'")
            break
