import fitz

# 1. DRV8323R pages 9-11
doc = fitz.open("datasheet/drv8323r.pdf")
with open("review/r1203/work_gem_pins/drv8323r_p9_11.txt", "w", encoding="utf-8") as f:
    for p in [9, 10, 11]:
        f.write(f"=== DRV8323R Page {p} ===\n")
        f.write(doc[p-1].get_text() + "\n")

# 2. STM32G431CBT6 find LQFP48 pinout table
doc2 = fitz.open("datasheet/STM32G431CBT6.pdf")
print(f"STM32G431CBT6 pages: {len(doc2)}")
hits = []
for i, page in enumerate(doc2):
    txt = page.get_text()
    if "LQFP48" in txt and ("VBAT" in txt or "Pin name" in txt or "Pinouts" in txt):
        hits.append(i+1)
print("STM32G431 LQFP48 pages:", hits)
with open("review/r1203/work_gem_pins/stm32_pins.txt", "w", encoding="utf-8") as f:
    for p in hits[:10]:
        f.write(f"=== STM32G431 Page {p} ===\n")
        f.write(doc2[p-1].get_text() + "\n")

# 3. MOSFET page 6
doc3 = fitz.open("datasheet/C145537(MOSFET).pdf")
print("=== MOSFET Page 6 ===")
print(doc3[5].get_text())
