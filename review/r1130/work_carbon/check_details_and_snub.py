import os
import re
import math
import subprocess
import pcbnew
from shapely.geometry import Polygon, Point, LineString
from shapely.ops import unary_union

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")
LT_DIR = os.path.join(WORK, "lt_run")
LTSPICE = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")

board = pcbnew.LoadBoard(PCB_PATH)

out = []
out.append("=== 1. 5V降圧周辺 (U2, C14, D3, L1, C17, C18, R39) の実座標・パッド距離 ===")
refs_buck = ["U2", "C14", "C13", "C12", "D3", "L1", "C17", "C18", "R9", "R10", "R39", "D2", "U1", "U10", "C41", "C42"]
fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
for r in refs_buck:
    if r not in fps:
        continue
    fp = fps[r]
    pos = fp.GetPosition()
    pads_s = []
    for p in fp.Pads():
        pn = p.GetNumber()
        if r == "U2" and pn not in ("46", "47", "48", "1", "2", "3", "4", "5", "7", "28", "29", "49"):
            continue
        pp = p.GetPosition()
        pads_s.append(f"{pn}({ p.GetNetname() }):({pcbnew.ToMM(pp.x):.2f},{pcbnew.ToMM(pp.y):.2f})")
    out.append(f"  {r:4s} at ({pcbnew.ToMM(pos.x):.2f},{pcbnew.ToMM(pos.y):.2f}): " + ", ".join(pads_s))

# U2.47 (VIN) to C14.1, C14.2 to U2.46 (BGND) / GND vias
u2_47 = [p for p in fps["U2"].Pads() if p.GetNumber() == "47"][0].GetPosition()
u2_46 = [p for p in fps["U2"].Pads() if p.GetNumber() == "46"][0].GetPosition()
u2_01 = [p for p in fps["U2"].Pads() if p.GetNumber() == "1"][0].GetPosition()
c14_1 = [p for p in fps["C14"].Pads() if p.GetNumber() == "1"][0].GetPosition()
c14_2 = [p for p in fps["C14"].Pads() if p.GetNumber() == "2"][0].GetPosition()
d3_2  = [p for p in fps["D3"].Pads() if p.GetNumber() == "2"][0].GetPosition()
d3_1  = [p for p in fps["D3"].Pads() if p.GetNumber() == "1"][0].GetPosition()
out.append(f"  Dist U2.47(VIN) <-> C14.1(VBUS): {math.hypot(pcbnew.ToMM(u2_47.x-c14_1.x), pcbnew.ToMM(u2_47.y-c14_1.y)):.2f} mm")
out.append(f"  Dist U2.46(BGND)<-> C14.2(GND) : {math.hypot(pcbnew.ToMM(u2_46.x-c14_2.x), pcbnew.ToMM(u2_46.y-c14_2.y)):.2f} mm")
out.append(f"  Dist U2.1(SW)   <-> D3.1(K)    : {math.hypot(pcbnew.ToMM(u2_01.x-d3_1.x), pcbnew.ToMM(u2_01.y-d3_1.y)):.2f} mm")
out.append(f"  Dist C14.2(GND) <-> D3.2(GND)  : {math.hypot(pcbnew.ToMM(c14_2.x-d3_2.x), pcbnew.ToMM(c14_2.y-d3_2.y)):.2f} mm")

out.append("\n=== 2. CAN 12V素通し [Net-(U10-IN)] および +5V の全トラック明細 ===")
for target_net in ["Net-(U10-IN)", "+5V", "Net-(U10-OUT)"]:
    out.append(f"  [{target_net}]")
    by_w = {}
    segs = []
    for t in board.GetTracks():
        if t.GetNetname() != target_net:
            continue
        if t.GetClass() == "PCB_VIA":
            vp = t.GetPosition()
            segs.append(f"    VIA ({pcbnew.ToMM(vp.x):.2f},{pcbnew.ToMM(vp.y):.2f}) dr={pcbnew.ToMM(t.GetDrillValue()):.2f}")
        else:
            w = round(pcbnew.ToMM(t.GetWidth()), 3)
            ln = pcbnew.ToMM(t.GetLength())
            by_w[w] = by_w.get(w, 0.0) + ln
            s, e = t.GetStart(), t.GetEnd()
            segs.append(f"    {board.GetLayerName(t.GetLayer()):5s} w={w:.2f} len={ln:5.2f} ({pcbnew.ToMM(s.x):.2f},{pcbnew.ToMM(s.y):.2f})->({pcbnew.ToMM(e.x):.2f},{pcbnew.ToMM(e.y):.2f})")
    out.append(f"    Summary by width: {by_w}")
    for s in segs[:30]:
        out.append(s)

