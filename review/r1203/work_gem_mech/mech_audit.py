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
print("1. MOUNTING HOLES (H1-H4) CLEARANCE")
print("============================================================")
for h_ref in ["H1", "H2", "H3", "H4"]:
    fp = fps[h_ref]
    hx, hy = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
    # Check nearest footprints (pads and Fab)
    near_pads = []
    near_fabs = []
    for ref, ofp in fps.items():
        if ref == h_ref:
            continue
        for p in ofp.Pads():
            bb = box_mm(p.GetBoundingBox())
            d = box_dist((hx, hy, hx, hy), bb)
            near_pads.append((d, ref, p.GetNumber(), p.GetNetname(), bb))
        fb = get_layer_bbox(ofp, pcbnew.F_Fab)
        if fb:
            d = box_dist((hx, hy, hx, hy), fb)
            near_fabs.append((d, ref, ofp.GetValue(), fb))
    near_pads.sort()
    near_fabs.sort()
    print(f"\n{h_ref} at ({hx:.2f}, {hy:.2f}), drill=3.2mm (R=1.6mm; M3 head R=2.75-3.0mm; washer R=3.5mm):")
    print("  Nearest pads (center-to-pad-edge):")
    seen = set()
    for d, ref, pnum, net, bb in near_pads:
        if ref in seen: continue
        seen.add(ref)
        print(f"    {d:5.2f} mm : {ref}.{pnum} ({net}) bbox=({bb[0]:.2f},{bb[1]:.2f})-({bb[2]:.2f},{bb[3]:.2f})")
        if len(seen) >= 5: break
    print("  Nearest F.Fab bodies (center-to-body-edge):")
    for d, ref, val, fb in near_fabs[:5]:
        print(f"    {d:5.2f} mm : {ref} ({val}) fab=({fb[0]:.2f},{fb[1]:.2f})-({fb[2]:.2f},{fb[3]:.2f})")

    # Nearest tracks & vias
    near_cu = []
    for t in board.GetTracks():
        if isinstance(t, pcbnew.PCB_VIA):
            vx, vy = mm(t.GetPosition().x), mm(t.GetPosition().y)
            r = mm(t.GetWidth(pcbnew.F_Cu)) / 2.0
            d = math.hypot(vx - hx, vy - hy) - r
            near_cu.append((d, f"Via({vx:.2f},{vy:.2f}) net={t.GetNetname()}"))
        else:
            # approx segment distance
            p1, p2 = t.GetStart(), t.GetEnd()
            x1, y1, x2, y2 = mm(p1.x), mm(p1.y), mm(p2.x), mm(p2.y)
            dx, dy = x2 - x1, y2 - y1
            l2 = dx*dx + dy*dy
            u = 0.0 if l2 == 0 else max(0.0, min(1.0, ((hx-x1)*dx + (hy-y1)*dy)/l2))
            px, py = x1 + u*dx, y1 + u*dy
            d = math.hypot(px - hx, py - hy) - mm(t.GetWidth())/2.0
            near_cu.append((d, f"Track({board.GetLayerName(t.GetLayer())}) net={t.GetNetname()}"))
    near_cu.sort()
    print("  Nearest Tracks/Vias:")
    for d, desc in near_cu[:3]:
        print(f"    {d:5.2f} mm : {desc}")

