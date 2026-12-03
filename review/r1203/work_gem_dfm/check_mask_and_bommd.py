import os, re, csv, math, zipfile
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
ZIP_PATH = os.path.join(ROOT, "kicad", "production", "pancake_gerber.zip")
PROD = os.path.join(ROOT, "kicad", "production")

b = pcbnew.LoadBoard(PCB)
fp_map = {fp.GetReference(): fp for fp in b.GetFootprints()}

print("=== 1. U2 F_Paste CHECK (PCBNEW & GERBER) ===")
u2 = fp_map["U2"]
u2_paste_pads = [p for p in u2.Pads() if p.GetLayerSet().Contains(pcbnew.F_Paste)]
u2_ep_paste = [p for p in u2_paste_pads if p.GetNumber() in ("", "49")]
print(f"U2 total F.Paste pads: {len(u2_paste_pads)}, EP/unnumbered F.Paste pads: {len(u2_ep_paste)}")
ep_area = 0.0
for p in u2_ep_paste[:10]:
    sz = p.GetSize(); pos = p.GetPosition()
    w, h = pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)
    ep_area += w * h
    print(f"  num='{p.GetNumber()}' pos=({pcbnew.ToMM(pos.x):.2f},{pcbnew.ToMM(pos.y):.2f}) sz=({w:.2f}x{h:.2f})")
for p in u2_ep_paste[10:]:
    sz = p.GetSize()
    ep_area += pcbnew.ToMM(sz.x) * pcbnew.ToMM(sz.y)
print(f"  Total EP F.Paste area: {ep_area:.2f} mm^2 / (5.15*5.15=26.52 mm^2) = {ep_area/26.5225*100:.1f}%")

# Also check if any F.Paste aperture flashes in gerber near U2 center
with zipfile.ZipFile(ZIP_PATH, "r") as z:
    fpaste = z.read("pancake-F_Paste.gtp").decode("utf-8", errors="replace")
    hits = []
    for m in re.finditer(r"X(-?\d+)Y(-?\d+)D03\*", fpaste):
        gx, gy = int(m.group(1))/1e6, int(m.group(2))/1e6
        if 41.5 <= gx <= 46.6 and -26.6 <= gy <= -21.5:
            hits.append((gx, gy))
    print(f"  F_Paste gerber flashes inside U2 EP box: {len(hits)}")

print("\n=== 2. SOLDER MASK EXPANSION & DAM WIDTH FOR TIGHT PAD PAIRS ===")
ds = b.GetDesignSettings()
print(f"Board SolderMaskMinWidth: {pcbnew.ToMM(ds.m_SolderMaskMinWidth):.4f}mm, SolderMaskExpansion: {pcbnew.ToMM(ds.m_SolderMaskExpansion):.4f}mm")
for ref in ["D9", "R46", "R47", "C1", "R45"]:
    fp = fp_map[ref]
    for p in fp.Pads():
        if p.GetNumber() in ("1", "2"):
            m = p.GetLocalSolderMaskMargin()
            exp = pcbnew.ToMM(m) if m is not None else 0.0
            bb = p.GetBoundingBox()
            print(f"  {ref}.{p.GetNumber()} local_mask_margin={exp:.4f}mm bbox=({pcbnew.ToMM(bb.GetLeft()):.3f},{pcbnew.ToMM(bb.GetTop()):.3f})-({pcbnew.ToMM(bb.GetRight()):.3f},{pcbnew.ToMM(bb.GetBottom()):.3f})")

