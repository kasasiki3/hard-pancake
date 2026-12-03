import math, os, zipfile, difflib
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
ZIP_PATH = os.path.join(ROOT, "kicad", "production", "pancake_gerber.zip")
FRESH = os.path.join(ROOT, "review", "r1203", "work_gem_dfm", "gerber_fresh")

print("=== 1. EXACT DIFF FOR DRL / GBRJOB ===")
with zipfile.ZipFile(ZIP_PATH, "r") as z:
    for fn in ["pancake-NPTH.drl", "pancake-PTH.drl", "pancake-job.gbrjob"]:
        zt = z.read(fn).decode("utf-8", errors="replace").splitlines()
        ft = open(os.path.join(FRESH, fn), encoding="utf-8", errors="replace").read().splitlines()
        diff = list(difflib.unified_diff(zt, ft, fromfile="zip/"+fn, tofile="fresh/"+fn, lineterm="", n=0))
        print(f"--- {fn} ({len(diff)} diff lines) ---")
        for ln in diff[:20]:
            print(" ", ln)

    # Check J1 slot in PTH.drl
    pth_txt = z.read("pancake-PTH.drl").decode("utf-8", errors="replace")
    slots = [ln for ln in pth_txt.splitlines() if "G85" in ln]
    print(f"\nPTH.drl G85 slots ({len(slots)}): {slots}")

b = pcbnew.LoadBoard(PCB)

print("\n=== 2. SILKSCREEN HEIGHT & LINE WIDTH ===")
silk_texts = []
silk_lines = []
for g in b.GetDrawings():
    ln = b.GetLayerName(g.GetLayer())
    if "Silk" not in ln:
        continue
    if isinstance(g, pcbnew.PCB_TEXT):
        if g.IsVisible() and g.GetText().strip():
            silk_texts.append((pcbnew.ToMM(g.GetTextHeight()), pcbnew.ToMM(g.GetTextThickness()), ln, "BOARD", g.GetText().replace("\n", "\\n"), pcbnew.ToMM(g.GetPosition().x), pcbnew.ToMM(g.GetPosition().y)))
    elif isinstance(g, pcbnew.PCB_SHAPE):
        silk_lines.append((pcbnew.ToMM(g.GetWidth()), ln, "BOARD"))

for fp in b.GetFootprints():
    ref = fp.GetReference()
    for item in fp.GraphicalItems():
        ln = b.GetLayerName(item.GetLayer())
        if "Silk" not in ln:
            continue
        if isinstance(item, pcbnew.PCB_TEXT):
            if item.IsVisible() and item.GetText().strip():
                silk_texts.append((pcbnew.ToMM(item.GetTextHeight()), pcbnew.ToMM(item.GetTextThickness()), ln, ref, item.GetText().replace("\n", "\\n"), pcbnew.ToMM(item.GetPosition().x), pcbnew.ToMM(item.GetPosition().y)))
        elif isinstance(item, pcbnew.PCB_SHAPE):
            silk_lines.append((pcbnew.ToMM(item.GetWidth()), ln, ref))
    for fld in [fp.Reference(), fp.Value()]:
        ln = b.GetLayerName(fld.GetLayer())
        if "Silk" in ln and fld.IsVisible() and fld.GetText().strip():
            silk_texts.append((pcbnew.ToMM(fld.GetTextHeight()), pcbnew.ToMM(fld.GetTextThickness()), ln, ref, fld.GetText(), pcbnew.ToMM(fld.GetPosition().x), pcbnew.ToMM(fld.GetPosition().y)))

silk_texts.sort()
print(f"Visible silk texts: {len(silk_texts)}")
print("Smallest 10 by height:")
for t in silk_texts[:10]:
    print(f"  H={t[0]:.3f}mm W={t[1]:.3f}mm [{t[2]}] {t[3]}: '{t[4]}' at ({t[5]:.2f}, {t[6]:.2f})")
silk_texts_w = sorted(silk_texts, key=lambda x: x[1])
print("Smallest 10 by stroke width:")
for t in silk_texts_w[:10]:
    print(f"  W={t[1]:.3f}mm H={t[0]:.3f}mm [{t[2]}] {t[3]}: '{t[4]}' at ({t[5]:.2f}, {t[6]:.2f})")

small_lines = [l for l in silk_lines if l[0] < 0.15]
print(f"Silk graphic lines: {len(silk_lines)} total, <0.15mm count={len(small_lines)}")
by_w = {}
for w, ln, ref in small_lines:
    k = (round(w, 4), ln)
    by_w.setdefault(k, set()).add(ref)
