import os
import math
import pcbnew
from shapely.geometry import Polygon, Point, LineString
from shapely.ops import unary_union

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")

board = pcbnew.LoadBoard(PCB_PATH)
fps = {fp.GetReference(): fp for fp in board.GetFootprints()}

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

out = []
out.append("=== 1. U6 (ISO1044BDR) ピン座標・絶縁バリアクリアランス・デカップリング配線 ===")
u6 = fps["U6"]
for p in u6.Pads():
    pp = p.GetPosition()
    out.append(f"  U6.{p.GetNumber()} ({p.GetNetname():15s}): ({pcbnew.ToMM(pp.x):.2f}, {pcbnew.ToMM(pp.y):.2f})")
for c in ["C39", "C42", "C41", "C43"]:
    fp = fps[c]
    ps = [f"{p.GetNumber()}({p.GetNetname()}):({pcbnew.ToMM(p.GetPosition().x):.2f},{pcbnew.ToMM(p.GetPosition().y):.2f})" for p in fp.Pads()]
    out.append(f"  {c:4s}: " + ", ".join(ps))

# Measure minimum copper gap between GND_ISO side nets and non-ISO nets across ALL 4 layers!
iso_nets = {"GND_ISO", "Net-(U10-IN)", "Net-(U10-OUT)", "Net-(JP1-A)", "Net-(JP1-B)", "Net-(JP2-A)", "Net-(JP2-B)",
            "Net-(JP3-A)", "Net-(JP3-B)", "Net-(JP4-A)", "Net-(JP4-B)", "Net-(C44-Pad1)"}

for lid, lname in [(pcbnew.F_Cu, "F.Cu"), (pcbnew.In1_Cu, "In1.Cu"), (pcbnew.In2_Cu, "In2.Cu"), (pcbnew.B_Cu, "B.Cu")]:
    g_iso = []
    g_pri = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if not p.IsOnLayer(lid):
                continue
            nn = p.GetNetname()
            if not nn or nn.startswith("unconnected"):
                continue
            sps = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(sps, lid, 0, pcbnew.FromMM(0.005))
            poly = shape_to_poly(sps)
            if nn in iso_nets:
                g_iso.append((f"{fp.GetReference()}.{p.GetNumber()}({nn})", poly))
            else:
                g_pri.append((f"{fp.GetReference()}.{p.GetNumber()}({nn})", poly))
    for t in board.GetTracks():
        nn = t.GetNetname()
        if not nn:
            continue
        if t.GetClass() == "PCB_VIA":
            vp = t.GetPosition()
            poly = Point(pcbnew.ToMM(vp.x), pcbnew.ToMM(vp.y)).buffer(pcbnew.ToMM(t.GetWidth(lid))/2.0, resolution=12)
            desc = f"Via({pcbnew.ToMM(vp.x):.1f},{pcbnew.ToMM(vp.y):.1f})"
        else:
            if t.GetLayer() != lid:
                continue
            s, e = t.GetStart(), t.GetEnd()
            poly = LineString([(pcbnew.ToMM(s.x), pcbnew.ToMM(s.y)), (pcbnew.ToMM(e.x), pcbnew.ToMM(e.y))]).buffer(pcbnew.ToMM(t.GetWidth())/2.0, resolution=8)
            desc = f"Trk({nn})"
        if nn in iso_nets:
            g_iso.append((desc, poly))
        else:
            g_pri.append((desc, poly))
    for z in board.Zones():
        if not z.IsOnLayer(lid):
            continue
        nn = z.GetNetname()
        poly = shape_to_poly(z.GetFilledPolysList(lid))
        if poly.is_empty:
            continue
        if nn in iso_nets:
            g_iso.append((f"Zone({nn})", poly))
        else:
            g_pri.append((f"Zone({nn})", poly))
    min_d = 999.0
    min_pair = ""
    u_iso = unary_union([p for _, p in g_iso])
    u_pri = unary_union([p for _, p in g_pri])
    min_d = u_iso.distance(u_pri)
    # Also find closest pair if < 5mm
    for d1, p1 in g_iso:
        if p1.distance(u_pri) <= min_d + 0.05:
            for d2, p2 in g_pri:
                dd = p1.distance(p2)
                if dd < min_d + 0.001:
                    min_d = dd
                    min_pair = f"{d1} <-> {d2}"
    out.append(f"  Isolation gap [{lname:6s}]: min = {min_d:.3f} mm ({min_pair})")

