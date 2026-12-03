import fitz

# 1. DRV8323R pinout
doc = fitz.open("datasheet/drv8323r.pdf")
print(f"=== drv8323r.pdf ({len(doc)} pages) ===")
for i in range(15):
    txt = doc[i].get_text()
    if "Pin Functions" in txt or "DRV8323RH" in txt and ("RGZ" in txt or "Pin Configuration" in txt):
        print(f"--- DRV8323R Page {i+1} ---")
        print(txt)

# 2. L78M05 page 2-3
doc2 = fitz.open("datasheet/L78M05(CAN側5V).pdf")
print(f"\n=== L78M05 Page 2-3 ===")
for p in [2, 3]:
    print(f"--- L78M05 Page {p} ---")
    print(doc2[p-1].get_text())

# 3. MOSFET page 5 (package)
doc3 = fitz.open("datasheet/C145537(MOSFET).pdf")
print(f"\n=== MOSFET Page 5 ===")
print(doc3[4].get_text())
