"""検出線（SPx・SNx）を裏面（B.Cu）で寄り添う対にして引き直す（2026-12-03）。KiCad 10付属のpythonで実行。

元の線は端点間の直線の1.2〜1.35倍の遠回りで、A相はSPが表・SNが裏と層が分かれ、C相は2本が最大3.4mm離れていた。
U2側とシャント側のビア（NTの引き出し）は残し、間の裏面の線を迷路法（0.1mm格子・45°）で引き直す。
SPを先に引き、SNはSPから中心間0.4mm（線0.2・隙間0.2）の帯を通るほど安くして沿わせる。
（中心線を先に引いて±0.2mmずらす方法も試したが、端でSPとSNの側が入れ替わって交差したのでやめた）
A相のSPは表の線をU2の近くの新しいビア(39.4, 28.2)で裏へ落とす。B相のSNのビア(41.4, 31.1)は、裏のVDRAIN（x=40.7）があるので上げられない。
C相のSNの途中のビア2本と表の線は消す。
他の網の物は隙間0.25mm（規則0.15）で避け、裏面のVBUS・相のベタは割高にして通す（充填が引っ込む）。

  <KiCad>/bin/python tools/fix_sense_pairs.py   → kicad/pancake.kicad_pcb
  <KiCad>/bin/python tools/post_route.py        （In2のGNDの帯を新しい線に合わせて作り直す）
"""
import heapq
import math
import os
import sys

import numpy as np
import pcbnew
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
MM = pcbnew.FromMM
T = lambda v: v / 1e6
W = 0.2          # 線幅
PITCH = 0.4      # 対の中心間
CLR = 0.25       # 他の物との最小の隙間（規則は0.15）
SOFT = 0.6       # これより近いと割高（対の相方が通る余地を残す）
G = 0.1          # 格子
X0, Y0, X1, Y1 = 22.0, 24.5, 68.0, 54.5

# (SPのU2側, SPのシャント側, SNのU2側, SNのシャント側) のビア位置
PH = {
    "A": ((39.4, 28.2), (26.5, 49.35), (40.0, 27.3), (26.5, 52.25)),
    "B": ((41.5, 28.4), (34.5, 52.25), (41.4, 31.1), (34.5, 49.35)),
    "C": ((45.3, 28.4), (63.3, 49.35), (46.1, 28.5), (63.3, 52.25)),
}
NETS = {f"Net-(U2-S{s}{p})": (p, s) for p in "ABC" for s in "PN"}

b = pcbnew.LoadBoard(PCB)
keep_vias = {(round(x, 2), round(y, 2)) for v in PH.values() for x, y in v}

# --- 古い線を消す
for t in list(b.GetTracks()):
    n = t.GetNetname()
    if n not in NETS:
        continue
    if t.Type() == pcbnew.PCB_VIA_T:
        p = t.GetPosition()
        if (round(T(p.x), 2), round(T(p.y), 2)) not in keep_vias:
            b.Delete(t)
        continue
    if t.GetLayer() == pcbnew.B_Cu:
        b.Delete(t)
        continue
    # 表: A相SPの (39.4,28.2) より先と、C相SNの途中の線を消す
    s, e = (T(t.GetStart().x), T(t.GetStart().y)), (T(t.GetEnd().x), T(t.GetEnd().y))
    if n == "Net-(U2-SPA)" and min(s[1], e[1]) >= 28.2 - 1e-6 and max(s[1], e[1]) < 49.0:
        b.Delete(t)
    elif n == "Net-(U2-SNC)" and min(s[0], e[0]) >= 53.4 and max(s[0], e[0]) <= 55.6:
        b.Delete(t)