# Also print J8/J9 pad 4,5 positions to trace J8 <-> J9 12V daisy-chain path!
for r in ["J8", "J9", "U10", "C41"]:
    if r in fps:
        fp = fps[r]
        ps = [f"{p.GetNumber()}({p.GetNetname()}):({pcbnew.ToMM(p.GetPosition().x):.2f},{pcbnew.ToMM(p.GetPosition().y):.2f})" for p in fp.Pads() if p.GetNetname() in ("Net-(U10-IN)", "GND_ISO")]
        out.append(f"  {r} pads: " + ", ".join(ps))

out.append("\n=== 3. NTC HV クリアランス検証 (NTC_A/B/C vs Power/Gate nets) ===")
ntc_nets = {"/パワー段/NTC_A", "/パワー段/NTC_B", "/パワー段/NTC_C"}
hv_nets = {
    "VBUS", "Net-(J1-Pin_2)", "Net-(J2-Pin_1)", "Net-(J3-Pin_1)", "Net-(J4-Pin_1)",
    "Net-(C45-Pad2)", "Net-(C46-Pad2)", "Net-(C47-Pad2)",
    "Net-(Q1-G)", "Net-(Q3-G)", "Net-(Q5-G)", "Net-(D7-K)", "Net-(D8-K)", "Net-(D9-K)",
    "Net-(C51-Pad1)", "Net-(C52-Pad1)", "Net-(C53-Pad1)", "Net-(C54-Pad1)", "Net-(C55-Pad1)", "Net-(C56-Pad1)"
}

def shape_to_poly(sh):
    polys = []
    for i in range(sh.OutlineCount()):
        ol = sh.Outline(i)
        pts = [(pcbnew.ToMM(ol.CPoint(k).x), pcbnew.ToMM(ol.CPoint(k).y)) for k in range(ol.PointCount())]
        if len(pts) >= 3:
            p = Polygon(pts)
            if not p.is_valid:
                p = p.buffer(0)
            polys.append(p)
    return unary_union(polys) if polys else Polygon()

for lid, lname in [(pcbnew.F_Cu, "F.Cu"), (pcbnew.In1_Cu, "In1.Cu"), (pcbnew.In2_Cu, "In2.Cu"), (pcbnew.B_Cu, "B.Cu")]:
    ntc_geoms = []
    hv_geoms = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if not p.IsOnLayer(lid):
                continue
            nn = p.GetNetname()
            if nn in ntc_nets or nn in hv_nets:
                sps = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(sps, lid, 0, pcbnew.FromMM(0.005))
                g = shape_to_poly(sps)
                if nn in ntc_nets:
                    ntc_geoms.append((nn, f"Pad {fp.GetReference()}.{p.GetNumber()}", g))
                else:
                    hv_geoms.append((nn, f"Pad {fp.GetReference()}.{p.GetNumber()}", g))
    for t in board.GetTracks():
        nn = t.GetNetname()
        if nn not in ntc_nets and nn not in hv_nets:
            continue
        if t.GetClass() == "PCB_VIA":
            vp = t.GetPosition()
            g = Point(pcbnew.ToMM(vp.x), pcbnew.ToMM(vp.y)).buffer(pcbnew.ToMM(t.GetWidth(lid))/2.0, resolution=16)
            desc = f"Via({pcbnew.ToMM(vp.x):.2f},{pcbnew.ToMM(vp.y):.2f})"
        else:
            if t.GetLayer() != lid:
                continue
            s, e = t.GetStart(), t.GetEnd()
            g = LineString([(pcbnew.ToMM(s.x), pcbnew.ToMM(s.y)), (pcbnew.ToMM(e.x), pcbnew.ToMM(e.y))]).buffer(pcbnew.ToMM(t.GetWidth())/2.0, resolution=8)
            desc = f"Trk({pcbnew.ToMM(s.x):.1f},{pcbnew.ToMM(s.y):.1f})"
        if nn in ntc_nets:
            ntc_geoms.append((nn, desc, g))
        else:
            hv_geoms.append((nn, desc, g))
    for z in board.Zones():
        if not z.IsOnLayer(lid):
            continue
        nn = z.GetNetname()
        if nn in hv_nets:
            g = shape_to_poly(z.Outline())
            # FilledPolysList
            fp_poly = z.GetFilledPolysList(lid)
            g = shape_to_poly(fp_poly)
            if not g.is_empty:
                hv_geoms.append((nn, f"Zone({nn})", g))
    min_d = 999.0
    min_pair = ""
    for n1, d1, g1 in ntc_geoms:
        if g1.is_empty:
            continue
        for n2, d2, g2 in hv_geoms:
            if g2.is_empty:
                continue
            dist = g1.distance(g2)
            if dist < min_d:
                min_d = dist
                min_pair = f"{n1}[{d1}] <-> {n2}[{d2}]"
    out.append(f"  {lname:6s}: min_clearance = {min_d:.3f} mm ({min_pair})")

with open(os.path.join(WORK, "details_pcb_out.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
print("\n".join(out))
