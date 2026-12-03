import pcbnew
import math
import sys
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')

board = pcbnew.LoadBoard(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb")

ISO_NETS = {
    "GND_ISO",
    "Net-(U10-IN)",
    "Net-(U10-OUT)",
    "Net-(JP1-A)",
    "Net-(JP1-B)",
    "Net-(JP2-A)",
    "Net-(JP2-B)",
    "Net-(JP3-A)",
    "Net-(JP3-B)",
    "Net-(JP4-A)",
    "Net-(JP4-B)",
    "Net-(C44-Pad1)",
}

# Exact 2D distance using KiCad's SHAPE_POLY_SET / segments clipped to ROI
ROI_X0, ROI_X1 = 0.0, 42.0
ROI_Y0, ROI_Y1 = 0.0, 50.0

def bbox_in_roi(bb):
    return not (pcbnew.ToMM(bb.GetRight()) < ROI_X0 or pcbnew.ToMM(bb.GetLeft()) > ROI_X1 or
                pcbnew.ToMM(bb.GetBottom()) < ROI_Y0 or pcbnew.ToMM(bb.GetTop()) > ROI_Y1)

# Convert any item's shape on a layer into a list of line segments (x1,y1,x2,y2) + circle/capsule check via polyline approximation (error 0.005mm)
# Even better: KiCad's TransformShapeToPolygon(polySet, layer, clearance=0, error=FromMM(0.01)) converts tracks, vias, pads, zones all to polygons!
# Then distance between two polygons (non-overlapping) = min distance between edges of poly1 and edges of poly2!
# With numpy vectorized segment-to-segment distance, this is 100% exact (to 0.01mm) and runs in < 0.5 seconds!

def poly_to_segments(pset, clip_roi=True):
    segs = []
    for oi in range(pset.OutlineCount()):
        chains = [pset.Outline(oi)] + [pset.Hole(oi, hi) for hi in range(pset.HoleCount(oi))]
        for ch in chains:
            n = ch.PointCount()
            if n < 2:
                continue
            pts = [(pcbnew.ToMM(ch.CPoint(k).x), pcbnew.ToMM(ch.CPoint(k).y)) for k in range(n)]
            for k in range(n):
                x1, y1 = pts[k]
                x2, y2 = pts[(k + 1) % n]
                if clip_roi:
                    if max(x1, x2) < ROI_X0 or min(x1, x2) > ROI_X1 or max(y1, y2) < ROI_Y0 or min(y1, y2) > ROI_Y1:
                        continue
                segs.append((x1, y1, x2, y2))
    return segs

def seg_to_seg_min_dist(A, B):
    """A: (M,4), B: (N,4) -> (min_dist, idx_a, idx_b)"""
    # Point-to-segment distances in both directions (exact for non-intersecting segments)
    # Also check segment intersection? We assume DRC passed (no short), or check bounding boxes.
    ax1, ay1, ax2, ay2 = A[:,0:1], A[:,1:2], A[:,2:3], A[:,3:4]
    bx1, by1, bx2, by2 = B[:,0][None,:], B[:,1][None,:], B[:,2][None,:], B[:,3][None,:]

    def pt_to_seg(px, py, sx1, sy1, sx2, sy2):
        dx = sx2 - sx1
        dy = sy2 - sy1
        len2 = dx*dx + dy*dy
        len2 = np.where(len2 < 1e-12, 1e-12, len2)
        t = ((px - sx1)*dx + (py - sy1)*dy) / len2
        t = np.clip(t, 0.0, 1.0)
        cx = sx1 + t*dx
        cy = sy1 + t*dy
        return np.hypot(px - cx, py - cy)

    d1 = pt_to_seg(ax1, ay1, bx1, by1, bx2, by2)
    d2 = pt_to_seg(ax2, ay2, bx1, by1, bx2, by2)
    d3 = pt_to_seg(bx1, by1, ax1, ay1, ax2, ay2)
    d4 = pt_to_seg(bx2, by2, ax1, ay1, ax2, ay2)
    d = np.minimum(np.minimum(d1, d2), np.minimum(d3, d4))
    idx = np.unravel_index(np.argmin(d), d.shape)
    return float(d[idx]), idx[0], idx[1]

LAYERS = [
    (pcbnew.F_Cu, "F.Cu"),
    (pcbnew.In1_Cu, "In1.Cu"),
    (pcbnew.In2_Cu, "In2.Cu"),
    (pcbnew.B_Cu, "B.Cu"),
]

ERR = pcbnew.FromMM(0.01)

print("=== 全層 絶縁側(ISO) vs 非絶縁側(NON-ISO) 最小銅間隔 ===")
for lid, lname in LAYERS:
    iso_objs = []
    non_iso_objs = []

    def add_item(item, nn, desc):
        ps = pcbnew.SHAPE_POLY_SET()
        item.TransformShapeToPolygon(ps, lid, 0, ERR, pcbnew.ERROR_INSIDE)
        segs = poly_to_segments(ps, clip_roi=True)
        if not segs:
            return
        arr = np.array(segs, dtype=np.float64)
        bb = (arr[:,[0,2]].min(), arr[:,[1,3]].min(), arr[:,[0,2]].max(), arr[:,[1,3]].max())
        (iso_objs if nn in ISO_NETS else non_iso_objs).append((arr, bb, desc))

    for tr in board.GetTracks():
        nn = tr.GetNetname()
        if nn == "" or nn.startswith("unconnected-"):
            continue
        if isinstance(tr, pcbnew.PCB_VIA):
            if tr.IsOnLayer(lid) and bbox_in_roi(tr.GetBoundingBox()):
                p = tr.GetPosition()
                add_item(tr, nn, f"Via({nn})@({pcbnew.ToMM(p.x):.2f},{pcbnew.ToMM(p.y):.2f})")
        else:
            if tr.GetLayer() == lid and bbox_in_roi(tr.GetBoundingBox()):
                s, e = tr.GetStart(), tr.GetEnd()
                add_item(tr, nn, f"Track({nn},w={pcbnew.ToMM(tr.GetWidth()):.2f})@({pcbnew.ToMM(s.x):.2f},{pcbnew.ToMM(s.y):.2f})-({pcbnew.ToMM(e.x):.2f},{pcbnew.ToMM(e.y):.2f})")

    for fp in board.GetFootprints():
        ref = fp.GetReference()
        for pad in fp.Pads():
            if not pad.IsOnLayer(lid):
                continue
            nn = pad.GetNetname()
            if nn == "" or nn.startswith("unconnected-"):
                continue
            if bbox_in_roi(pad.GetBoundingBox()):
                p = pad.GetPosition()
                add_item(pad, nn, f"Pad({ref}.{pad.GetName()}:{nn})@({pcbnew.ToMM(p.x):.2f},{pcbnew.ToMM(p.y):.2f})")

    for z in board.Zones():
        if not z.IsOnLayer(lid) or z.GetIsRuleArea():
            continue
        nn = z.GetNetname()
        if nn == "" or nn.startswith("unconnected-"):
            continue
        polys = z.GetFilledPolysList(lid)
        if polys.OutlineCount() > 0:
            segs = poly_to_segments(polys, clip_roi=True)
            if segs:
                arr = np.array(segs, dtype=np.float64)
                bb = (arr[:,[0,2]].min(), arr[:,[1,3]].min(), arr[:,[0,2]].max(), arr[:,[1,3]].max())
                (iso_objs if nn in ISO_NETS else non_iso_objs).append((arr, bb, f"Zone({nn})"))

    results = []
    for a1, bb1, d1 in iso_objs:
        for a2, bb2, d2 in non_iso_objs:
            if (bb1[2] + 5.0 < bb2[0] or bb2[2] + 5.0 < bb1[0] or
                bb1[3] + 5.0 < bb2[1] or bb2[3] + 5.0 < bb1[1]):
                continue
            dist, ia, ib = seg_to_seg_min_dist(a1, a2)
            if dist < 5.0:
                p1 = ((a1[ia,0]+a1[ia,2])/2, (a1[ia,1]+a1[ia,3])/2)
                p2 = ((a2[ib,0]+a2[ib,2])/2, (a2[ib,1]+a2[ib,3])/2)
                results.append((dist, d1, d2, p1, p2))
    results.sort(key=lambda x: x[0])
    print(f"\n--- {lname} (iso={len(iso_objs)}, non_iso={len(non_iso_objs)}) 最小距離 上位10件 ---")
    for dist, d1, d2, p1, p2 in results[:10]:
        print(f"  {dist:.3f} mm : {d1} [~({p1[0]:.2f},{p1[1]:.2f})] <--> {d2} [~({p2[0]:.2f},{p2[1]:.2f})]")
    if not results:
        print("  (5.0mm未満なし)")

# U6 surrounding tracks/vias
print("\n=== U6 (ISO1044BDR) 直下・近傍 x=[28.0, 34.8], y=[11.0, 17.0] ===")
u6 = board.FindFootprintByReference("U6")
for pad in u6.Pads():
    p = pad.GetPosition()
    print(f"  U6.{pad.GetName()} ({pad.GetNetname()}) @ ({pcbnew.ToMM(p.x):.2f}, {pcbnew.ToMM(p.y):.2f})")

x0, x1, y0, y1 = 28.0, 34.8, 11.0, 17.0
for tr in board.GetTracks():
    if isinstance(tr, pcbnew.PCB_VIA):
        p = tr.GetPosition()
        px, py = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
        if x0 <= px <= x1 and y0 <= py <= y1:
            print(f"  Via {tr.GetNetname()} @ ({px:.2f}, {py:.2f})")
    else:
        s, e = tr.GetStart(), tr.GetEnd()
        sx, sy, ex, ey = pcbnew.ToMM(s.x), pcbnew.ToMM(s.y), pcbnew.ToMM(e.x), pcbnew.ToMM(e.y)
        if (max(sx, ex) >= x0 and min(sx, ex) <= x1 and max(sy, ey) >= y0 and min(sy, ey) <= y1):
            print(f"  Track {board.GetLayerName(tr.GetLayer())} {tr.GetNetname()} w={pcbnew.ToMM(tr.GetWidth()):.2f} ({sx:.2f},{sy:.2f})-({ex:.2f},{ey:.2f})")

# Check CANH/CANL & 12V routing details
print("\n=== CAN関連ネットの配線長・幅・層 ===")
can_nets = ["Net-(JP1-A)", "Net-(JP1-B)", "Net-(JP2-A)", "Net-(JP2-B)",
            "Net-(JP3-A)", "Net-(JP3-B)", "Net-(JP4-A)", "Net-(JP4-B)",
            "Net-(C44-Pad1)", "Net-(U10-IN)", "Net-(U10-OUT)", "Net-(U3-PA11)", "Net-(U3-PA12)"]
for cn in can_nets:
    tracks = [tr for tr in board.GetTracks() if tr.GetNetname() == cn and not isinstance(tr, pcbnew.PCB_VIA)]
    vias = [tr for tr in board.GetTracks() if tr.GetNetname() == cn and isinstance(tr, pcbnew.PCB_VIA)]
    total_len = sum(pcbnew.ToMM(tr.GetLength()) for tr in tracks)
    widths = sorted(set(round(pcbnew.ToMM(tr.GetWidth()), 3) for tr in tracks))
    layers = sorted(set(board.GetLayerName(tr.GetLayer()) for tr in tracks))
    print(f"  {cn:<16s}: len={total_len:6.2f}mm, segs={len(tracks):2d}, vias={len(vias):2d}, w={widths}, layers={layers}")

print("\n=== D6 (ESDCAN24-2BLY) 位置と配線トポロジ ===")
d6 = board.FindFootprintByReference("D6")
for pad in d6.Pads():
    p = pad.GetPosition()
    print(f"  D6.{pad.GetName()} ({pad.GetNetname()}) @ ({pcbnew.ToMM(p.x):.2f}, {pcbnew.ToMM(p.y):.2f})")

for cn in ["Net-(JP1-A)", "Net-(JP2-B)"]:
    print(f"  Tracks on {cn}:")
    for tr in board.GetTracks():
        if tr.GetNetname() == cn:
            if isinstance(tr, pcbnew.PCB_VIA):
                p = tr.GetPosition()
                print(f"    Via @ ({pcbnew.ToMM(p.x):.2f},{pcbnew.ToMM(p.y):.2f})")
            else:
                s, e = tr.GetStart(), tr.GetEnd()
                print(f"    {board.GetLayerName(tr.GetLayer())} w={pcbnew.ToMM(tr.GetWidth()):.2f} ({pcbnew.ToMM(s.x):.2f},{pcbnew.ToMM(s.y):.2f})-({pcbnew.ToMM(e.x):.2f},{pcbnew.ToMM(e.y):.2f}) L={pcbnew.ToMM(tr.GetLength()):.2f}mm")

print("\n=== U6・U10 バイパスコンデンサの距離 ===")
for uref, upin, cref in [("U6", "1", "C39"), ("U6", "1", "C40"), ("U6", "8", "C42"), ("U6", "8", "C41"), ("U10", "1", "C43"), ("U10", "3", "C41")]:
    ufp = board.FindFootprintByReference(uref)
    cfp = board.FindFootprintByReference(cref)
    up = [p for p in ufp.Pads() if p.GetName() == upin][0].GetPosition()
    cp = cfp.GetPosition()
    dist = math.hypot(pcbnew.ToMM(up.x - cp.x), pcbnew.ToMM(up.y - cp.y))
    print(f"  {uref}.{upin} -> {cref}: 直線距離 {dist:.2f} mm")