print("\n============================================================")
print("2. CONNECTORS, JUMPERS, SWITCHES, TALL PARTS SUMMARY")
print("============================================================")
key_refs = ["J1", "J2", "J3", "J4", "J5", "J6", "J7", "J8", "J9", "JP1", "JP2", "JP3", "JP4", "SW1", "C1", "C2", "C3", "L1", "U10"]
for ref in key_refs:
    fp = fps[ref]
    x, y = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
    rot = fp.GetOrientationDegrees()
    fb = get_layer_bbox(fp, pcbnew.F_Fab)
    sb = get_layer_bbox(fp, pcbnew.F_SilkS)
    cb = get_layer_bbox(fp, pcbnew.F_CrtYd)
    pb = get_pad_bbox(fp)
    print(f"\n{ref} ({fp.GetValue()}) fp={fp.GetFPID().GetLibItemName()} pos=({x:.2f},{y:.2f}) rot={rot:.1f}")
    if fb: print(f"  F.Fab  : x=[{fb[0]:.2f}, {fb[2]:.2f}] y=[{fb[1]:.2f}, {fb[3]:.2f}] (W={fb[2]-fb[0]:.2f}, H={fb[3]-fb[1]:.2f})")
    if sb: print(f"  F.Silk : x=[{sb[0]:.2f}, {sb[2]:.2f}] y=[{sb[1]:.2f}, {sb[3]:.2f}]")
    if cb: print(f"  F.CrtYd: x=[{cb[0]:.2f}, {cb[2]:.2f}] y=[{cb[1]:.2f}, {cb[3]:.2f}]")
    if pb: print(f"  Pads   : x=[{pb[0]:.2f}, {pb[2]:.2f}] y=[{pb[1]:.2f}, {pb[3]:.2f}]")
    # Print pads for connectors & jumpers
    if ref.startswith(("J", "JP", "SW")) and not ref in ("J2", "J3", "J4"):
        for p in sorted(fp.Pads(), key=lambda p: (p.GetNumber() == "", p.GetNumber())):
            px, py = mm(p.GetPosition().x), mm(p.GetPosition().y)
            ds = p.GetDrillSize()
            ps = p.GetSize()
            tstr = {pcbnew.PAD_ATTRIB_PTH:"PTH", pcbnew.PAD_ATTRIB_NPTH:"NPTH", pcbnew.PAD_ATTRIB_SMD:"SMD"}.get(p.GetAttribute(), "?")
            print(f"    pin {p.GetNumber():3s} [{tstr}] ({px:6.2f},{py:6.2f}) drill={mm(ds.x):.2f}x{mm(ds.y):.2f} pad={mm(ps.x):.2f}x{mm(ps.y):.2f} zc={p.GetLocalZoneConnection()} net={p.GetNetname()}")

print("\n============================================================")
print("3. HAND-SOLDER PARTS: NEAREST SMD & THERMAL RELIEF CHECK")
print("============================================================")
hand_refs = ["J1", "J2", "J3", "J4", "J5", "J6", "J7", "J8", "J9", "JP1", "JP2", "JP3", "JP4"]
zones = list(board.Zones())
for ref in hand_refs:
    fp = fps[ref]
    # Find nearest SMD footprints
    hb = get_pad_bbox(fp)
    hfb = get_layer_bbox(fp, pcbnew.F_Fab) or hb
    near = []
    for oref, ofp in fps.items():
        if oref == ref or oref.startswith("H") or oref.startswith("TP"):
            continue
        # check if SMD
        if all(p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD for p in ofp.Pads()):
            ob = get_pad_bbox(ofp)
            ofb = get_layer_bbox(ofp, pcbnew.F_Fab) or ob
            if ob and hb:
                d_pad = box_dist(hb, ob)
                d_body = box_dist(hfb, ofb) if (hfb and ofb) else 999
                if min(d_pad, d_body) < 3.0:
                    near.append((min(d_pad, d_body), d_pad, d_body, oref, ofp.GetValue(), mm(ofp.GetPosition().x), mm(ofp.GetPosition().y)))
    near.sort()
    print(f"\n{ref} ({fp.GetValue()}):")
    print("  Nearest SMDs (<3.0mm):")
    for m, dp, db, oref, oval, ox, oy in near[:6]:
        print(f"    pad_d={dp:4.2f}mm body_d={db:4.2f}mm : {oref} ({oval}) at ({ox:.2f},{oy:.2f})")
    
    # Check zone connection for PTH pads
    zone_hits = []
    for p in fp.Pads():
        if p.GetAttribute() != pcbnew.PAD_ATTRIB_PTH:
            continue
        pnet = p.GetNetname()
        if not pnet:
            continue
        # check which zones have same net and overlap pad
        ppos = p.GetPosition()
        hit_layers = []
        for z in zones:
            if z.GetNetname() == pnet and not z.GetIsRuleArea():
                if z.HitTestFilledArea(z.GetLayer(), ppos):
                    zconn = z.GetPadConnection()
                    # Effective connection
                    lzc = p.GetLocalZoneConnection()
                    eff = lzc if lzc != pcbnew.ZONE_CONNECTION_INHERITED else zconn
                    eff_str = {0:"NONE", 1:"THERMAL", 2:"FULL", 3:"THT_THERMAL"}.get(eff, str(eff))
                    hit_layers.append(f"{board.GetLayerName(z.GetLayer())}({eff_str})")
        if hit_layers:
            zone_hits.append((p.GetNumber(), pnet, hit_layers))
    if zone_hits:
        print("  PTH pads connected to copper zones:")
        seen_p = set()
        for pnum, pnet, hl in zone_hits:
            k = (pnum, pnet, tuple(hl))
            if k in seen_p: continue
            seen_p.add(k)
            print(f"    pin {pnum:3s} ({pnet:15s}): {', '.join(hl)}")
