"""route_ctrl.py の後の仕上げ（2026-11-28、KiCad 10付属のpythonで実行）。何度実行しても同じ結果。

1. In2のVBUSのベタのうち、裏面の束（ゲート・検出線）の真下をGNDにする。
2. gen_pcb.py で後から変えた所（スナバのC–R間の線0.9mm）を、配線を引き直さずに今の基板へ入れる。

  <KiCad>/bin/python tools/route_ctrl.py   → kicad/pancake.kicad_pcb
  <KiCad>/bin/python tools/post_route.py   → 同じファイルを上書き

裏面のすぐ上の層はIn2（約0.2mm）で、束の下はVBUSのベタだった。戻り電流がVBUS（スイッチングで揺れる）を流れないように、
束の線の外側0.5mmまでをGNDのゾーン（VBUSより優先度が上）にし、上下を既存のIn2のGND（y<35.6 と y>49.7）へつなぐ。
VBUSのベタは束で分かれるが、各片は表面のVBUSバーとビアでつながっている。
"""
import os
import re

import pcbnew
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
NAME = "IN2_BUNDLE_GND"
MARGIN = 0.5    # 0.8・0.3と比べてVBUSの抵抗はほぼ同じ（束をまたぐ断面は表面のバーで決まる）。A相の検出線がVBUSの上を通る長さは0.8より短い
BUNDLE = re.compile(r"Q\d-G|D[789]-K|U2-S[PNO]|U2-VDRAIN|J[234]-Pin_1|NTC")    # D7〜D9-K = 低側のゲート（2026-11-29〜）
DY = 5.0    # gen_pcb.py と同じ（2026-11-29 H=68→73mm）
# gen_pcb.py の VBUS_IN2 と同じ
VBUS_IN2 = Polygon([(33.6, 17), (42.4, 17), (42.4, 27), (41, 27), (41, 36 + DY), (70.6, 36 + DY), (70.6, 44.2 + DY), (65.4, 44.2 + DY), (65.4, 49.2 + DY),
                    (11, 49.2 + DY), (11, 48.4 + DY), (.8, 48.4 + DY), (.8, 41.8 + DY), (19.8, 41.8 + DY), (19.8, 31 + DY), (33.6, 31 + DY)])
MM = pcbnew.FromMM

b = pcbnew.LoadBoard(PCB)
tracks = list(b.GetTracks())
# スナバのC–R間の線（gen_pcb.py で0.9mmにした。route_ctrl.py を回し直さずに今の基板へ反映する）
for t in tracks:
    if t.Type() == pcbnew.PCB_TRACE_T and re.fullmatch(r"Net-\(C5[1-6]-Pad1\)", t.GetNetname()):
        t.SetWidth(MM(0.9))
# 迷路法の切り口に残る0.15mm以下の行き止まりの線（片方の端が何にもつながらない）を消す（2026-11-29、JP4-Bに0.1mmが残った）
def _touch(net, pt, me):
    for t in tracks:
        if t is me or t.GetNetname() != net:
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            if (t.GetPosition() - pt).EuclideanNorm() <= t.GetWidth(pcbnew.F_Cu) / 2:
                return True
        elif t.GetLayer() == me.GetLayer() and (t.GetStart() == pt or t.GetEnd() == pt):
            return True
    for f in b.Footprints():
        for pd in f.Pads():
            if pd.GetNetname() == net and pd.IsOnLayer(me.GetLayer()) and pd.HitTest(pt):
                return True
    return False


for t in list(tracks):
    if t.Type() == pcbnew.PCB_TRACE_T and t.GetLength() <= MM(0.15):
        if not (_touch(t.GetNetname(), t.GetStart(), t) and _touch(t.GetNetname(), t.GetEnd(), t)):
            print("drop stub", t.GetNetname(), t.GetStart().x / 1e6, t.GetStart().y / 1e6)
            b.Delete(t)
            tracks.remove(t)
# A–BのシャントのGND端のビアは gen_pcb.py の SHUNT_GND_AB で入る（2026-11-28 専用ランドにして位置を変えたので、ここでは足さない）
for z in [z for z in b.Zones() if z.GetZoneName() == NAME]:
    b.Delete(z)

