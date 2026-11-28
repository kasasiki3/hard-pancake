"""route_ctrl.py の後の仕上げ（2026-11-28、KiCad 10付属のpythonで実行）。何度実行しても同じ結果。

1. In2のVBUSのベタのうち、裏面の束（ゲート・検出線）の真下をGNDにする。
2. gen_pcb.py で後から変えた所（スナバのC–R間の線0.9mm、A–BのシャントのGND端のビア3本）を、配線を引き直さずに今の基板へ入れる。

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
BUNDLE = re.compile(r"Q\d-G|U2-S[PNO]|U2-VDRAIN|J[234]-Pin_1|NTC")
# gen_pcb.py の VBUS_IN2 と同じ
VBUS_IN2 = Polygon([(33.6, 17), (42.4, 17), (42.4, 27), (41, 27), (41, 36), (70.6, 36), (70.6, 44.2), (65.4, 44.2), (65.4, 49.2),
                    (11, 49.2), (11, 48.4), (.8, 48.4), (.8, 41.8), (19.8, 41.8), (19.8, 31), (33.6, 31)])
MM = pcbnew.FromMM

b = pcbnew.LoadBoard(PCB)
tracks = list(b.GetTracks())
# スナバのC–R間の線（gen_pcb.py で0.9mmにした。route_ctrl.py を回し直さずに今の基板へ反映する）
for t in tracks:
    if t.Type() == pcbnew.PCB_TRACE_T and re.fullmatch(r"Net-\(C5[1-6]-Pad1\)", t.GetNetname()):
        t.SetWidth(MM(0.9))
# A–BのシャントのGND端のビア（gen_pcb.py と同じ位置。無ければ足す）
gnd_net = b.FindNet("GND")
have = {(round(t.GetPosition().x / 1e6, 2), round(t.GetPosition().y / 1e6, 2)) for t in tracks if t.Type() == pcbnew.PCB_VIA_T}
for y in (48.2, 49.0, 49.8):
    if (30.5, y) not in have:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(MM(30.5), MM(y)))
        v.SetWidth(MM(.5))
        v.SetDrill(MM(.3))
        v.SetNet(gnd_net)
        b.Add(v)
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
# 束がVBUSのベタの下端（y=49.2）まで来ている所は、下のGND（y>=49.7）へ届くように伸ばす
ext = [box(g.bounds[0], 49.0, g.bounds[2], 50.0) for g in getattr(area, "geoms", [area]) if g.bounds[3] > 49.0]
area = unary_union([area] + ext)
# DRVのVM（C12・C13、上のVBUSの指）は束に囲まれるので、VBUSのビア(37.3, 30.1)を通る縦の帯だけVBUSを残す（DRV・降圧の電流だけ）
area = area.difference(box(36.5, 27.0, 38.1, 37.0))
# 帯の右の片は、x=41のVBUSの縁で上のIn2のGND（x>=41.4）と離れて島になるので、そこまで伸ばす
area = unary_union([area, box(40.6, 28.0, 41.8, 35.6).intersection(area.buffer(1.0))]).simplify(0.05)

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
b.Save(PCB)
