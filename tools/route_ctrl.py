"""エンコーダ周り・リセット・LED・SWD・VBUS分圧を動かした後の配線（2026-11-26、KiCad 10付属のpythonで実行）。

  <KiCad>/bin/python tools/gen_pcb.py place     配置 → build/placed.kicad_pcb
  <KiCad>/bin/python tools/route_ctrl.py        → kicad/pancake.kicad_pcb（新しく引いた線は build/routes_ctrl.json）

tools/routes_92.json（92mm版の配線、51bbd18）を固定で入れ、動かした部品につながるネットだけ、右側（x>=CUT_X）とSWD端子の旧位置で切る。
切り口から先の余り（どこにもつながらない線）を消し、残った塊とパッドを表裏2層の迷路法（route_enc.py と同じ）でつなぐ。
GND・+3V3の表面パッドは、近くにビアを打って内層へ落とす。
"""
import heapq
import json
import os

import numpy as np
import pcbnew
import shapely
from shapely.geometry import LineString, Point, Polygon, box

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "tools", "build")
OUT = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
MOVED = ("U4", "U5", "R21", "R22", "R23", "R24", "R25", "R26", "U7", "U8", "U9", "C48", "JP5", "JP6", "J7", "SW1", "D4", "D5",
         "R19", "R20", "R1", "J5", "J6", "C49", "C50")
PLANE = ("GND", "+3V3", "VBUS")
CUT_X = 70.4
CUT_BOXES = [(59.3, 1.5, 73.3, 8.8)]   # SWD端子の旧位置
W40 = ("+5V", "Net-(J5-Pin_1)", "Net-(J6-Pin_1)", "/制御 (MCU・CAN・エンコーダ)/SWD_5V")
CLR = .2
VD = .5
X0, Y0, X1, Y1 = 46.0, .5, 91.4, 55.0
S = .1
NX, NY = int((X1 - X0) / S) + 1, int((Y1 - Y0) / S) + 1
LAY = [pcbnew.F_Cu, pcbnew.B_Cu]
LN = ["F.Cu", "B.Cu"]
MM = pcbnew.FromMM
gx, gy = np.meshgrid(X0 + np.arange(NX) * S, Y0 + np.arange(NY) * S)
BOARD = box(4.5, 4.5, 87.5, 63.5).buffer(4.5, 32)


def V(x, y):
    return pcbnew.VECTOR2I(MM(float(x)), MM(float(y)))


def in_cut(x, y):
    return x >= CUT_X or any(a <= x <= c and b <= y <= d for a, b, c, d in CUT_BOXES)


def poly_of(item, layer, extra=0):
    ps = pcbnew.SHAPE_POLY_SET()
    item.TransformShapeToPolygon(ps, layer, MM(extra), MM(.01), pcbnew.ERROR_OUTSIDE)
    out = []
    for k in range(ps.OutlineCount()):
        o = ps.Outline(k)
        pts = [(o.CPoint(j).x / 1e6, o.CPoint(j).y / 1e6) for j in range(o.PointCount())]
        if len(pts) >= 3:
            out.append(Polygon(pts).buffer(0))
    return out


def raster(q):
    """多角形が覆うセル（窓の中だけ）。(j0, i0, bool配列) か None"""
    x0, y0, x1, y1 = q.bounds
    i0, i1 = max(0, int((x0 - X0) / S) - 1), min(NX, int((x1 - X0) / S) + 2)
    j0, j1 = max(0, int((y0 - Y0) / S) - 1), min(NY, int((y1 - Y0) / S) + 2)
    if i0 >= i1 or j0 >= j1:
        return None
    m = shapely.contains_xy(q, gx[j0:j1, i0:i1], gy[j0:j1, i0:i1])
    return (j0, i0, m) if m.any() else None


b = pcbnew.LoadBoard(os.path.join(BUILD, "placed.kicad_pcb"))
nets_of_moved = {p.GetNetname() for f in b.Footprints() if f.GetReference() in MOVED for p in f.Pads()}
RER = sorted(n for n in nets_of_moved if n and n not in PLANE and not n.startswith("unconnected-"))
CUTN = set(RER) | set(PLANE)
print("reroute", len(RER), RER)

# 前回の配線を入れる。対象ネットは切り口の中の線・ビアを除く
r = json.load(open(os.path.join(ROOT, "tools", "routes_92.json"), encoding="utf-8"))
base_t, base_v = [], []
for net, layer, w, p, q in r["tracks"]:
    if net in CUTN and (in_cut(*p) or in_cut(*q)):
        continue
    base_t.append([net, layer, w, tuple(p), tuple(q)])
