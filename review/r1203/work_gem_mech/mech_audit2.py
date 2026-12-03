import math
import pcbnew

PCB_PATH = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb"
board = pcbnew.LoadBoard(PCB_PATH)

def mm(val):
    return pcbnew.ToMM(val)

def box_mm(b):
    return (mm(b.GetLeft()), mm(b.GetTop()), mm(b.GetRight()), mm(b.GetBottom()))

def box_dist(b1, b2):
    dx = max(0.0, b1[0] - b2[2], b2[0] - b1[2])
    dy = max(0.0, b1[1] - b2[3], b2[1] - b1[3])
    return math.hypot(dx, dy)

def get_layer_bbox(fp, layer_id):
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if g.GetLayer() == layer_id:
            bb = g.GetBoundingBox()
            xs.extend([mm(bb.GetLeft()), mm(bb.GetRight())])
            ys.extend([mm(bb.GetTop()), mm(bb.GetBottom())])
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))

def get_pad_bbox(fp):
    xs, ys = [], []
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        xs.extend([mm(bb.GetLeft()), mm(bb.GetRight())])
        ys.extend([mm(bb.GetTop()), mm(bb.GetBottom())])
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))

fps = {fp.GetReference(): fp for fp in board.GetFootprints()}

print("============================================================")
print("4. DRC COURTYARD OVERLAPS - ACTUAL BODY & PAD CLEARANCE")
print("============================================================")
pairs = [("R46","D9"), ("R46","R49"), ("R46","R47"), ("R45","C1"), ("R44","D7"), ("D9","R49")]
for a, b in pairs:
    fa, fb = fps[a], fps[b]
    fabb_a = get_layer_bbox(fa, pcbnew.F_Fab)
    fabb_b = get_layer_bbox(fb, pcbnew.F_Fab)
    pbb_a = get_pad_bbox(fa)
    pbb_b = get_pad_bbox(fb)
    cbb_a = get_layer_bbox(fa, pcbnew.F_CrtYd)
    cbb_b = get_layer_bbox(fb, pcbnew.F_CrtYd)
    d_fab = box_dist(fabb_a, fabb_b) if (fabb_a and fabb_b) else -1
    d_pad = box_dist(pbb_a, pbb_b) if (pbb_a and pbb_b) else -1
    d_crt = box_dist(cbb_a, cbb_b) if (cbb_a and cbb_b) else -1
    print(f"{a} ({fa.GetValue()}) <-> {b} ({fb.GetValue()}): fab_dist={d_fab:.3f}mm, pad_dist={d_pad:.3f}mm, crtyd_dist={d_crt:.3f}mm")
    print(f"  {a} fab={fabb_a} pads={pbb_a}")
    print(f"  {b} fab={fabb_b} pads={pbb_b}")

print("\n============================================================")
print("5. BACK SIDE HEATSINK ZONE & EXPOSED COPPER / THT PINS")
print("============================================================")
# List all THT pins and their (x, y)
print("--- All THT pins with y >= 40mm (potential heatsink area) ---")
for ref in sorted(fps.keys()):
    fp = fps[ref]
    tht_pads = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
    if not tht_pads:
        continue
    ys = [mm(p.GetPosition().y) for p in tht_pads]
    xs = [mm(p.GetPosition().x) for p in tht_pads]
    if max(ys) >= 35.0:
        print(f"  {ref:5s} ({fp.GetValue():15s}): x=[{min(xs):5.2f}, {max(xs):5.2f}], y=[{min(ys):5.2f}, {max(ys):5.2f}] ({len(tht_pads)} PTH pads)")

print("\n--- Back-side exposed copper (B.Mask open) ---")
b_mask_pads = []
for ref, fp in sorted(fps.items()):
    for p in fp.Pads():
        if p.IsOnLayer(pcbnew.B_Mask):
            px, py = mm(p.GetPosition().x), mm(p.GetPosition().y)
            b_mask_pads.append((ref, p.GetNumber(), p.GetAttribute(), px, py, p.GetNetname()))
# Summarize by ref
by_ref = {}
for ref, pnum, attr, px, py, net in b_mask_pads:
    by_ref.setdefault(ref, []).append((pnum, attr, px, py, net))
for ref, plist in sorted(by_ref.items()):
    xs = [p[2] for p in plist]
    ys = [p[3] for p in plist]
    nets = sorted(set(p[4] for p in plist if p[4]))
    print(f"  {ref:5s}: {len(plist):2d} pads on B.Mask, x=[{min(xs):5.2f},{max(xs):5.2f}], y=[{min(ys):5.2f},{max(ys):5.2f}], nets={nets[:4]}")

# Check vias tenting on B.Mask
vias_total = 0
vias_untented_b = 0
vias_in_hs = 0
for t in board.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        vias_total += 1
        vx, vy = mm(t.GetPosition().x), mm(t.GetPosition().y)
        if 15 <= vx <= 75 and 48 <= vy <= 65:
            vias_in_hs += 1
print(f"Total vias: {vias_total}, vias in heatsink band (x=15..75, y=48..65): {vias_in_hs}")