# Also check BATT- [Net-(J1-Pin_2)] to GND minimum gap on all 4 layers!
out.append("\n=== 2. BATT- [Net-(J1-Pin_2)] <-> 他ネット(GND等) の全層最小クリアランス ===")
for lid, lname in [(pcbnew.F_Cu, "F.Cu"), (pcbnew.In1_Cu, "In1.Cu"), (pcbnew.In2_Cu, "In2.Cu"), (pcbnew.B_Cu, "B.Cu")]:
    g_bm, g_oth = [], []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if not p.IsOnLayer(lid):
                continue
            nn = p.GetNetname()
            if not nn or nn.startswith("unconnected"):
                continue
            sps = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(sps, lid, 0, pcbnew.FromMM(0.005))
            poly = shape_to_poly(sps)
            if nn == "Net-(J1-Pin_2)":
                g_bm.append((f"{fp.GetReference()}.{p.GetNumber()}", poly))
            elif fp.GetReference() != "Q7":  # exclude Q7 internal S-D pad spacing
                g_oth.append((f"{fp.GetReference()}.{p.GetNumber()}({nn})", poly))
    for t in board.GetTracks():
        nn = t.GetNetname()
        if not nn:
            continue
        if t.GetClass() == "PCB_VIA":
            vp = t.GetPosition()
            poly = Point(pcbnew.ToMM(vp.x), pcbnew.ToMM(vp.y)).buffer(pcbnew.ToMM(t.GetWidth(lid))/2.0, resolution=12)
            desc = f"Via({pcbnew.ToMM(vp.x):.1f},{pcbnew.ToMM(vp.y):.1f},{nn})"
        else:
            if t.GetLayer() != lid:
                continue
            s, e = t.GetStart(), t.GetEnd()
            poly = LineString([(pcbnew.ToMM(s.x), pcbnew.ToMM(s.y)), (pcbnew.ToMM(e.x), pcbnew.ToMM(e.y))]).buffer(pcbnew.ToMM(t.GetWidth())/2.0, resolution=8)
            desc = f"Trk({nn})"
        if nn == "Net-(J1-Pin_2)":
            g_bm.append((desc, poly))
        else:
            g_oth.append((desc, poly))
    for z in board.Zones():
        if not z.IsOnLayer(lid):
            continue
        nn = z.GetNetname()
        poly = shape_to_poly(z.GetFilledPolysList(lid))
        if poly.is_empty:
            continue
        if nn == "Net-(J1-Pin_2)":
            g_bm.append((f"Zone(BATT-)", poly))
        else:
            g_oth.append((f"Zone({nn})", poly))
    ub = unary_union([p for _, p in g_bm])
    uo = unary_union([p for _, p in g_oth])
    out.append(f"  BATT- gap [{lname:6s}]: min = {ub.distance(uo):.3f} mm")

# Check crystal Y1 distance to power/high-dv/dt nets
out.append("\n=== 3. 水晶 Y1 (PF0/PF1) とスイッチング/電源線の最小距離 ===")
y1 = fps["Y1"]
y1_pos = y1.GetPosition()
out.append(f"  Y1 at ({pcbnew.ToMM(y1_pos.x):.2f}, {pcbnew.ToMM(y1_pos.y):.2f})")
xtal_nets = {"Net-(U3-PF0)", "Net-(U3-PF1)"}
noisy_nets = {"VBUS", "+5V", "Net-(D3-K)", "Net-(J4-Pin_1)", "/パワー段/PWM_AH", "/パワー段/PWM_CH"}
for lid, lname in [(pcbnew.F_Cu, "F.Cu"), (pcbnew.In1_Cu, "In1.Cu"), (pcbnew.In2_Cu, "In2.Cu"), (pcbnew.B_Cu, "B.Cu")]:
    gx, gn = [], []
    for t in board.GetTracks():
        if t.GetClass() != "PCB_VIA" and t.GetLayer() != lid:
            continue
        nn = t.GetNetname()
        if nn in xtal_nets or nn in noisy_nets:
            if t.GetClass() == "PCB_VIA":
                vp = t.GetPosition()
                poly = Point(pcbnew.ToMM(vp.x), pcbnew.ToMM(vp.y)).buffer(0.25)
            else:
                s, e = t.GetStart(), t.GetEnd()
                poly = LineString([(pcbnew.ToMM(s.x), pcbnew.ToMM(s.y)), (pcbnew.ToMM(e.x), pcbnew.ToMM(e.y))]).buffer(pcbnew.ToMM(t.GetWidth())/2.0)
            if nn in xtal_nets:
                gx.append((nn, poly))
            else:
                gn.append((nn, poly))
    if gx and gn:
        ux = unary_union([p for _, p in gx])
        un = unary_union([p for _, p in gn])
        out.append(f"  Y1 trace <-> noisy nets [{lname:6s}]: {ux.distance(un):.2f} mm")

with open(os.path.join(WORK, "iso_pins_out.txt"), "w", encoding="utf-8") as f:
    out.append("\n=== 4. U6 (ISO1044BDR) 直下を横切る +5V トラックの全座標 ===")
    for t in board.GetTracks():
        if t.GetNetname() == "+5V" and t.GetClass() != "PCB_VIA":
            s, e = t.GetStart(), t.GetEnd()
            sx, sy, ex, ey = pcbnew.ToMM(s.x), pcbnew.ToMM(s.y), pcbnew.ToMM(e.x), pcbnew.ToMM(e.y)
            if min(sx, ex) < 52.0:
                out.append(f"  {board.GetLayerName(t.GetLayer())} w={pcbnew.ToMM(t.GetWidth()):.2f} ({sx:.2f},{sy:.2f}) -> ({ex:.2f},{ey:.2f})")
    f.write("\n".join(out) + "\n")
print("\n".join(out))
