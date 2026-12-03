import csv
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
import re

root = Path(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ")

# 1. Parse pancake.xml
tree = ET.parse(root / "review/r1203/pancake.xml")
xml_root = tree.getroot()
xml_comps = {}
for comp in xml_root.findall(".//components/comp"):
    ref = comp.attrib["ref"]
    val = comp.findtext("value", "")
    fp = comp.findtext("footprint", "")
    fields = {f.attrib["name"]: (f.text or "") for f in comp.findall(".//fields/field")}
    dnp = comp.find("property[@name='dnp']") is not None or comp.find("dnp") is not None
    xml_comps[ref] = {"val": val, "fp": fp, "lcsc": fields.get("LCSC", ""), "dnp": dnp, "fields": fields}

print(f"XML total components: {len(xml_comps)}")

# 2. Parse JLC BOM & CPL & Hand BOM
def read_csv(p):
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

jlc_bom = read_csv(root / "kicad/production/pancake_bom_jlc.csv")
jlc_cpl = read_csv(root / "kicad/production/pancake_cpl_jlc.csv")
hand_bom = read_csv(root / "kicad/production/pancake_bom_hand.csv")

jlc_refs = []
for row in jlc_bom:
    refs = [r.strip() for r in row["Designator"].split(",") if r.strip()]
    jlc_refs.extend(refs)

cpl_refs = [row["Designator"].strip() for row in jlc_cpl]
hand_refs = []
for row in hand_bom:
    refs = [r.strip() for r in row["Designator"].split(",") if r.strip()]
    hand_refs.extend(refs)

print(f"JLC BOM rows: {len(jlc_bom)}, total parts: {len(jlc_refs)}")
print(f"JLC CPL rows: {len(jlc_cpl)}, total parts: {len(cpl_refs)}")
print(f"Hand BOM rows: {len(hand_bom)}, total parts: {len(hand_refs)}")
print(f"JLC BOM - CPL diff: {set(jlc_refs) - set(cpl_refs)} / {set(cpl_refs) - set(jlc_refs)}")

all_bom_refs = set(jlc_refs) | set(hand_refs)
unlisted = set(xml_comps.keys()) - all_bom_refs
print(f"In XML but not in JLC/Hand BOM ({len(unlisted)}): {sorted(unlisted)}")

# 3. Check JLC BOM vs XML values & LCSC
print("\n--- JLC BOM vs XML ---")
for row in jlc_bom:
    refs = [r.strip() for r in row["Designator"].split(",") if r.strip()]
    for r in refs:
        xc = xml_comps.get(r)
        if not xc:
            print(f"  MISSING in XML: {r}")
        else:
            if xc["lcsc"] != row["LCSC Part #"]:
                print(f"  LCSC mismatch {r}: BOM={row['LCSC Part #']} XML={xc['lcsc']}")

# 4. Check Hand BOM vs XML
print("\n--- Hand BOM vs XML ---")
for row in hand_bom:
    print(" ", row)

# 5. Parse BOM.md
print("\n--- BOM.md counts ---")
bom_md = (root / "BOM.md").read_text(encoding="utf-8")
section = None
jlc_md_total = 0
hand_md_total = 0
for i, line in enumerate(bom_md.splitlines(), 1):
    if line.startswith("## JLC"):
        section = "jlc"
    elif line.startswith("## 手はんだ"):
        section = "hand"
    elif line.startswith("|") and not line.startswith("| 部品") and not line.startswith("|---") and not line.startswith("| ---"):
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) >= 2 and parts[1].isdigit():
            qty = int(parts[1])
            if section == "jlc":
                jlc_md_total += qty
            elif section == "hand":
                hand_md_total += qty
            print(f"  L{i} [{section}]: {qty:2d} x {parts[0]}")
print(f"BOM.md totals: JLC={jlc_md_total}, Hand={hand_md_total}")

# 6. Check JLC BOM summary by comment/LCSC
print("\n--- JLC BOM breakdown ---")
for row in jlc_bom:
    refs = [r.strip() for r in row["Designator"].split(",") if r.strip()]
    print(f"  {len(refs):2d} x {row['Comment']:18s} | {row['Footprint']:30s} | {row['LCSC Part #']} | {row['Designator']}")
