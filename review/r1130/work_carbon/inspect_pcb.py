"""PCB全体の幾何・製造規則・ビア配置・配線長・ゾーン面積の詳細検査スクリプト。
KiCad 10 同梱Pythonで実行する。"""
import collections
import csv
import json
import math
import os
import sys

import numpy as np
import pcbnew
import shapely
from shapely.geometry import Point, Polygon

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

b = pcbnew.LoadBoard(PCB_PATH)
bb = b.GetBoardEdgesBoundingBox()
X0, Y0, X1, Y1 = bb.GetLeft()/1e6, bb.GetTop()/1e6, bb.GetRight()/1e6, bb.GetBottom()/1e6
print(f"Board bbox: X={X0:.3f}..{X1:.3f} ({X1-X0:.3f}mm), Y={Y0:.3f}..{Y1:.3f} ({Y1-Y0:.3f}mm)")

LAYERS = [(pcbnew.F_Cu, "F.Cu"), (pcbnew.In1_Cu, "In1.Cu"), (pcbnew.In2_Cu, "In2.Cu"), (pcbnew.B_Cu, "B.Cu")]

# 1. 裏面部品チェック & 基板端距離チェック
bottom_fps = []
edge_close = []
for f in b.Footprints():
    ref = f.GetReference()
    side = "B" if f.IsFlipped() else "F"
    if side == "B":
        bottom_fps.append(ref)
    fbb = f.GetFpPadsLocalBbox()
    # padベースの端距離
    min_d = 999.0
    for p in f.Pads():
        pb = p.GetBoundingBox()
        px0, py0, px1, py1 = pb.GetLeft()/1e6, pb.GetTop()/1e6, pb.GetRight()/1e6, pb.GetBottom()/1e6
        d = min(px0 - X0, X1 - px1, py0 - Y0, Y1 - py1)
        min_d = min(min_d, d)
    if min_d < 2.0 and not ref.startswith(("H", "TP", "NT")):
        edge_close.append((min_d, ref, f.GetValue(), f.GetPosition().x/1e6, f.GetPosition().y/1e6))

print("Bottom footprints:", bottom_fps)
print("Components within 2.0mm of board edge:")
for d, ref, val, x, y in sorted(edge_close):
    print(f"  {ref:6s} ({val:16s}) at ({x:.2f}, {y:.2f}): min_pad_to_edge = {d:.3f} mm")

# 2. ビア統計 & パッド内ビア / パッド近接ビア検査
vias = []
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        pos = t.GetPosition()
        vias.append((pos.x/1e6, pos.y/1e6, t.GetWidth(pcbnew.F_Cu)/1e6, t.GetDrillValue()/1e6, t.GetNetname(), t))

print(f"\nTotal vias: {len(vias)}")
via_sizes = collections.Counter((round(w,3), round(d,3)) for _, _, w, d, _, _ in vias)
print("Via sizes (diam, drill):", dict(via_sizes))

# SMDパッドポリゴン収集（F.Cu）
smd_pads = []
for f in b.Footprints():
    ref = f.GetReference()
    if ref.startswith("NT"):
        continue
    for p in f.Pads():
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.IsOnLayer(pcbnew.F_Cu):
            ps = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(ps, pcbnew.F_Cu, 0, 5000, pcbnew.ERROR_OUTSIDE)
            for k in range(ps.OutlineCount()):
                o = ps.Outline(k)
                poly = Polygon([(o.CPoint(i).x/1e6, o.CPoint(i).y/1e6) for i in range(o.PointCount())]).buffer(0)
                smd_pads.append((ref, p.GetNumber(), p.GetNetname(), poly))

via_in_pad = []
via_very_close = [] # drill edge to pad edge < 0.20mm
via_close_power = [] # power parts < 0.35mm
POWER_REFS = {"Q1","Q2","Q3","Q4","Q5","Q6","Q7","R11","R13","R15","D1","D3","D7","D8","D9","D10","R40","C1","C2","C3","U10"}

for vx, vy, vw, vd, vnet, vt in vias:
    pt = Point(vx, vy)
    drill_poly = pt.buffer(vd / 2.0)
    ring_poly = pt.buffer(vw / 2.0)
    for ref, pnum, pnet, ppoly in smd_pads:
        dist_center = ppoly.distance(pt)
        dist_drill_to_pad = ppoly.distance(drill_poly)
        dist_ring_to_pad = ppoly.distance(ring_poly)
        if ppoly.intersects(drill_poly):
            via_in_pad.append((ref, pnum, pnet, vx, vy, vd, vw, vnet, "DRILL_OVERLAP"))
        elif dist_drill_to_pad < 0.15:
            via_very_close.append((dist_drill_to_pad, dist_ring_to_pad, ref, pnum, pnet, vx, vy, vd, vw, vnet))
        if ref in POWER_REFS and dist_ring_to_pad < 0.35:
            via_close_power.append((dist_ring_to_pad, dist_drill_to_pad, ref, pnum, pnet, vx, vy, vd, vw, vnet))