for k, refs in sorted(by_w.items()):
    print(f"  W={k[0]:.3f}mm [{k[1]}]: {len(refs)} footprints, e.g. {sorted(refs)[:10]}")

print("\n=== 3. VIA-IN-PAD CHECK (ALL VIAS vs ALL SMD/PTH PADS ON F.Cu/B.Cu) ===")
vias = []
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        p = t.GetPosition()
        vias.append((pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu))/2.0, pcbnew.ToMM(t.GetDrillValue())/2.0, t.GetNetname()))

# Check distance from each via center to pad copper polygon/bbox
# Use pcbnew SHAPE_POLY_SET or exact pad geometry via HitTest / EffectivePolygon
vip_hole_hits = []   # via drill hole overlaps pad copper
vip_annular_hits = [] # via annular ring overlaps pad copper
near_pad_vias = []    # via drill edge within 0.35mm of pad edge (JLC tenting/plugging rule)

for fp in b.GetFootprints():
    ref = fp.GetReference()
    for pad in fp.Pads():
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            continue
        # Only check pads that have paste or are SMD/PTH with solder mask opening
        ls = pad.GetLayerSet()
        has_f_paste = ls.Contains(pcbnew.F_Paste)
        has_f_mask = ls.Contains(pcbnew.F_Mask)
        has_f_cu = ls.Contains(pcbnew.F_Cu)
        if not has_f_cu:
            continue
        # Get effective polygon on F.Cu
        poly = pcbnew.SHAPE_POLY_SET()
        pad.TransformShapeToPolygon(poly, pcbnew.F_Cu, 0, pcbnew.ERROR_INSIDE)
        bb = pad.GetBoundingBox()
        bx0, by0 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())
        bx1, by1 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())

        for vx, vy, vr, vdr, vnet in vias:
            # Quick bbox reject (margin 1.0mm)
            if vx + vr + 0.5 < bx0 or vx - vr - 0.5 > bx1 or vy + vr + 0.5 < by0 or vy - vr - 0.5 > by1:
                continue
            pt = pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy))
            # Distance from via center to pad polygon (0 if inside)
            if poly.Contains(pt):
                dist = 0.0
            else:
                dist = pcbnew.ToMM(poly.Distance(pt))
            if dist < vdr:
                vip_hole_hits.append((dist - vdr, ref, pad.GetNumber(), has_f_paste, vx, vy, vdr*2, vnet, pad.GetNetname()))
            elif dist < vr:
                vip_annular_hits.append((dist - vr, ref, pad.GetNumber(), has_f_paste, vx, vy, vr*2, vdr*2, vnet, pad.GetNetname()))
            elif dist - vdr < 0.35:
                near_pad_vias.append((dist - vdr, ref, pad.GetNumber(), has_f_paste, vx, vy))

print(f"Via DRILL overlaps F.Cu pad copper: {len(vip_hole_hits)}")
for h in sorted(vip_hole_hits):
    print(f"  HOLE OVERLAP ({h[0]:+.3f}mm): {h[1]}.{h[2]} (F.Paste={h[3]}) via=({h[4]:.2f},{h[5]:.2f}, drl={h[6]:.2f}) via_net={h[7]} pad_net={h[8]}")

print(f"Via ANNULAR RING (not drill) overlaps F.Cu pad copper: {len(vip_annular_hits)}")
for h in sorted(vip_annular_hits)[:25]:
    print(f"  RING OVERLAP ({h[0]:+.3f}mm): {h[1]}.{h[2]} (F.Paste={h[3]}) via=({h[4]:.2f},{h[5]:.2f}, dia={h[6]:.2f}, drl={h[7]:.2f}) net={h[8]}")

# Count unique vias within 0.35mm of F.Paste pads
near_unique = set((round(x[4],3), round(x[5],3)) for x in near_pad_vias if x[3])
print(f"Unique vias with drill edge <0.35mm from F.Paste pad edge: {len(near_unique)}")

