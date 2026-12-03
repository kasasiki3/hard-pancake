import csv
import filecmp

# 1. Compare review/r1203/jlc/* vs kicad/production/*
for fn in ["pancake_bom_jlc.csv", "pancake_bom_hand.csv", "pancake_cpl_jlc.csv", "発注メモ.md"]:
    same = filecmp.cmp(f"review/r1203/jlc/{fn}", f"kicad/production/{fn}", shallow=False)
    print(f"r1203/jlc/{fn} == kicad/production/{fn}: {same}")

# 2. Check BOM.md total qty vs pancake_bom_jlc.csv & pancake_bom_hand.csv
with open("BOM.md", "r", encoding="utf-8") as f:
    lines = f.readlines()

section = None
bom_jlc_sum = 0
bom_hand_sum = 0
bom_jlc_rows = []
bom_hand_rows = []
for line in lines:
    if line.startswith("## JLCで実装"):
        section = "jlc"
        continue
    elif line.startswith("## 手はんだ"):
        section = "hand"
        continue
    if line.startswith("|") and not line.startswith("| 部品") and not line.startswith("|---") and not line.startswith("| ---"):
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cols) >= 2 and cols[1].isdigit():
            qty = int(cols[1])
            if section == "jlc":
                bom_jlc_sum += qty
                bom_jlc_rows.append((cols[0], qty))
            elif section == "hand":
                bom_hand_sum += qty
                bom_hand_rows.append((cols[0], qty))

print(f"\nBOM.md JLC rows: {len(bom_jlc_rows)}, total qty: {bom_jlc_sum}")
print(f"BOM.md Hand rows: {len(bom_hand_rows)}, total qty: {bom_hand_sum} (incl. 4 jumper caps)")

with open("kicad/production/pancake_bom_jlc.csv", "r", encoding="utf-8-sig") as f:
    jlc_csv = list(csv.DictReader(f))
jlc_csv_qty = sum(len([x for x in r["Designator"].split(",") if x.strip()]) for r in jlc_csv)
print(f"pancake_bom_jlc.csv rows: {len(jlc_csv)}, total qty: {jlc_csv_qty}")

with open("kicad/production/pancake_bom_hand.csv", "r", encoding="utf-8-sig") as f:
    hand_csv = list(csv.DictReader(f))
hand_csv_qty = sum(int(r["Qty"]) for r in hand_csv)
print(f"pancake_bom_hand.csv rows: {len(hand_csv)}, total qty: {hand_csv_qty}")