for net, x, y, d in r["vias"]:
    if net in CUTN and in_cut(x, y):
        continue
    base_v.append([net, x, y, d])

pads_by_net = {}
for f in b.Footprints():
    for p in f.Pads():
        n = p.GetNetname()
        if n:
            ls = [li for li, l in enumerate(LAY) if p.IsOnLayer(l)]
            shp = {li: shapely.union_all(poly_of(p, LAY[li])) for li in ls}
            pads_by_net.setdefault(n, []).append(dict(ref=f.GetReference(), num=p.GetNumber(), x=p.GetPosition().x / 1e6,
                                                     y=p.GetPosition().y / 1e6, shp=shp, smd=p.GetDrillSizeX() == 0))
zones_by_net = {}
zones_any = {}    # 内層のベタ（ビアが面どうしをつないでいることがある）
for z in b.Zones():
    if z.GetIsRuleArea():
        continue
    o = z.Outline()
    for k in range(o.OutlineCount()):
        oo = o.Outline(k)
        pg = Polygon([(oo.CPoint(j).x / 1e6, oo.CPoint(j).y / 1e6) for j in range(oo.PointCount())]).buffer(0)
        for li, l in enumerate(LAY):
            if z.IsOnLayer(l):
                zones_by_net.setdefault(z.GetNetname(), []).append((li, pg))
        if z.IsOnLayer(pcbnew.In1_Cu) or z.IsOnLayer(pcbnew.In2_Cu):
            zones_any.setdefault(z.GetNetname(), []).append(pg)


# gen_pcb.py が置いた線・ビア（消さないが、つながりの相手にはなる）
fixed_t, fixed_v = {}, {}
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        fixed_v.setdefault(t.GetNetname(), []).append((t.GetPosition().x / 1e6, t.GetPosition().y / 1e6, t.GetWidth(pcbnew.F_Cu) / 1e6))
    elif t.GetLayer() in LAY:
        fixed_t.setdefault(t.GetNetname(), []).append((LAY.index(t.GetLayer()), LineString([(t.GetStart().x / 1e6, t.GetStart().y / 1e6), (t.GetEnd().x / 1e6, t.GetEnd().y / 1e6)]), t.GetWidth() / 1e6))


def prune(tracks, vias, nets):
    """どこにもつながらない端を持つ線と、何にも触れないビアを、無くなるまで消す"""
    keep_t = [t for t in tracks if t[0] not in nets]
    keep_v = [v for v in vias if v[0] not in nets]
    for net in nets:
        ts = [t for t in tracks if t[0] == net]
        vs = [v for v in vias if v[0] == net]
        pads = pads_by_net.get(net, [])
        zs = zones_by_net.get(net, [])
        add_t = []
        while True:
            segs = [LineString([p, q]) for _, _, _, p, q in ts]
            drop_t, drop_v = set(), set()
            for k, (_, layer, w, p, q) in enumerate(ts):
                li = LN.index(layer)
                for e in (p, q):
                    pt = Point(e)
                    ok = any(li in pd["shp"] and pd["shp"][li].buffer(.01).contains(pt) for pd in pads)
                    ok = ok or any(pt.distance(Point(x, y)) < d / 2 + .01 for _, x, y, d in vs)
                    # 端が相手の銅の内側に入っていること（縁にちょうど触れるだけだとKiCadはつながりと見ない）
                    ok = ok or any(k2 != k and ts[k2][1] == layer and segs[k2].distance(pt) < ts[k2][2] / 2 - .02 for k2 in range(len(ts)))
                    ok = ok or any(l2 == li and pg.contains(pt) for l2, pg in zs)
                    ok = ok or any(l2 == li and sg.distance(pt) < w2 / 2 - .02 for l2, sg, w2 in fixed_t.get(net, []))
                    ok = ok or any(pt.distance(Point(x, y)) < d / 2 + .01 for x, y, d in fixed_v.get(net, []))
                    if not ok:
                        drop_t.add(k)
                        break
            for k, (_, x, y, d) in enumerate(vs):
                pt = Point(x, y)
                # 2層以上（表・裏・ベタ）に触れていないビアは消す
                ls = {LN.index(ts[k2][1]) for k2 in range(len(ts)) if segs[k2].distance(pt) < d / 2 + ts[k2][2] / 2 - .02}
                ls |= {li for pd in pads for li in pd["shp"] if pd["shp"][li].distance(pt) < d / 2}
                ls |= {li for li, sg, w2 in fixed_t.get(net, []) if sg.distance(pt) < d / 2 + w2 / 2 - .02}
                ls |= {li for li, pg in zones_by_net.get(net, []) if pg.contains(pt)}
                ls |= {"in"} if any(pg.contains(pt) for pg in zones_any.get(net, [])) else set()
                if len(ls) < 2:
                    drop_v.add(k)
                    # 同じ層の線どうしの継ぎ目になっていたビアは、中心から各線の端へ短い線を足して置き換える
                    if len(ls) == 1 and isinstance(next(iter(ls)), int):
                        li = next(iter(ls))
                        for k2 in range(len(ts)):
                            if LN.index(ts[k2][1]) == li and segs[k2].distance(pt) < d / 2 + ts[k2][2] / 2 - .02:
                                e = min((ts[k2][3], ts[k2][4]), key=lambda e: pt.distance(Point(e)))
                                if pt.distance(Point(e)) > .005:
                                    add_t.append([net, LN[li], ts[k2][2], (x, y), tuple(e)])
            if not drop_t and not drop_v:
                break
            ts = [t for k, t in enumerate(ts) if k not in drop_t] + add_t
            add_t = []
            vs = [v for k, v in enumerate(vs) if k not in drop_v]
        keep_t += ts
        keep_v += vs
    return keep_t, keep_v