print("\n=== 4. BOARD EDGE DISTANCE (ALL JLC PARTS & HAND PARTS) ===")
# Board outline is [0, 92] x [0, 73]
W, H = 92.0, 73.0
edge_dists = []
for fp in b.GetFootprints():
    ref = fp.GetReference()
    if fp.IsExcludedFromBOM():
        continue
    # Check pads and F.Fab body bbox
    min_pad_edge = 999.0
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        d = min(pcbnew.ToMM(bb.GetLeft()), W - pcbnew.ToMM(bb.GetRight()),
                pcbnew.ToMM(bb.GetTop()), H - pcbnew.ToMM(bb.GetBottom()))
        if d < min_pad_edge:
            min_pad_edge = d
    # Courtyard bbox
    cb = fp.GetCourtyard(pcbnew.F_CrtYd)
    min_cy_edge = 999.0
    if cb and cb.OutlineCount() > 0:
        cbb = cb.BBox()
        min_cy_edge = min(pcbnew.ToMM(cbb.GetLeft()), W - pcbnew.ToMM(cbb.GetRight()),
                          pcbnew.ToMM(cbb.GetTop()), H - pcbnew.ToMM(cbb.GetBottom()))
    edge_dists.append((min_pad_edge, min_cy_edge, ref, fp.GetValue(), pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)))

edge_dists.sort()
print("Closest 15 footprints to board edge (by pad edge):")
for e in edge_dists[:15]:
    print(f"  pad_edge={e[0]:6.3f}mm  cy_edge={e[1]:6.3f}mm  {e[2]:4s} ({e[3]}) at ({e[4]:.2f}, {e[5]:.2f})")

print("\n=== 5. COURTYARD OVERLAP 6 PAIRS REAL BODY & PAD CLEARANCE ===")
pairs = [("R46", "D9"), ("R46", "R49"), ("R46", "R47"), ("R45", "C1"), ("R44", "D7"), ("D9", "R49")]
fp_map = {fp.GetReference(): fp for fp in b.GetFootprints()}

def get_layer_bbox(fp, layer):
    x0, y0, x1, y1 = 1e9, 1e9, -1e9, -1e9
    found = False
    for it in fp.GraphicalItems():
        if it.GetLayer() == layer:
            bb = it.GetBoundingBox()
            x0 = min(x0, pcbnew.ToMM(bb.GetLeft()))
            y0 = min(y0, pcbnew.ToMM(bb.GetTop()))
            x1 = max(x1, pcbnew.ToMM(bb.GetRight()))
            y1 = max(y1, pcbnew.ToMM(bb.GetBottom()))
            found = True
    return (x0, y0, x1, y1) if found else None

def bbox_dist(a, b):
    dx = max(0.0, a[0] - b[2], b[0] - a[2])
    dy = max(0.0, a[1] - b[3], b[1] - a[3])
    if dx == 0 and dy == 0:
        # overlap amount
        ox = min(a[2], b[2]) - max(a[0], b[0])
        oy = min(a[3], b[3]) - max(a[1], b[1])
        return -min(ox, oy)
    return math.hypot(dx, dy)

def min_pad_dist(fp1, fp2):
    dmin = 999.0
    for p1 in fp1.Pads():
        poly1 = pcbnew.SHAPE_POLY_SET()
        p1.TransformShapeToPolygon(poly1, pcbnew.F_Cu, 0, pcbnew.ERROR_INSIDE)
        for p2 in fp2.Pads():
            poly2 = pcbnew.SHAPE_POLY_SET()
            p2.TransformShapeToPolygon(poly2, pcbnew.F_Cu, 0, pcbnew.ERROR_INSIDE)
            # Approximate via bbox if Distance(poly, poly) not available, else check
            bb1 = p1.GetBoundingBox(); bb2 = p2.GetBoundingBox()
            d = bbox_dist((pcbnew.ToMM(bb1.GetLeft()), pcbnew.ToMM(bb1.GetTop()), pcbnew.ToMM(bb1.GetRight()), pcbnew.ToMM(bb1.GetBottom())),
                          (pcbnew.ToMM(bb2.GetLeft()), pcbnew.ToMM(bb2.GetTop()), pcbnew.ToMM(bb2.GetRight()), pcbnew.ToMM(bb2.GetBottom())))
            if d < dmin:
                dmin = d
    return dmin

for r1, r2 in pairs:
    f1, f2 = fp_map[r1], fp_map[r2]
    b1, b2 = get_layer_bbox(f1, pcbnew.F_Fab), get_layer_bbox(f2, pcbnew.F_Fab)
    body_d = bbox_dist(b1, b2) if (b1 and b2) else 999.0
    pad_d = min_pad_dist(f1, f2)
    print(f"  {r1:3s} (rot={f1.GetOrientationDegrees():5.1f}) <-> {r2:3s} (rot={f2.GetOrientationDegrees():5.1f}): F.Fab_bbox_dist={body_d:+.3f}mm, pad_bbox_dist={pad_d:+.3f}mm")
