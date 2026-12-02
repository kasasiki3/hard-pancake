"""fix_rj45_pinout.py prep の後、CANの4本（J8・J9 ↔ JP3・JP4）を表裏2層の迷路法で引いて kicad/pancake.kicad_pcb へ（2026-12-02）。
手順は fix_rj45_pinout.py の先頭。ゾーンの充填は kicad-cli で行う。

障害物は他のネットのパッド・線・ビア・穴（ゾーンは後で充填し直すので無視）。範囲はCANの絶縁島の中（ISO_BOX）に限る。
線0.2mm、間隔0.18mm（ルールは0.15mm）、ビア0.5/0.3mm。
"""
import heapq
import math
import os

import numpy as np
import pcbnew
import shapely
from shapely.geometry import LineString, Point, box

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREP = os.path.join(ROOT, "tools", "build", "rj45_prep.kicad_pcb")
OUT = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
NETS = [  # (ネット, 先に引く2端, 後から木につなぐ端)
    ("Net-(JP3-A)", ("J8", "1"), ("JP3", "1"), ("J9", "1")),
    ("Net-(JP4-A)", ("J8", "2"), ("JP4", "1"), ("J9", "2")),
    ("Net-(JP3-B)", ("J8", "3"), ("JP3", "3"), ("J9", "3")),
    ("Net-(JP4-B)", ("J8", "6"), ("JP4", "3"), ("J9", "6")),
]
ISO_BOX = (1.0, 9.0, 27.0, 40.5)
W, CLR, VD, HOLE_CLR = .2, .18, .5, .25
S = .05
X0, Y0, X1, Y1 = ISO_BOX
NX, NY = int(round((X1 - X0) / S)) + 1, int(round((Y1 - Y0) / S)) + 1
T = pcbnew.ToMM
MM = pcbnew.FromMM
LAY = [pcbnew.F_Cu, pcbnew.B_Cu]
gx, gy = np.meshgrid(X0 + np.arange(NX) * S, Y0 + np.arange(NY) * S)


def pad_shape(p):
    q = p.GetPosition()
    x, y = T(q.x), T(q.y)
    if p.GetShape() == pcbnew.PAD_SHAPE_CIRCLE:
        return Point(x, y).buffer(T(p.GetSize(pcbnew.F_Cu).x) / 2, 32)
    bb = p.GetBoundingBox()
    return box(T(bb.GetX()), T(bb.GetY()), T(bb.GetRight()), T(bb.GetBottom()))


def raster(geom):
    m = shapely.contains_xy(geom, gx, gy) if not geom.is_empty else np.zeros(gx.shape, bool)
    return m


def build(b, net):
    """層ごとの障害物（線の中心が入れない所）と、ビアの中心が入れない所"""
    obs = [[], []]
    via_obs = []
    for f in b.GetFootprints():
        for p in f.Pads():
            sh = pad_shape(p)
            if not sh.intersects(box(X0 - 2, Y0 - 2, X1 + 2, Y1 + 2)):
                continue
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                hole = Point(T(p.GetPosition().x), T(p.GetPosition().y)).buffer(T(p.GetDrillSize().x) / 2, 32)
                for li in range(2):
                    obs[li].append(hole.buffer(HOLE_CLR + W / 2))
                via_obs.append(hole.buffer(HOLE_CLR + VD / 2))
                continue
            if p.GetNetname() == net:
                continue
            for li, L in enumerate(LAY):
                if p.IsOnLayer(L):
                    obs[li].append(sh.buffer(CLR + W / 2))
            via_obs.append(sh.buffer(CLR + VD / 2))
            if p.GetDrillSize().x > 0:
                via_obs.append(Point(T(p.GetPosition().x), T(p.GetPosition().y)).buffer(T(p.GetDrillSize().x) / 2 + HOLE_CLR + .15))
    for t in b.GetTracks():
        if t.GetNetname() == net:
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            q = t.GetPosition()
            c = Point(T(q.x), T(q.y)).buffer(T(t.GetWidth(pcbnew.F_Cu)) / 2, 16)
            for li in range(2):
                obs[li].append(c.buffer(CLR + W / 2))
            via_obs.append(c.buffer(CLR + VD / 2))
            continue
        s, e = t.GetStart(), t.GetEnd()
        g = LineString([(T(s.x), T(s.y)), (T(e.x), T(e.y))]).buffer(T(t.GetWidth()) / 2, 8)
        if not g.intersects(box(X0 - 2, Y0 - 2, X1 + 2, Y1 + 2)):
            continue
        for li, L in enumerate(LAY):
            if t.GetLayer() == L:
                obs[li].append(g.buffer(CLR + W / 2))
                via_obs.append(g.buffer(CLR + VD / 2))
    # 他の層（内層）の線は無いはず。キープアウト
    for z in b.Zones():
        if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
            o = z.Outline()
            pts = [(T(o.CVertex(i).x), T(o.CVertex(i).y)) for i in range(o.TotalVertices())]
            g = shapely.Polygon(pts)
            for li, L in enumerate(LAY):
                if z.IsOnLayer(L):
                    obs[li].append(g.buffer(W / 2))
            via_obs.append(g.buffer(VD / 2))
    blk = np.zeros((2, NY, NX), bool)
    for li in range(2):
        blk[li] = raster(shapely.union_all(obs[li]))
    vblk = raster(shapely.union_all(via_obs)) | blk[0] & False
    return blk, vblk