# 電源ネットの切り残しは先に消す（VBUSの旧R1への線など）。信号ネットの切り残しは、本体につながる物は配線の足場に使い、最後に消す
base_t, base_v = prune(base_t, base_v, set(PLANE))


def drop_islands(net):
    """パッドにつながらない切れ端（線・ビアの塊）を消す"""
    global base_t, base_v
    its = [("p", {li: s for li, s in pd["shp"].items()}) for pd in pads_by_net.get(net, [])]
    its += [("t", {LN.index(t[1]): LineString([t[3], t[4]]).buffer(t[2] / 2)}, t) for t in base_t if t[0] == net]
    its += [("v", {0: Point(v[1], v[2]).buffer(v[3] / 2), 1: Point(v[1], v[2]).buffer(v[3] / 2)}, v) for v in base_v if v[0] == net]
    par = list(range(len(its)))

    def fd(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a in range(len(its)):
        for c in range(a):
            if any(li in its[c][1] and its[a][1][li].distance(its[c][1][li]) < .005 for li in its[a][1]):
                par[fd(a)] = fd(c)
    live = {fd(a) for a, it in enumerate(its) if it[0] == "p"}
    dead = [it[2] for a, it in enumerate(its) if it[0] != "p" and fd(a) not in live]
    base_t = [t for t in base_t if not any(t is d for d in dead)]
    base_v = [v for v in base_v if not any(v is d for d in dead)]


for n in RER:
    drop_islands(n)
print("base", len(base_t), "tracks", len(base_v), "vias")

# 障害物の数え上げ（太さごと）。セルを覆う他ネットの銅の数が0なら通れる
SIZES = {"t2": CLR + .1, "t4": CLR + .2, "v": CLR + VD / 2}
cnt = {k: np.zeros((2, NY, NX), np.int16) for k in SIZES}
own = {}   # net -> [(size, li, j0, i0, m)]


def add_copper(net, li_list, q):
    for k, e in SIZES.items():
        for li in li_list:
            rr = raster(q.buffer(e))
            if rr is None:
                continue
            j0, i0, m = rr
            cnt[k][li, j0:j0 + m.shape[0], i0:i0 + m.shape[1]] += m
            own.setdefault(net, []).append((k, li, j0, i0, m))


for n, lst in pads_by_net.items():
    for pd in lst:
        for li, shp in pd["shp"].items():
            add_copper(n, [li], shp)
for f in b.Footprints():
    for p in f.Pads():
        if not p.GetNetname():
            for li, l in enumerate(LAY):
                for q in poly_of(p, l):
                    add_copper("", [li], q)
for n, lst in zones_by_net.items():
    if n in ("GND", "GND_ISO"):
        continue    # 表裏の全面GNDは障害物にしない（後で充填）
    for li, pg in lst:
        add_copper(n, [li], pg)
# gen_pcb.py の固定の線・ビア（placed に入っている）
for t in b.GetTracks():
    n = t.GetNetname()
    if t.Type() == pcbnew.PCB_VIA_T:
        add_copper(n, [0, 1], Point(t.GetPosition().x / 1e6, t.GetPosition().y / 1e6).buffer(t.GetWidth(pcbnew.F_Cu) / 2e6))
    else:
        li = LAY.index(t.GetLayer()) if t.GetLayer() in LAY else None
        if li is not None:
            add_copper(n, [li], LineString([(t.GetStart().x / 1e6, t.GetStart().y / 1e6), (t.GetEnd().x / 1e6, t.GetEnd().y / 1e6)]).buffer(t.GetWidth() / 2e6))
for net, layer, w, p, q in base_t:
    add_copper(net, [LN.index(layer)], LineString([p, q]).buffer(w / 2))
for net, x, y, d in base_v:
    add_copper(net, [0, 1], Point(x, y).buffer(d / 2))

def blocked(net, key):
    c = cnt[key].copy()
    for k, li, j0, i0, m in own.get(net, []):
        if k == key:
            c[li, j0:j0 + m.shape[0], i0:i0 + m.shape[1]] -= m
    blk = c > 0
    return blk


def astar(net, w, srcs, goal):
    """goal はセルの集合か、(l, j, i) を受けて真偽を返す関数"""
    blk = blocked(net, "t4" if w > .3 else "t2")
    blk |= ~shapely.contains_xy(BOARD.buffer(-(.3 + w / 2)), gx, gy)[None]
    vb = blocked(net, "v")
    vblk = vb[0] | vb[1] | ~shapely.contains_xy(BOARD.buffer(-(.3 + VD / 2)), gx, gy)
    isgoal = goal if callable(goal) else goal.__contains__
    D, prev, pq = {}, {}, []
    for s in srcs:
        D[s] = 0
        heapq.heappush(pq, (0, s))
    dirs = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]
    while pq:
        d, s = heapq.heappop(pq)
        if d > D.get(s, 1e18):
            continue
        if isgoal(s):
            path = [s]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return path[::-1], vblk
        l, j, i = s
        for di, dj, c in dirs:
            ni, nj = i + di, j + dj
            if 0 <= ni < NX and 0 <= nj < NY and not blk[l, nj, ni]:
                q = (l, nj, ni)
                nd = d + c + (.3 if l == 1 else 0)
                if nd < D.get(q, 1e18):
                    D[q] = nd
                    prev[q] = s
                    heapq.heappush(pq, (nd, q))
        if not vblk[j, i]:
            q = (1 - l, j, i)
            nd = d + 25
            if nd < D.get(q, 1e18):
                D[q] = nd
                prev[q] = s
                heapq.heappush(pq, (nd, q))
    return None, None


