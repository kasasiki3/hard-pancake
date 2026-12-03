import fitz

# Check STM32G431 Table 12 (pages 51-60)
doc = fitz.open("datasheet/STM32G431CBT6.pdf")
# Find exact LQFP48 column in Table 12
for p in range(50, 61):
    tables = doc[p].find_tables()
    if tables.tables:
        print(f"Page {p+1}: {len(tables.tables)} tables, rows={len(tables.tables[0].extract())}")
        if p == 50:
            for row in tables.tables[0].extract()[:5]:
                print("  ", [c.replace('\n', ' ') if c else '' for c in row])

# Check DRV8323R Table 6-4 (pages 10-11)
doc2 = fitz.open("datasheet/drv8323r.pdf")
for p in [9, 10]:
    tables = doc2[p].find_tables()
    print(f"DRV8323R Page {p+1}: {len(tables.tables)} tables")
    for t in tables.tables:
        rows = t.extract()
        print(f"  rows={len(rows)}, header={rows[0] if rows else None}")

# Render L78M05 page 3 to PNG so we can visually verify DPAK pin numbers
doc3 = fitz.open("datasheet/L78M05(CAN側5V).pdf")
pix = doc3[2].get_pixmap(dpi=150)
pix.save("review/r1203/work_gem_pins/l78m05_p3.png")
print("Saved l78m05_p3.png")