shapes = []
for t in tracks:
    if t.Type() != pcbnew.PCB_TRACE_T or t.GetLayer() != pcbnew.B_Cu or t.GetWidth() >= MM(1.0):
        continue
    if not BUNDLE.search(t.GetNetname()):
        continue
    p, q = t.GetStart(), t.GetEnd()
    shapes.append(LineString([(p.x / 1e6, p.y / 1e6), (q.x / 1e6, q.y / 1e6)]).buffer(t.GetWidth() / 2e6 + MARGIN, cap_style=2))
area = unary_union(shapes).intersection(VBUS_IN2)
# 束がVBUSのベタの下端（y=49.2+DY）まで来ている所は、下のGND（y>=49.7+DY）へ届くように伸ばす
ext = [box(g.bounds[0], 49.0 + DY, g.bounds[2], 50.0 + DY) for g in getattr(area, "geoms", [area]) if g.bounds[3] > 49.0 + DY]
area = unary_union([area] + ext)
# DRVのVM（C12・C13、上のVBUSの指）は束に囲まれるので、VBUSのビア(37.3, 30.1)を通る縦の帯だけVBUSを残す（DRV・降圧の電流だけ）
area = area.difference(box(36.5, 27.0, 38.1, 37.0 + DY))
# 帯の右の片は、x=41のVBUSの縁で上のIn2のGND（x>=41.4）と離れて島になるので、そこまで伸ばす
area = unary_union([area, box(40.6, 28.0, 41.8, 35.6 + DY).intersection(area.buffer(1.0))]).simplify(0.05)

gnd = b.FindNet("GND")
n = 0
for g in getattr(area, "geoms", [area]):
    if g.area < 0.5:
        continue
    z = pcbnew.ZONE(b)
    z.SetLayer(pcbnew.In2_Cu)
    z.SetNet(gnd)
    z.SetZoneName(NAME)
    z.SetAssignedPriority(2)
    z.SetLocalClearance(MM(0.25))
    z.SetMinThickness(MM(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(MM(.25))
    z.SetThermalReliefSpokeWidth(MM(.4))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline()
    o.NewOutline()
    for x, y in list(g.exterior.coords)[:-1]:
        o.Append(MM(x), MM(y))
    b.Add(z)
    n += 1
    print("zone %d: bounds %s area %.1f mm2" % (n, [round(v, 1) for v in g.bounds], g.area))

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
# GNDのビア・穴のパッドを1つも含まない片は、どこにもつながらない島になるので作らない（そこはVBUSのまま）。
# 2026-11-28 NTCの線の引き直しで、VBUSの右端（x≈70）の上を通る短い線の下に2mm²の島ができた
from shapely.geometry import Point
gp = [Point(t.GetPosition().x / 1e6, t.GetPosition().y / 1e6) for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "GND"]
gp += [Point(p.GetPosition().x / 1e6, p.GetPosition().y / 1e6) for f in b.Footprints() for p in f.Pads() if p.GetNetname() == "GND" and p.GetDrillSizeX() > 0]


def fills(z):
    fp = z.GetFilledPolysList(pcbnew.In2_Cu)
    return [Polygon([(fp.Outline(k).CPoint(j).x / 1e6, fp.Outline(k).CPoint(j).y / 1e6) for j in range(fp.Outline(k).PointCount())]).buffer(0)
            for k in range(fp.OutlineCount())]


# 他のIn2のGND（y<35.6 と y>49.7 のベタ）に重なっていればつながっている
other = [q for z in b.Zones() if z.GetNetname() == "GND" and z.IsOnLayer(pcbnew.In2_Cu) and z.GetZoneName() != NAME for q in fills(z)]
drop = []
for z in [z for z in b.Zones() if z.GetZoneName() == NAME]:
    pg = fills(z)
    if not any(q.buffer(.01).contains(v) for q in pg for v in gp) and not any(q.distance(o) < .01 for q in pg for o in other):
        drop.append(z)
for z in drop:
    print("drop isolated zone", [round(v / 1e6, 1) for v in (z.GetBoundingBox().GetLeft(), z.GetBoundingBox().GetTop(), z.GetBoundingBox().GetRight(), z.GetBoundingBox().GetBottom())])
    b.Delete(z)
if drop:
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