new_t, new_v = [], []


def emit(net, w, path):
    """経路を折れ点だけの線とビアにして、障害物にも足す"""
    pts = [(l, round(X0 + i * S, 3), round(Y0 + j * S, 3)) for l, j, i in path]
    k = 0
    for n in range(1, len(pts)):
        a, c = pts[n - 1], pts[n]
        if a[0] != c[0]:
            if n - 1 > k:
                new_t.append([net, LN[a[0]], w, pts[k][1:], a[1:]])
                add_copper(net, [a[0]], LineString([pts[k][1:], a[1:]]).buffer(w / 2))
            new_v.append([net, a[1], a[2], VD])
            add_copper(net, [0, 1], Point(a[1:]).buffer(VD / 2))
            k = n
        elif n + 1 == len(pts) or pts[n + 1][0] != c[0] or (round(pts[n + 1][1] - c[1], 3), round(pts[n + 1][2] - c[2], 3)) != (round(c[1] - a[1], 3), round(c[2] - a[2], 3)):
            if n > k:
                new_t.append([net, LN[c[0]], w, pts[k][1:], c[1:]])
                add_copper(net, [c[0]], LineString([pts[k][1:], c[1:]]).buffer(w / 2))
            k = n


def cells(q, li):
    rr = raster(q)
    if rr is None:
        return set()
    j0, i0, m = rr
    return {(li, j0 + j, i0 + i) for j, i in zip(*np.nonzero(m))}