def add_via(net, x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    v.SetWidth(MM(0.5))
    v.SetDrill(MM(0.3))
    v.SetNet(b.FindNet(net))
    b.Add(v)


def add_track(net, layer, p, q):
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(pcbnew.VECTOR2I(MM(p[0]), MM(p[1])))
    t.SetEnd(pcbnew.VECTOR2I(MM(q[0]), MM(q[1])))
    t.SetWidth(MM(W))
    t.SetLayer(layer)
    t.SetNet(b.FindNet(net))
    b.Add(t)


add_via("Net-(U2-SPA)", 39.4, 28.2)      # A相SPを表からU2の近くで裏へ

# --- 障害物（裏面に効くもの）。相（SHx）からは kicad/pancake.kicad_dru の sense_sh の0.3mm（ここでは0.25+0.1）
HV = lambda n: 0.1 if n.startswith("Net-(J") and n.endswith("-Pin_1)") else 0.0
obs = []
for t in b.GetTracks():
    if t.GetNetname() in NETS:
        continue
    hv = HV(t.GetNetname())
    if t.Type() == pcbnew.PCB_VIA_T:
        p = t.GetPosition()
        obs.append(Point(T(p.x), T(p.y)).buffer(T(t.GetWidth(pcbnew.F_Cu)) / 2 + hv))
    elif t.GetLayer() == pcbnew.B_Cu:
        obs.append(LineString([(T(t.GetStart().x), T(t.GetStart().y)), (T(t.GetEnd().x), T(t.GetEnd().y))]).buffer(T(t.GetWidth()) / 2 + hv))
for f in b.Footprints():
    for pd in f.Pads():
        if not pd.IsOnLayer(pcbnew.B_Cu) or pd.GetNetname() in NETS:
            continue
        ps = pcbnew.SHAPE_POLY_SET()
        pd.TransformShapeToPolygon(ps, pcbnew.B_Cu, MM(HV(pd.GetNetname())), 5000, pcbnew.ERROR_INSIDE)
        for i in range(ps.OutlineCount()):
            ol = ps.Outline(i)
            obs.append(Polygon([(T(ol.CPoint(k).x), T(ol.CPoint(k).y)) for k in range(ol.PointCount())]).buffer(0))
        if pd.GetDrillSizeX() > 0:
            obs.append(Point(T(pd.GetPosition().x), T(pd.GetPosition().y)).buffer(T(pd.GetDrillSizeX()) / 2 + 0.1))
# 裏面のGND以外のベタ（VBUS・相）は割高にする（通れば充填が引っ込む）
zs = []
for z in b.Zones():
    if z.GetIsRuleArea() or not z.IsOnLayer(pcbnew.B_Cu) or z.GetNetname() == "GND":
        continue
    o = z.Outline()
    for i in range(o.OutlineCount()):
        ol = o.Outline(i)
        zs.append(Polygon([(T(ol.CPoint(k).x), T(ol.CPoint(k).y)) for k in range(ol.PointCount())]).buffer(0))
OBS = unary_union(obs)
# 残す検出線のビア（相手の網のものは障害物）
SV = {}
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() in NETS:
        p = t.GetPosition()
        SV.setdefault(t.GetNetname(), []).append(Point(T(p.x), T(p.y)).buffer(0.25))

nx, ny = int(round((X1 - X0) / G)) + 1, int(round((Y1 - Y0) / G)) + 1
XX, YY = np.meshgrid(X0 + np.arange(nx) * G, Y0 + np.arange(ny) * G, indexing="ij")


def mask(geom):
    shapely.prepare(geom)
    return shapely.contains_xy(geom, XX, YY)


HARD0 = mask(OBS.buffer(CLR + W / 2))
SOFT0 = mask(OBS.buffer(SOFT + W / 2)) | mask(unary_union(zs).buffer(CLR + W / 2)) * 1


def others(net):
    g = unary_union([q for n, v in SV.items() if n != net for q in v])
    return mask(g.buffer(CLR + W / 2))
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def idx(p):
    return int(round((p[0] - X0) / G)), int(round((p[1] - Y0) / G))


def astar(a, bpt, hard, extra, free=2):
    """8方向・曲がりに罰。extra[i,j] は1マスあたりの追加の費用。"""
    sa, sb = idx(a), idx(bpt)
    hard = hard.copy()
    for (i, j) in (sa, sb):   # 端のビアの周りは通す
        hard[max(i - free, 0):i + free + 1, max(j - free, 0):j + free + 1] = False
    h = lambda i, j: G * (max(abs(i - sb[0]), abs(j - sb[1])) + (math.sqrt(2) - 1) * min(abs(i - sb[0]), abs(j - sb[1])))
    best = {}
    pq = [(h(*sa), 0.0, sa[0], sa[1], -1, None)]
    prev = {}
    while pq:
        f, g, i, j, d, par = heapq.heappop(pq)
        key = (i, j, d)
        if key in best:
            continue
        best[key] = g
        prev[key] = par
        if (i, j) == sb:
            path = [(i, j)]
            k = par
            while k is not None:
                path.append(k[:2])
                k = prev[k]
            return path[::-1]
        for nd, (di, dj) in enumerate(DIRS):
            if d >= 0 and (nd - d) % 8 in (3, 4, 5):
                continue          # 135°以上の折り返しはしない
            ni, nj = i + di, j + dj
            if not (0 <= ni < nx and 0 <= nj < ny) or hard[ni, nj]:
                continue
            step = G * (math.sqrt(2) if di and dj else 1.0)
            c = step * (1.0 + extra[ni, nj])
            if d >= 0 and nd != d:
                c += 0.15
            ng = g + c
            nk = (ni, nj, nd)
            if nk in best:
                continue
            heapq.heappush(pq, (ng + h(ni, nj), ng, ni, nj, nd, key))
    raise RuntimeError("経路なし %s→%s" % (a, bpt))


def to_pts(path, a, bpt):
    pts = [(X0 + i * G, Y0 + j * G) for i, j in path]
    out = [pts[0]]
    for k in range(1, len(pts) - 1):
        d0 = (pts[k][0] - out[-1][0], pts[k][1] - out[-1][1])
        d1 = (pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1])
        if abs(d0[0] * d1[1] - d0[1] * d1[0]) > 1e-9:
            out.append(pts[k])
    out.append(pts[-1])
    out[0], out[-1] = a, bpt
    return [(round(x, 4), round(y, 4)) for x, y in out]


