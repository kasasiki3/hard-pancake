import fitz

doc = fitz.open("datasheet/STM32G431CBT6.pdf")

with open("review/r1203/work_gem_mcu/stm32g431_table12_13.txt", "w", encoding="utf-8") as f:
    for p in range(50, 66): # P51..P66
        f.write(f"\n========== PAGE {p+1} ==========\n")
        f.write(doc[p].get_text())

print("Saved stm32g431_table12_13.txt")

# Also check Power supply scheme / decoupling requirements & NRST / BOOT0 / HSE crystal specs
for i, page in enumerate(doc):
    txt = page.get_text()
    if any(k in txt for k in ["Power supply scheme", "4.9.1", "Figure 14", "external capacitor", "NRST", "RPU", "HSE oscillator"]):
        for line in txt.splitlines():
            if any(k in line for k in ["Power supply scheme", "Figure 14", "VREF+", "decoupling", "NRST", "BOOT0", "Table 53", "Table 54", "Table 55", "Table 56", "Table 42", "Table 43"]):
                print(f"P{i+1}: {line}")