# Check FET positions for heatsink coverage
print("\n--- Power FETs & Shunts positions (for heatsink coverage check) ---")
for ref in ["Q7", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "R11", "R13", "R15"]:
    fp = fps[ref]
    fb = get_layer_bbox(fp, pcbnew.F_Fab) or get_pad_bbox(fp)
    print(f"  {ref:4s} ({fp.GetValue():16s}): center=({mm(fp.GetPosition().x):5.2f},{mm(fp.GetPosition().y):5.2f}) bbox=x[{fb[0]:5.2f},{fb[2]:5.2f}] y[{fb[1]:5.2f},{fb[3]:5.2f}]")

print("\n============================================================")
print("6. SILKSCREEN AUDIT (Board Texts + Footprint Silk Texts)")
print("============================================================")
texts = []
for d in board.GetDrawings():
    if isinstance(d, pcbnew.PCB_TEXT):
        lay = board.GetLayerName(d.GetLayer())
        if "Silk" in lay:
            pos = d.GetPosition()
            texts.append((lay, "BOARD", d.GetText(), mm(pos.x), mm(pos.y), mm(d.GetTextHeight()), mm(d.GetTextThickness()), d.GetTextAngleDegrees(), box_mm(d.GetBoundingBox())))
for ref, fp in sorted(fps.items()):
    for item in [fp.Reference(), fp.Value()] + list(fp.GraphicalItems()):
        if isinstance(item, (pcbnew.PCB_FIELD, pcbnew.PCB_TEXT)):
            if not item.IsVisible():
                continue
            lay = board.GetLayerName(item.GetLayer())
            if "Silk" in lay:
                pos = item.GetPosition()
                texts.append((lay, ref, item.GetText(), mm(pos.x), mm(pos.y), mm(item.GetTextHeight()), mm(item.GetTextThickness()), item.GetTextAngleDegrees(), box_mm(item.GetBoundingBox())))

print(f"Total visible Silk texts: {len(texts)}")
small_texts = [t for t in texts if t[5] < 0.99 or t[6] < 0.15]
print(f"Small texts (H<1.0mm or W<0.15mm): {len(small_texts)}")
for t in small_texts[:20]:
    print(f"  SMALL: [{t[0]}] {t[1]} '{t[2]}' pos=({t[3]:.2f},{t[4]:.2f}) H={t[5]:.2f} W={t[6]:.2f}")

print("\n--- All BOARD Silk Texts ---")
for t in sorted([x for x in texts if x[1]=="BOARD"], key=lambda x: (x[0], x[4], x[3])):
    print(f"  [{t[0]:7s}] '{t[2]:25s}' pos=({t[3]:5.2f},{t[4]:5.2f}) H={t[5]:.2f} W={t[6]:.2f} rot={t[7]:.0f}")

print("\n--- All Footprint Visible Silk Texts (non-BOARD) ---")
for t in sorted([x for x in texts if x[1]!="BOARD"], key=lambda x: (x[0], x[1])):
    print(f"  [{t[0]:7s}] {t[1]:5s} '{t[2]:15s}' pos=({t[3]:5.2f},{t[4]:5.2f}) H={t[5]:.2f} W={t[6]:.2f} rot={t[7]:.0f}")

# Check silk text overlaps with other silk texts
print("\n--- Silk Text-to-Text Overlaps ---")
for i in range(len(texts)):
    for j in range(i+1, len(texts)):
        if texts[i][0] != texts[j][0]:
            continue
        if box_dist(texts[i][8], texts[j][8]) == 0.0:
            print(f"  OVERLAP [{texts[i][0]}]: {texts[i][1]} '{texts[i][2]}' ({texts[i][3]:.1f},{texts[i][4]:.1f}) <-> {texts[j][1]} '{texts[j][2]}' ({texts[j][3]:.1f},{texts[j][4]:.1f})")

print("\n============================================================")
print("7. TEST POINTS ACCESSIBILITY")
print("============================================================")
for ref in sorted([r for r in fps if r.startswith("TP")], key=lambda s: int(s[2:])):
    fp = fps[ref]
    tx, ty = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
    lay = board.GetLayerName(fp.GetLayer())
    p = list(fp.Pads())[0]
    net = p.GetNetname()
    # find nearest components on same layer within 3.0mm
    near = []
    for oref, ofp in fps.items():
        if oref == ref: continue
        if board.GetLayerName(ofp.GetLayer()) != lay and not any(op.GetAttribute()==pcbnew.PAD_ATTRIB_PTH for op in ofp.Pads()):
            continue
        ob = get_layer_bbox(ofp, pcbnew.F_Fab if lay=="F.Cu" else pcbnew.B_Fab) or get_pad_bbox(ofp)
        if ob:
            d = box_dist((tx-0.5, ty-0.5, tx+0.5, ty+0.5), ob)
            if d < 3.0:
                near.append((d, oref, ofp.GetValue()))
    near.sort()
    nstr = ", ".join(f"{r}({v})@{d:.2f}mm" for d, r, v in near[:4])
    print(f"  {ref:4s} ({fp.GetValue():8s}) [{lay}] ({tx:5.2f},{ty:5.2f}) net={net:18s} near: {nstr}")