def cell(x, y):
    return int(round((y - Y0) / S)), int(round((x - X0) / S))


def pad_cells(b, ref, num):
    p = next(p for p in b.FindFootprintByReference(ref).Pads() if p.GetNumber() == num)
    sh = pad_shape(p).buffer(-.05)
    m = raster(sh)
    res = []
    for li, L in enumerate(LAY):
        if p.IsOnLayer(L):
            ys, xs = np.nonzero(m)
            res += [(li, int(r), int(c)) for r, c in zip(ys, xs)]
    return res


MOV = [(0, 1, 1), (1, 0, 1), (0, -1, 1), (-1, 0, 1), (1, 1, math.sqrt(2)), (1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)), (-1, -1, math.sqrt(2))]
VIA_COST = 3.0 / S


def astar(blk, vblk, srcs, goals):
    goals = set(goals)
    gl = np.array([(r, c) for _, r, c in goals])
    h = lambda r, c: np.min(np.hypot(gl[:, 0] - r, gl[:, 1] - c))
    dist = {}
    prev = {}
    pq = []
    for s in srcs:
        dist[s] = 0
        heapq.heappush(pq, (h(s[1], s[2]), 0, s, -1))
    while pq:
        f, d, u, md = heapq.heappop(pq)
        if d > dist.get(u, 1e18):
            continue
        if u in goals:
            path = [u]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return path[::-1]
        li, r, c = u
        nb = []
        for k, (dr, dc, w) in enumerate(MOV):
            rr, cc = r + dr, c + dc
            if 0 <= rr < NY and 0 <= cc < NX and not blk[li, rr, cc]:
                nb.append(((li, rr, cc), w + (0.5 if md not in (-1, k) else 0), k))
        if vblk[r, c] is False or not vblk[r, c]:
            o = 1 - li
            if not blk[o, r, c]:
                nb.append(((o, r, c), VIA_COST, -1))
        for v, w, k in nb:
            nd = d + w
            if nd < dist.get(v, 1e18):
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd + h(v[1], v[2]), nd, v, k))
    return None


def emit(b, net, path):
    n = b.FindNet(net)
    xy = lambda r, c: pcbnew.VECTOR2I(MM(X0 + c * S), MM(Y0 + r * S))
    added = []
    i = 0
    while i < len(path) - 1:
        li, r, c = path[i]
        if path[i + 1][0] != li:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(xy(r, c))
            v.SetWidth(MM(VD))
            v.SetDrill(MM(.3))
            v.SetNet(n)
            b.Add(v)
            added.append(("via", X0 + c * S, Y0 + r * S))
            i += 1
            continue
        j = i + 1
        d = (path[j][1] - r, path[j][2] - c)
        while j + 1 < len(path) and path[j + 1][0] == li and (path[j + 1][1] - path[j][1], path[j + 1][2] - path[j][2]) == d:
            j += 1
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(xy(r, c))
        t.SetEnd(xy(path[j][1], path[j][2]))
        t.SetWidth(MM(W))
        t.SetLayer(LAY[li])
        t.SetNet(n)
        b.Add(t)
        added.append(("F.Cu" if li == 0 else "B.Cu", X0 + c * S, Y0 + r * S, X0 + path[j][2] * S, Y0 + path[j][1] * S))
        i = j
    return added


def main():
    b = pcbnew.LoadBoard(PREP)
    for net, a, z, extra in NETS:
        blk, vblk = build(b, net)
        sa, sz, se = pad_cells(b, *a), pad_cells(b, *z), pad_cells(b, *extra)
        for li, r, c in sa + sz + se:
            blk[li, r, c] = False
        p1 = astar(blk, vblk, sa, sz)
        if p1 is None:
            raise SystemExit("no route %s %s-%s" % (net, a, z))
        tree = set(p1)
        p2 = astar(blk, vblk, se, list(tree))
        if p2 is None:
            raise SystemExit("no route %s %s" % (net, extra))
        for seg in emit(b, net, p1) + emit(b, net, p2):
            print(net, seg)
    b.Save(OUT)


main()
