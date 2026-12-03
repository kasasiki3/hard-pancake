import fitz

# 1. SN74LVC1G17DBVR pages 6-8 (DC Electrical Characteristics)
doc_buf = fitz.open("datasheet/SN74LVC1G17DBVR_UMW(C7394021).pdf")
print("=== SN74LVC1G17DBVR Pages 6-7 ===")
for p in [5, 6]:
    print(f"--- Page {p+1} ---")
    print(doc_buf[p].get_text())

# 2. DRV8323R pages 12, 14-16 (Abs Max, Logic I/O, Pull-down), and page 51 (Sleep Mode)
doc_drv = fitz.open("datasheet/drv8323r.pdf")
print("=== DRV8323R Page 12 (Abs Max) ===")
print(doc_drv[11].get_text())
print("=== DRV8323R Pages 15-16 (Logic Inputs) ===")
for p in [14, 15, 16]:
    txt = doc_drv[p].get_text()
    if "LOGIC" in txt.upper() or "PULL" in txt.upper() or "VIH" in txt or "RPD" in txt:
        print(f"--- Page {p+1} ---")
        print(txt)

print("=== DRV8323R Page 51 (Sleep Mode) ===")
for p in range(48, 54):
    txt = doc_drv[p].get_text()
    if "Sleep" in txt or "ENABLE" in txt:
        print(f"--- Page {p+1} ---")
        print(txt[:2500])
