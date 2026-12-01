import pcbnew
import math

b = pcbnew.LoadBoard('kicad/pancake.kicad_pcb')

# 1. Board outline (Edge.Cuts)
edge_bbox = None
for d in b.GetDrawings():
    if d.GetLayerName() == 'Edge.Cuts':
        bb = d.GetBoundingBox()
        if edge_bbox is None:
            edge_bbox = bb
        else:
            edge_bbox.Merge(bb)

bx1 = pcbnew.ToMM(edge_bbox.GetLeft())
by1 = pcbnew.ToMM(edge_bbox.GetTop())
bx2 = pcbnew.ToMM(edge_bbox.GetRight())
by2 = pcbnew.ToMM(edge_bbox.GetBottom())
print(f"=== 1. Board Outline (Edge.Cuts) ===")
print(f"  X: {bx1:.2f} to {bx2:.2f} mm (Width = {bx2-bx1:.2f} mm)")
print(f"  Y: {by1:.2f} to {by2:.2f} mm (Height = {by2-by1:.2f} mm)")

# 2. Check distance from board edges for all PCBA SMD components
hand_refs = {'J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J7', 'J8', 'J9', 'C1', 'C2', 'C3', 'C45', 'C46', 'C47'}
print("\n=== 2. PCBA Components Close to Board Edge (< 3.5 mm) ===")
edge_warnings = []
for fp in b.GetFootprints():
    ref = fp.GetReference()
    if ref in hand_refs or ref.startswith('NT') or ref.startswith('TP'):
        continue
    cx, cy = pcbnew.ToMM(fp.GetPosition().x), pcbnew.ToMM(fp.GetPosition().y)
    # Check all pads bounding box
    px1, py1, px2, py2 = 999.0, 999.0, -999.0, -999.0
    for p in fp.Pads():
        pbb = p.GetBoundingBox()
        px1 = min(px1, pcbnew.ToMM(pbb.GetLeft()))
        py1 = min(py1, pcbnew.ToMM(pbb.GetTop()))
        px2 = max(px2, pcbnew.ToMM(pbb.GetRight()))
        py2 = max(py2, pcbnew.ToMM(pbb.GetBottom()))
    d_left = px1 - bx1
    d_right = bx2 - px2
    d_top = py1 - by1
    d_bot = by2 - py2
    d_min_pad = min(d_left, d_right, d_top, d_bot)
    d_center = min(cx - bx1, bx2 - cx, cy - by1, by2 - cy)
    if d_min_pad < 3.5:
        side = 'TOP(y=0)' if d_min_pad == d_top else ('BOT(y=73)' if d_min_pad == d_bot else ('LEFT(x=0)' if d_min_pad == d_left else 'RIGHT(x=92)'))
        edge_warnings.append((d_min_pad, d_center, ref, fp.GetValue(), cx, cy, side, px1, py1, px2, py2))

edge_warnings.sort()
for d_pad, d_cen, ref, val, cx, cy, side, px1, py1, px2, py2 in edge_warnings:
    print(f"  {ref:<4} ({val:<14}) center=({cx:.2f},{cy:.2f}) [{side:<10}]: pad_edge_dist={d_pad:.3f} mm, center_dist={d_cen:.3f} mm (pads=[{px1:.2f}..{px2:.2f}, {py1:.2f}..{py2:.2f}])")

# 3. Via sizes, annular rings, and Via-to-SMD-pad distance
print("\n=== 3. Via Audit (Drill, Diameter, Annular Ring, Distance to SMD Pads) ===")
via_sizes = {}
vias = []
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        d_drill = round(pcbnew.ToMM(t.GetDrillValue()), 3)
        d_width = round(pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)), 3)
        ann = round((d_width - d_drill) / 2, 3)
        key = (d_drill, d_width, ann)
        via_sizes[key] = via_sizes.get(key, 0) + 1
        vias.append((pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y), d_drill, d_width, t.GetNetname()))

for (dr, dw, ann), cnt in sorted(via_sizes.items()):
    print(f"  Via Drill={dr:.2f}mm, Diam={dw:.2f}mm, Annular={ann:.3f}mm : {cnt} vias")

# Check via-to-SMD pad distance
smd_pads = []
for fp in b.GetFootprints():
    ref = fp.GetReference()
    if ref.startswith('NT'):
        continue
    for p in fp.Pads():
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.IsOnLayer(pcbnew.F_Cu):
            pbb = p.GetBoundingBox()
            smd_pads.append((ref, p.GetNumber(), p.GetNetname(),
                             pcbnew.ToMM(pbb.GetLeft()), pcbnew.ToMM(pbb.GetTop()),
                             pcbnew.ToMM(pbb.GetRight()), pcbnew.ToMM(pbb.GetBottom())))

close_vias = []
for vx, vy, vdr, vdw, vnet in vias:
    vr = vdw / 2
    for ref, pnum, pnet, x1, y1, x2, y2 in smd_pads:
        # distance from point (vx, vy) to rectangle [x1, x2] x [y1, y2]
        dx = max(x1 - vx, 0.0, vx - x2)
        dy = max(y1 - vy, 0.0, vy - y2)
        dist_center_to_pad = math.hypot(dx, dy)
        edge_gap = dist_center_to_pad - vr
        hole_gap = dist_center_to_pad - (vdr / 2)
        if edge_gap < 0.15:
            close_vias.append((edge_gap, hole_gap, ref, pnum, pnet, vx, vy, vnet))

close_vias.sort()
print(f"  Vias within 0.15mm of SMD pad copper (Total: {len(close_vias)}):")
for egap, hgap, ref, pnum, pnet, vx, vy, vnet in close_vias[:25]:
    same = "SAME_NET" if pnet == vnet else "DIFF_NET!"
    print(f"    copper_gap={egap:+.3f}mm, hole_gap={hgap:+.3f}mm : {ref}.{pnum} ({pnet}) <--> Via({vx:.2f},{vy:.2f} {vnet}) [{same}]")

# 4. Track width statistics
print("\n=== 4. Track Width Audit ===")
track_widths = {}
for t in b.GetTracks():
    if not isinstance(t, pcbnew.PCB_VIA):
        w = round(pcbnew.ToMM(t.GetWidth()), 3)
        l = t.GetLayerName()
        track_widths[(l, w)] = track_widths.get((l, w), 0) + 1
for (l, w), cnt in sorted(track_widths.items()):
    print(f"  Layer {l:<6} Width={w:.3f}mm : {cnt} segments")