net_of = {n.split("S")[-1][:2]: n for n in NETS}
routed = []
routed_pts = {}
report = []
for ph, (spa, spb, sna, snb) in PH.items():
    taken = unary_union(routed) if routed else None
    hard = HARD0.copy()
    soft = SOFT0.copy()
    if taken is not None:
        hard |= mask(taken.buffer(CLR + W / 2))
        soft |= mask(taken.buffer(SOFT + W / 2))
    sp = to_pts(astar(spa, spb, hard | others(f"Net-(U2-SP{ph})"), soft * 2.0), spa, spb)
    spl = LineString(sp)
    band = mask(spl.buffer(PITCH + 0.08)) & ~mask(spl.buffer(PITCH - 0.06))
    hard2 = hard | mask(spl.buffer(0.15 + W))
    sn = to_pts(astar(sna, snb, hard2 | others(f"Net-(U2-SN{ph})"), soft * 2.0 + (~band) * 3.0), sna, snb)
    snl = LineString(sn)
    for name, pts in (("SP" + ph, sp), ("SN" + ph, sn)):
        for p, q in zip(pts, pts[1:]):
            add_track(f"Net-(U2-{name})", pcbnew.B_Cu, p, q)
    routed += [spl.buffer(W / 2), snl.buffer(W / 2)]
    routed_pts["SP" + ph], routed_pts["SN" + ph] = sp, sn
    report.append((ph, round(spl.length, 1), round(snl.length, 1)))

# B相の対の下のIn2のGNDの帯（post_route.py が作る。線の外側0.6mm）はGNDビア(41.8, 43.9)1本でつながっている。
# 対が右へ寄ってこのビアが帯の外へ出ると、帯が島として消えて対の下がVBUSに戻るので、ビアをSNBの0.55mm左へ寄せる
# （表はVBUSのバーなので新しいGNDビアは足さない）
snb = LineString(routed_pts["SNB"])
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "GND":
        q = t.GetPosition()
        if abs(T(q.x) - 41.8) < 1e-3 and abs(T(q.y) - 43.9) < 1e-3:
            d = snb.distance(Point(41.8, 43.9))
            if 0.55 < d < 0.9:
                t.SetPosition(pcbnew.VECTOR2I(MM(41.8 + (d - 0.55)), q.y))
                print("GNDビア(41.8, 43.9)→(%.2f, 43.9)" % (41.8 + d - 0.55))

b.Save(PCB)
for r in report:
    print("phase %s: SP %.1fmm SN %.1fmm (裏面の区間)" % r)
