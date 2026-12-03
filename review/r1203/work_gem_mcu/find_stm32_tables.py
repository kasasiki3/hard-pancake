import fitz

doc = fitz.open("datasheet/STM32G431CBT6.pdf")
print(f"STM32G431CBT6.pdf pages: {len(doc)}")

# Find Table 12 (Pin definitions) and Table 13 (Alternate function)
for i, page in enumerate(doc):
    txt = page.get_text()
    if "Table 12." in txt or "Table 13." in txt or "Pin definitions" in txt or "Alternate function" in txt:
        first_line = txt.splitlines()[0] if txt.splitlines() else ""
        for line in txt.splitlines():
            if any(k in line for k in ["Table 12", "Table 13", "Table 14", "Table 15", "Pin definitions", "Alternate function"]):
                print(f"P{i+1}: {line}")