# Check U2 pad-to-pad pitch and mask bridge (0.5mm pitch QFN)
u2_p1 = next(p for p in u2.Pads() if p.GetNumber() == "1")
u2_p2 = next(p for p in u2.Pads() if p.GetNumber() == "2")
print(f"U2 pin1 sz=({pcbnew.ToMM(u2_p1.GetSize().x):.3f}x{pcbnew.ToMM(u2_p1.GetSize().y):.3f}) pos=({pcbnew.ToMM(u2_p1.GetPosition().x):.3f},{pcbnew.ToMM(u2_p1.GetPosition().y):.3f})")
print(f"U2 pin2 sz=({pcbnew.ToMM(u2_p2.GetSize().x):.3f}x{pcbnew.ToMM(u2_p2.GetSize().y):.3f}) pos=({pcbnew.ToMM(u2_p2.GetPosition().x):.3f},{pcbnew.ToMM(u2_p2.GetPosition().y):.3f})")

print("\n=== 3. NEAR-PAD VIA COUNT (CENTER-TO-EDGE vs DRILL-TO-EDGE) ===")
vias = []
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        p = t.GetPosition()
        vias.append((pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), pcbnew.ToMM(t.GetDrillValue())/2.0))
near_center_035 = set()
near_drill_035 = set()
for fp in b.GetFootprints():
    for pad in fp.Pads():
        if not pad.GetLayerSet().Contains(pcbnew.F_Paste):
            continue
        poly = pcbnew.SHAPE_POLY_SET()
        pad.TransformShapeToPolygon(poly, pcbnew.F_Cu, 0, pcbnew.ERROR_INSIDE)
        bb = pad.GetBoundingBox()
        bx0, by0 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())
        bx1, by1 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
        for vx, vy, vdr in vias:
            if vx + 0.6 < bx0 or vx - 0.6 > bx1 or vy + 0.6 < by0 or vy - 0.6 > by1:
                continue
            pt = pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy))
            d = 0.0 if poly.Contains(pt) else pcbnew.ToMM(poly.Distance(pt))
            if d < 0.35:
                near_center_035.add((round(vx,3), round(vy,3)))
            if d - vdr < 0.35:
                near_drill_035.add((round(vx,3), round(vy,3)))
print(f"Vias with center < 0.35mm from F.Paste pad edge: {len(near_center_035)}")
print(f"Vias with drill edge < 0.35mm from F.Paste pad edge: {len(near_drill_035)}")

print("\n=== 4. CHECK BOM.MD vs JLC/HAND BOM ===")
bom_md = open(os.path.join(ROOT, "BOM.md"), encoding="utf-8").read()
jlc_sec, hand_sec = bom_md.split("## 手はんだ")
def parse_md_table(sec):
    rows = []
    for ln in sec.splitlines():
        if ln.startswith("|") and not ln.startswith("| 部品") and not ln.startswith("|---") and not ln.startswith("| ---"):
            cols = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cols) >= 2 and cols[1].isdigit():
                rows.append((cols[0], int(cols[1])))
    return rows

md_jlc = parse_md_table(jlc_sec)
md_hand = parse_md_table(hand_sec)
print(f"BOM.md JLC section: {len(md_jlc)} rows, total qty = {sum(q for _, q in md_jlc)}")
print(f"BOM.md HAND section: {len(md_hand)} rows, total qty = {sum(q for _, q in md_hand)} (incl. jumper pins 4 -> board parts = {sum(q for n, q in md_hand if 'ジャンパピン' not in n)})")

jlc_csv_rows = list(csv.DictReader(open(os.path.join(PROD, "pancake_bom_jlc.csv"), encoding="utf-8-sig")))
jlc_csv_qty = sum(len([x for x in r["Designator"].split(",") if x.strip()]) for r in jlc_csv_rows)
print(f"pancake_bom_jlc.csv: {len(jlc_csv_rows)} rows, total qty = {jlc_csv_qty}")

# Extract LCSC numbers mentioned in BOM.md and compare with CSV
md_lcscs = set(re.findall(r"C\d{4,}", jlc_sec))
csv_lcscs = {r["LCSC Part #"] for r in jlc_csv_rows}
print(f"LCSC in BOM.md JLC but NOT in CSV: {md_lcscs - csv_lcscs}")
