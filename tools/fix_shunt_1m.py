"""シャントを 0.5mΩ → 1mΩ、CSA を 40倍 → 20倍にする（2026-12-03）。KiCad 10付属のpythonで実行。

- R11・R13・R15: RLM25FEGMR50M（C710260）→ RLP25FEGR001（C459678、3W ±50ppm）。TA-I の RLP25 の 4mΩ以下の推奨ランドは
  a=4.0・b=3.1・間 L=1.3mm（仕様書 TRLP-250S008L 6章）で、今の専用ランド（3.1×4.0mm、中心間4.4mm）と同じなので足跡は変えない
- U2 の 32番（GAIN）: DVDD（40倍）→ 開放（Hi-Z、20倍）。DVDD へ行っていた線を消す
- 放熱ビア: シャントの SP 側（低側のソースの銅）は今までビアが0本だった。シャントの下の辺と低側FETのピンの間
  （y≈53.2〜54.2）にビアの列を打ち、裏面に同じ網のベタ（優先度5）を置いて熱を裏へ逃がす。C相の GND 側にも空きがあるので足す。
  ビアはパッドの外（パッドの縁から0.15mm以上）、他の網の物から0.25mm以上、ビアどうしは中心間0.9mm以上（tools/build 外の候補探しと同じ条件）
"""
import os

import numpy as np
import pcbnew
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
MM = pcbnew.FromMM
T = lambda v: v / 1e6
R = 0.25

b = pcbnew.LoadBoard(PCB)

# --- 部品の値
for ref in ("R11", "R13", "R15"):
    f = b.FindFootprintByReference(ref)
    f.SetValue("1m")
    for fl in f.GetFields():
        if fl.GetName() == "MPN":
            fl.SetText("RLP25FEGR001")
        elif fl.GetName() == "LCSC":
            fl.SetText("C459678")

# --- GAIN を開放
u2 = b.FindFootprintByReference("U2")
p32 = [p for p in u2.Pads() if p.GetNumber() == "32"][0]
dvdd = p32.GetNetname()
gone = {((47.8, 23.3), (48.7, 23.3)), ((48.7, 23.3), (49.0, 23.0)), ((49.0, 21.3), (49.0, 23.0))}
n = 0
for t in list(b.GetTracks()):
    if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() == dvdd:
        k = tuple(sorted([(round(T(t.GetStart().x), 3), round(T(t.GetStart().y), 3)), (round(T(t.GetEnd().x), 3), round(T(t.GetEnd().y), 3))]))
        if k in gone:
            b.Delete(t)
            n += 1
assert n == 3, n
nc = b.FindNet("unconnected-(U2-GAIN-Pad32)")    # 回路図の no_connect の網の名前（DRCの回路図との照合に合わせる）
if nc is None:
    nc = pcbnew.NETINFO_ITEM(b, "unconnected-(U2-GAIN-Pad32)")
    b.Add(nc)
p32.SetNet(nc)


# --- 放熱ビア
def fills(net, L):
    out = []
    for z in b.Zones():
        if z.GetNetname() != net or not z.IsOnLayer(L):
            continue
        fp = z.GetFilledPolysList(L)
        for i in range(fp.OutlineCount()):
            o = fp.Outline(i)
            out.append(Polygon([(T(o.CPoint(k).x), T(o.CPoint(k).y)) for k in range(o.PointCount())]).buffer(0))
    return unary_union(out)


def padpoly(pd, L):
    ps = pcbnew.SHAPE_POLY_SET()
    pd.TransformShapeToPolygon(ps, L, 0, 5000, pcbnew.ERROR_INSIDE)
    return unary_union([Polygon([(T(ps.Outline(i).CPoint(k).x), T(ps.Outline(i).CPoint(k).y)) for k in range(ps.Outline(i).PointCount())])
                        for i in range(ps.OutlineCount())])


def candidates(net, c, rad=4.5):
    cu = fills(net, pcbnew.F_Cu).intersection(c.buffer(rad))
    obs = []
    for ff in b.Footprints():
        for q in ff.Pads():
            for L in (pcbnew.F_Cu, pcbnew.B_Cu):
                if q.IsOnLayer(L):
                    g = padpoly(q, L)
                    if g.distance(c) < 7:
                        obs.append(g.buffer(R + 0.15))
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            p = Point(T(t.GetPosition().x), T(t.GetPosition().y))
            if p.distance(c) < 7:
                obs.append(p.buffer(T(t.GetWidth(pcbnew.F_Cu)) / 2 + R + (0.3 if t.GetNetname() == net else 0.25)))
        elif t.GetNetname() != net:
            g = LineString([(T(t.GetStart().x), T(t.GetStart().y)), (T(t.GetEnd().x), T(t.GetEnd().y))])
            if g.distance(c) < 7:
                obs.append(g.buffer(T(t.GetWidth()) / 2 + R + 0.25))
    ok = cu.buffer(-R - 0.05).difference(unary_union(obs))
    pts = []
    for y in np.arange(c.y - rad, c.y + rad, 0.05):
        for x in np.arange(c.x - rad, c.x + rad, 0.05):
            p = Point(x, y)
            if ok.contains(p) and all(p.distance(q) >= 0.9 for q in pts):
                pts.append(p)
    return [(round(p.x, 2), round(p.y, 2)) for p in pts]


def add_via(net, x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(0.5))
    v.SetDrill(MM(0.3))
    v.SetNet(b.FindNet(net))
    b.Add(v)


tmpl = [z for z in b.Zones() if z.GetNetname() == "VBUS" and z.IsOnLayer(pcbnew.B_Cu)][0]
report = []
for ref in ("R11", "R13", "R15"):
    f = b.FindFootprintByReference(ref)
    for pd in f.Pads():
        net = pd.GetNetname()
        c = Point(T(pd.GetPosition().x), T(pd.GetPosition().y))
        pts = candidates(net, c)
        if net != "GND":
            # SP側はシャントの下の辺と低側FETのピンの間の列だけ（上へ出すと裏の帯が検出線の対の脇へ伸びる。B相で確認）
            pts = [(x, y) for x, y in pts if y > c.y + 2.0]
        for x, y in pts:
            add_via(net, x, y)
        if pts and net != "GND":
            # 裏面に同じ網のベタ（ビアの列を0.8mm囲む帯）。GND（優先度0）より上、他の網の線は充填が避ける
            g = unary_union([Point(x, y).buffer(0.8) for x, y in pts]).convex_hull
            z = pcbnew.Cast_to_ZONE(tmpl.Duplicate(False)) if hasattr(pcbnew, "Cast_to_ZONE") else tmpl.Duplicate(False).Cast()
            z.SetNet(b.FindNet(net))
            z.SetAssignedPriority(5)
            z.SetZoneName("SHUNT_SP_B")
            o = z.Outline()
            o.RemoveAllContours()
            o.NewOutline()
            for x, y in list(g.exterior.coords)[:-1]:
                o.Append(MM(x), MM(y))
            b.Add(z)
        report.append((ref, pd.GetNumber(), net, len(pts)))

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
for r in report:
    print("%s.%s %s: ビア %d 本" % r)