print(f"Via drill overlapping SMD pad: {len(via_in_pad)}")
for x in via_in_pad[:20]:
    print(" ", x)
print(f"Via drill < 0.15mm from SMD pad: {len(via_very_close)}")
for x in sorted(via_very_close)[:25]:
    print(f"  drill_gap={x[0]:.3f}mm ring_gap={x[1]:.3f}mm {x[2]}.{x[3]}({x[4]}) <-> via({x[5]:.2f},{x[6]:.2f}) net={x[9]}")
print(f"Power part vias with ring_gap < 0.35mm: {len(via_close_power)}")
for x in sorted(via_close_power)[:30]:
    print(f"  ring_gap={x[0]:.3f}mm drill_gap={x[1]:.3f}mm {x[2]}.{x[3]}({x[4]}) <-> via({x[5]:.2f},{x[6]:.2f}) net={x[9]}")

# 3. 最小配線幅チェック
track_widths = collections.defaultdict(list)
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_TRACE_T:
        w = round(t.GetWidth()/1e6, 3)
        track_widths[w].append((t.GetNetname(), b.GetLayerName(t.GetLayer()), t.GetLength()/1e6))

print("\nTrack widths summary:")
for w in sorted(track_widths):
    nets = collections.Counter(n for n, _, _ in track_widths[w])
    tot_len = sum(l for _, _, l in track_widths[w])
    print(f"  width={w:.3f}mm: {len(track_widths[w])} segs, total={tot_len:.1f}mm, top nets={nets.most_common(5)}")

# 4. 重要ネットのゾーン面積（層別）
print("\nZone filled areas (mm^2) per layer:")
zone_areas = collections.defaultdict(lambda: [0.0]*4)
for z in b.Zones():
    if z.GetIsRuleArea():
        continue
    n = z.GetNetname()
    for li, (l, lname) in enumerate(LAYERS):
        if z.IsOnLayer(l):
            zone_areas[n][li] += z.GetFilledPolysList(l).Area() / 1e12

for n in sorted(zone_areas):
    a = zone_areas[n]
    print(f"  {n:25s}: F={a[0]:6.1f}, In1={a[1]:6.1f}, In2={a[2]:6.1f}, B={a[3]:6.1f}, Sum={sum(a):7.1f}")

# 5. Q7, D10, R40, D7-D9, U2(Buck/CP/VM), U1, U10 周辺の配線・ビア詳細ダンプ
TARGET_NETS = [
    "Net-(J1-Pin_2)", "Net-(D10-K)",
    "Net-(D7-K)", "Net-(D8-K)", "Net-(D9-K)",
    "Net-(Q1-G)", "Net-(Q3-G)", "Net-(Q5-G)",
    "Net-(U2-SPA)", "Net-(U2-SNA)", "Net-(U2-SPB)", "Net-(U2-SNB)", "Net-(U2-SPC)", "Net-(U2-SNC)",
    "Net-(U2-VDRAIN)", "Net-(U2-VCP)", "Net-(U2-CPH)", "Net-(U2-CPL)", "Net-(U2-DVDD)",
    "Net-(D3-K)", "Net-(U2-CB)", "Net-(U2-FB)", "Net-(U2-nSHDN)", "+5V", "Net-(U1-EN)",
    "Net-(U10-IN)", "Net-(U10-OUT)", "GND_ISO"
]
print("\nDetailed trace & via dump for target nets:")
for tn in TARGET_NETS:
    segs = []
    vs = []
    for t in b.GetTracks():
        if t.GetNetname() == tn:
            if t.Type() == pcbnew.PCB_TRACE_T:
                s, e = t.GetStart(), t.GetEnd()
                segs.append((b.GetLayerName(t.GetLayer()), t.GetWidth()/1e6, t.GetLength()/1e6,
                             s.x/1e6, s.y/1e6, e.x/1e6, e.y/1e6))
            elif t.Type() == pcbnew.PCB_VIA_T:
                p = t.GetPosition()
                vs.append((p.x/1e6, p.y/1e6, t.GetWidth(pcbnew.F_Cu)/1e6, t.GetDrillValue()/1e6))
    tot_l = sum(x[2] for x in segs)
    widths = sorted(set(round(x[1],3) for x in segs))
    layers = sorted(set(x[0] for x in segs))
    print(f"  {tn:20s}: len={tot_l:6.2f}mm, widths={widths}, layers={layers}, vias={len(vs)} {[(round(x,2),round(y,2)) for x,y,_,_ in vs[:12]]}")