def groups(net):
    """残った銅（パッド・線・ビア）をつながりで塊に分け、塊ごとのセル（中心線・パッド中心の近く）を返す"""
    items = []
    for pd in pads_by_net.get(net, []):
        c = Point(pd["x"], pd["y"]).buffer(.12)
        items.append(({li: pd["shp"][li] for li in pd["shp"]}, set().union(*[cells(c, li) for li in pd["shp"]]), pd["ref"]))
    for n2, layer, w, p, q in base_t + new_t:
        if n2 == net:
            li = LN.index(layer)
            items.append(({li: LineString([p, q]).buffer(w / 2)}, cells(LineString([p, q]).buffer(.06), li), None))
    for n2, x, y, d in base_v + new_v:
        if n2 == net:
            c = Point(x, y).buffer(d / 2)
            items.append(({0: c, 1: c}, cells(Point(x, y).buffer(.12), 0) | cells(Point(x, y).buffer(.12), 1), None))
    par = list(range(len(items)))

    def fd(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a in range(len(items)):
        for c in range(a):
            if any(li in items[c][0] and items[a][0][li].distance(items[c][0][li]) < .005 for li in items[a][0]):
                par[fd(a)] = fd(c)
    g = {}
    for a, it in enumerate(items):
        e = g.setdefault(fd(a), [set(), []])
        e[0] |= it[1]
        if it[2]:
            e[1].append(it[2])
    return list(g.values())


fails = []
# GND・+3V3 の表面パッド（切り口の中）から内層へのビア。信号より先に場所を取る
for net in ("GND", "+3V3"):
    for pd in pads_by_net[net]:
        x, y = pd["x"], pd["y"]
        if not pd["smd"] or 0 not in pd["shp"] or not (X0 + 1 < x < X1 and Y0 < y < Y1 - 1):
            continue
        # +3V3は内層にしか面が無いので、線もビアも無いパッドは全部。GNDは表面のベタがあるので切り口の近くだけ
        if net == "GND" and not (in_cut(x, y) or any(a - 1 <= x <= c + 1 and b_ - 1 <= y <= d + 1 for a, b_, c, d in CUT_BOXES)):
            continue
        sh = pd["shp"][0]
        if any(n2 == net and sh.distance(LineString([p, q])) < .01 for n2, l, w_, p, q in base_t + new_t if l == "F.Cu"):
            continue
        if any(l2 == 0 and sh.distance(sg) < .01 for l2, sg, _ in fixed_t.get(net, [])):
            continue
        if any(n2 == net and sh.distance(Point(vx, vy)) < d / 2 for n2, vx, vy, d in base_v + new_v):
            continue
        if any(sh.distance(Point(vx, vy)) < d / 2 for vx, vy, d in fixed_v.get(net, [])):
            continue
        src = list(cells(Point(pd["x"], pd["y"]).buffer(.12), 0))
        far = pd["shp"][0].buffer(.35)
        vb = blocked(net, "v")
        vok = ~(vb[0] | vb[1])

        def goal(s, far=far, vok=vok):
            l, j, i = s
            return l == 0 and vok[j, i] and not far.contains(Point(X0 + i * S, Y0 + j * S))
        path, _ = astar(net, .25, src, goal)
        if path is None:
            fails.append((net, pd["ref"]))
            print("  FAIL via", net, pd["ref"])
            continue
        l, j, i = path[-1]
        emit(net, .25, path)
        new_v.append([net, round(X0 + i * S, 3), round(Y0 + j * S, 3), VD])
        add_copper(net, [0, 1], Point(X0 + i * S, Y0 + j * S).buffer(VD / 2))

order = sorted(RER, key=lambda n: (n in W40, n))
for net in order:
    w = .4 if net in W40 else .2
    gs = groups(net)
    if any(not c for c, _ in gs):
        print("  out of window", net, [r_ for c, r_ in gs if not c])
    gs = [g for g in gs if g[0]]
    gs.sort(key=lambda g: -len(g[0]))
    tree = set(gs[0][0])
    rest = gs[1:]
    while rest:
        tl = list(tree)[::max(1, len(tree) // 300)]
        rest.sort(key=lambda g: min(abs(a[1] - c[1]) + abs(a[2] - c[2]) for a in list(g[0])[:20] for c in tl))
        goal = rest.pop(0)
        path, _ = astar(net, w, list(tree), goal[0])
        if path is None:
            fails.append((net, goal[1]))
            print("  FAIL", net, goal[1])
            continue
        emit(net, w, path)
        tree |= set(path) | goal[0]
    print(net, "ok")

# GND・+3V3 の表面パッド（切り口の中）から内層へのビア
all_t, all_v = prune(base_t + new_t, base_v + new_v, CUTN)
json.dump(dict(tracks=new_t, vias=new_v), open(os.path.join(BUILD, "routes_ctrl.json"), "w", encoding="utf-8"), ensure_ascii=False)
for net, layer, w, p, q in all_t:
    t = pcbnew.PCB_TRACK(b)
    t.SetStart(V(*p))
    t.SetEnd(V(*q))
    t.SetWidth(MM(w))
    t.SetLayer(LAY[LN.index(layer)] if layer in LN else b.GetLayerID(layer))
    t.SetNet(b.FindNet(net))
    b.Add(t)
for net, x, y, d in all_v:
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(V(x, y))
    v.SetWidth(MM(d))
    v.SetDrill(MM(.3))
    v.SetNet(b.FindNet(net))
    b.Add(v)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(OUT)
print("new", len(new_t), "tracks", len(new_v), "vias; fails", fails)
