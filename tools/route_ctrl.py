"""エンコーダ周り・リセット・LED・SWD・VBUS分圧、パワー段を動かした後の配線（2026-11-26、KiCad 10付属のpythonで実行）。

  <KiCad>/bin/python tools/gen_pcb.py place     配置 → build/placed.kicad_pcb
  <KiCad>/bin/python tools/route_ctrl.py        → kicad/pancake.kicad_pcb（新しく引いた線は build/routes_ctrl.json）
  <KiCad>/bin/python tools/post_route.py        仕上げ: 束の下のIn2をGND・後から変えた線とビア（2026-11-28〜、同じファイルを上書き）

tools/routes_92.json（92mm版の配線、51bbd18）を固定で入れ、動かした部品につながるネットだけ、右側（x>=CUT_X）・SWD端子の旧位置・パワー段で切る。
切り口から先の余り（どこにもつながらない線）を消し、残った塊とパッドを表裏2層の迷路法（route_enc.py と同じ）でつなぐ。
GND・+3V3の表面パッドは、近くにビアを打って内層へ落とす。
"""
import heapq
import re
import json
import os

import numpy as np
import pcbnew
import shapely
from shapely.geometry import LineString, Point, Polygon, box

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "tools", "build")
OUT = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
MOVED = ("U4", "U5", "R21", "R22", "R23", "R24", "R25", "R26", "U7", "U8", "U9", "C48", "JP1", "JP2", "JP3", "JP4", "J7", "SW1", "D4", "D5",
         "R19", "R20", "R1", "J5", "J6", "C49", "C50", "R39", "D7", "D8", "D9", "TP13", "NT7",
         # 2026-11-29 絶縁CANをISO1044BDR＋L78M05に変更
         "U6", "U10", "C39", "C40", "C41", "C42", "C43",
         # 2026-12-01 エンコーダ2のバッファの入力のプルアップ（査読r1130の#7）
         "R41", "R42", "R43",
         # 2026-12-02 RJ45を秋月7810-8P8Cへ変更・移動
         "J8", "J9") + tuple(
    # 2026-11-26 パワー段を横並びに作り直した（スナバ・相ごとのNTCも追加）
    "Q1 Q2 Q3 Q4 Q5 Q6 R11 R13 R15 C45 C46 C47 C60 C61 C62 NT1 NT2 NT3 NT4 NT5 NT6 J2 J3 J4 TP1 TP2 TP3 TP4 TP5 TP6 TP7 TP8 TP9 "
    "R31 R32 R33 R34 R35 R36 R37 R38 C51 C52 C53 C54 C55 C56 C57 C58 C59 TH1 TH2 TH3".split())
DY = 5.0    # gen_pcb.py と同じ（2026-11-29 H=68→73mm）
PLANE = ("GND", "+3V3", "VBUS")
CUT_X = 70.4
CUT_BOXES = [(59.3, 1.5, 73.3, 8.8),   # SWD端子の旧位置
             (10, 34.5, 72, 68 + DY),   # パワー段（C1〜C3がy=35へ下がったので34.5から切る。DRVからの束は y=39 で固定線とつなぐ）
             (65.3, 14.5, 68.6, 19.2),   # マイコンの右（PA2・PA3を出すため、隣のISENSE_A等も引き直す）
             (16.8, 8.6, 29.0, 26.6),
             (0.5, 8.5, 16.8, 41.0),    # 2026-12-02 RJ45（7810-8P8C）周辺を引き直し
             (10.5, 0.5, 38.5, 17.5)]    # 2026-11-29 絶縁CAN（U6をISO1044に、島の上にU10）   # CANの島のジャンパ（2026-11-29 ピンヘッダに変更）。左端はJ9からCAN2Lへの斜めの線（端16.7）を残す位置
EXTRA = ("/パワー段/ISENSE_A",)
W40 = ("+5V", "/制御 (MCU・CAN・エンコーダ)/SWD_5V")
CLR = .2
VD = .5
X0, Y0, X1, Y1 = 4.0, .5, 91.4, 67.8 + DY
S = .1
NX, NY = int((X1 - X0) / S) + 1, int((Y1 - Y0) / S) + 1
LAY = [pcbnew.F_Cu, pcbnew.B_Cu]
LN = ["F.Cu", "B.Cu"]
MM = pcbnew.FromMM
gx, gy = np.meshgrid(X0 + np.arange(NX) * S, Y0 + np.arange(NY) * S)
BOARD = box(4.5, 4.5, 87.5, 63.5 + DY).buffer(4.5, 32)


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
RER = sorted(n for n in nets_of_moved | set(EXTRA) if n and n not in PLANE and not n.startswith("unconnected-"))
CUTN = set(RER) | set(PLANE)
print("reroute", len(RER), RER)

# 前回の配線を入れる。対象ネットは切り口の中の線・ビアを除く
r = json.load(open(os.path.join(ROOT, "tools", "routes_92.json"), encoding="utf-8"))
# 2026-11-29 JP5・JP6をやめ、エンコーダの電源を直結にした（ENC1=+3V3、ENC2=+5V）。前の配線のネット名を今の名前へ
RENAME = {"Net-(J5-Pin_1)": "+3V3", "Net-(J6-Pin_1)": "+5V",
          # 2026-11-29 GLxにショットキー（D7〜D9）を足したので、低側のゲートのネット名がカソードの名前になった
          "Net-(Q2-G)": "Net-(D7-K)", "Net-(Q4-G)": "Net-(D8-K)", "Net-(Q6-G)": "Net-(D9-K)",
          # 2026-11-29 絶縁CANをISO1044＋L78M05に。RJ45の4-5番（バスの12V）はL78M05の入力の名前になった
          "Net-(J8-Pad4)": "Net-(U10-IN)"}
for t in r["tracks"] + r["vias"]:
    t[0] = RENAME.get(t[0], t[0])
# 2026-11-29 TP13（VCP）をC15の左へ移したので、前のTP13（39.4,30.2）へ下りていたVCPの枝を消す。
# さらにH=73mm化でD7・D9をU2直下へ移すため、GLA（via 38.6,27.1より先）とGLC・SHC・GHC（ファンアウト後 y>=28.7）を切り直してD7・D9のパッドを通す
DROP_BASE = [("Net-(U2-VCP)", (36.45, 25.62, 39.6, 30.0)),
             ("Net-(D7-K)", (25.0, 27.2, 39.0, 39.0)),
             ("Net-(D9-K)", (43.5, 28.7, 62.5, 39.0)),
             ("Net-(J4-Pin_1)", (43.5, 28.8, 62.5, 39.0)),
             ("Net-(Q5-G)", (43.5, 28.7, 62.5, 39.0))]


def dropped(net, p, q):
    return any(net == n and any(a <= x <= c and b <= y <= d for x, y in (p, q)) for n, (a, b, c, d) in DROP_BASE)


base_t, base_v = [], []
NETNAMES = {n for f in b.Footprints() for n in (p.GetNetname() for p in f.Pads())} | {z.GetNetname() for z in b.Zones()}
r["tracks"] = [t for t in r["tracks"] if t[0] in NETNAMES]    # 今の回路に無いネット（CA-IS2062AのVISOなど）の線・ビアは捨てる
r["vias"] = [v for v in r["vias"] if v[0] in NETNAMES]
for net, layer, w, p, q in r["tracks"]:
    if net in CUTN and (in_cut(*p) or in_cut(*q)) or dropped(net, p, q):
        continue
    base_t.append([net, layer, w, tuple(p), tuple(q)])
for net, x, y, d in r["vias"]:
    if net in CUTN and in_cut(x, y) or dropped(net, (x, y), (x, y)):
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
            drop_t, drop_v, shrink = set(), set(), {}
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
                        # 途中に別の線の端・ビアがつながっていれば、そこまで縮める（まるごと消すと、つながりが切れる）
                        sg = segs[k]
                        cand = [Point(t2[3]) for k2, t2 in enumerate(ts) if k2 != k and t2[1] == layer for _ in (0,)
                                if sg.distance(Point(t2[3])) < .02] + \
                               [Point(t2[4]) for k2, t2 in enumerate(ts) if k2 != k and t2[1] == layer if sg.distance(Point(t2[4])) < .02] + \
                               [Point(x, y) for _, x, y, d in vs if sg.distance(Point(x, y)) < .02]
                        cand = [c_ for c_ in cand if c_.distance(pt) > .02]
                        if cand:
                            c_ = min(cand, key=lambda c_: c_.distance(pt))
                            nt = list(ts[k])
                            nt[3 if e is p else 4] = (round(c_.x, 4), round(c_.y, 4))
                            if Point(nt[3]).distance(Point(nt[4])) > .01:
                                shrink[k] = nt
                            else:
                                drop_t.add(k)
                        else:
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
            if not drop_t and not drop_v and not shrink:
                break
            ts = [shrink.get(k, t) for k, t in enumerate(ts) if k not in drop_t] + add_t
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
SIZES = {"t2": CLR + .1, "t4": CLR + .2, "v": CLR + VD / 2,
         # 規則（0.15mm）に格子の丸めの分だけ足した余白。マイコンの右のピン8〜11の出口だけで使う
         "t2s": .17 + .1, "vs": .17 + VD / 2}
TIGHT = ("/制御 (MCU・CAN・エンコーダ)/VBUS_SENSE", "/パワー段/ISENSE_A", "/パワー段/NTC_A", "/パワー段/NTC_B")
cnt = {k: np.zeros((2, NY, NX), np.int16) for k in SIZES}
own = {}   # net -> [(size, li, j0, i0, m)]
# 2026-11-29 ntc_hv を0.5→0.25mmへ緩和（kicad/pancake.kicad_dru と合わせる）
NTCN = ("/パワー段/NTC_A", "/パワー段/NTC_B", "/パワー段/NTC_SENSE")
HVRE = re.compile(r"VBUS|Net-\(J[234]-Pin_1\)|Net-\(Q\d-G\)|Net-\(D[789]-K\)|Net-\(C5\d-Pad1\)|Net-\(C4\d-Pad2\)")
KEEP = {g: {"t": np.zeros((2, NY, NX), bool), "v": np.zeros((2, NY, NX), bool)} for g in ("hv", "ntc")}


def add_copper(net, li_list, q, keep=True):
    g = "ntc" if net in NTCN else ("hv" if HVRE.fullmatch(net or "") else None)
    if keep and g:
        for k, e in (("t", .25 + .2 + .02), ("v", .25 + VD / 2 + .02)):
            for li in li_list:
                rr = raster(q.buffer(e))
                if rr is not None:
                    j0, i0, m = rr
                    KEEP[g][k][li, j0:j0 + m.shape[0], i0:i0 + m.shape[1]] |= m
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
# パワー段の中（FETの列とHFループ・SHの帯）には、ルーターが引く信号線を通さない。ゲート・検出線の束は gen_pcb.py で固定済み。
# 相の中心は gen_pcb.py の COLS と同じ。表面はモーターパッドまで、裏面はFETの下まで（NTCのビアは y=57.2 なので裏面から外へ出られる）
for c in (20.8, 40.2, 57.6):
    add_copper("", [0], box(c - 8.7, 43.6 + DY, c + 8.7, 64.8 + DY))
    add_copper("", [1], box(c - 6.5, 43.6 + DY, c + 6.5, 56.6 + DY))
# 2026-11-28 C相のシャントのGND端の島（パッド2の右と下のビア、gen_pcb.py の SHUNT_GND_C）。NTCの線を島の外（右）へ出す
add_copper("", [0], box(63.9, 43.6 + DY, 68.6, 50.2 + DY))
# 裏面もシャントのGND端（パッド2）の下は通さない。#2で検出線を隙間から取るようにしたら、ここが空いてNTC_Aが通り、マイコンの近くでNTC_Bの道をふさいだ
add_copper("", [1], box(63.9, 43.6 + DY, 67.3, 56.6 + DY))
# フットプリントの銅の図形（ネットタイのパッドの間の銅など）。パッドではないので別に足す
for f in b.Footprints():
    for g in f.GraphicalItems():
        for li, l in enumerate(LAY):
            if g.IsOnLayer(l):
                for q in poly_of(g, l):
                    add_copper("", [li], q)
for n, lst in zones_by_net.items():
    if n in ("GND", "GND_ISO"):
        continue    # 表裏の全面GNDは障害物にしない（後で充填）
    for li, pg in lst:
        add_copper(n, [li], pg, keep=False)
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

# はんだを載せる表面のパッドの中にはビアを打たない（打つと穴埋めが要る。2026-11-27）。混んだ所で引けないときだけ NOVIA_T に緩める
NOVIA = np.zeros((NY, NX), bool)
NOVIA_T = np.zeros((NY, NX), bool)
# 2026-11-29 In2のVBUSの首（DRVの右下、x=41〜42.4、gen_pcb.py の VBUS_IN2）にビアを打つと、DRVの左のVBUS（C12・C13・C15）が
# 切り離される。首とその両側0.4mmにはビアを打たない
_nv = shapely.contains_xy(box(40.6, 26.6, 42.8, 36.4 + DY), gx, gy)
NOVIA |= _nv
NOVIA_T |= _nv
# 穴どうしの間隔（穴0.3mm、規則0.25mm → 中心で0.55mm）。ネットに関係なく効く
HOLES = np.zeros((NY, NX), bool)


def add_hole(x, y, dia=.3):
    rr = raster(Point(x, y).buffer(dia / 2 + .25 + .15 + .01))
    if rr is not None:
        j0, i0, m = rr
        HOLES[j0:j0 + m.shape[0], i0:i0 + m.shape[1]] |= m


for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        add_hole(t.GetPosition().x / 1e6, t.GetPosition().y / 1e6)
for f in b.Footprints():
    for p in f.Pads():
        if p.GetDrillSizeX() > 0:
            add_hole(p.GetPosition().x / 1e6, p.GetPosition().y / 1e6, p.GetDrillSizeX() / 1e6)
for net_, x, y, d in base_v:
    add_hole(x, y)
for f in b.Footprints():
    for p in f.Pads():
        if p.GetDrillSizeX() == 0 and p.IsOnLayer(pcbnew.F_Paste):
            for q in poly_of(p, pcbnew.F_Cu):
                for arr, e in ((NOVIA, .35), (NOVIA_T, .05)):    # 0.35mmより近いとJLCでインクで塞げない
                    rr = raster(q.buffer(VD / 2 + e))
                    if rr is not None:
                        j0, i0, m = rr
                        arr[j0:j0 + m.shape[0], i0:i0 + m.shape[1]] |= m


def blocked(net, key):
    c = cnt[key].copy()
    for k, li, j0, i0, m in own.get(net, []):
        if k == key:
            c[li, j0:j0 + m.shape[0], i0:i0 + m.shape[1]] -= m
    blk = c > 0
    return blk


def astar(net, w, srcs, goal, tight=False):
    """goal はセルの集合か、(l, j, i) を受けて真偽を返す関数。tight: 余白を規則ぎりぎりにする"""
    tight = tight or net in TIGHT
    blk = blocked(net, "t4" if w > .3 else ("t2s" if tight else "t2"))
    blk |= ~shapely.contains_xy(BOARD.buffer(-(.3 + w / 2)), gx, gy)[None]
    vb = blocked(net, "vs" if tight else "v")
    vblk = vb[0] | vb[1] | ~shapely.contains_xy(BOARD.buffer(-(.3 + VD / 2)), gx, gy) | (NOVIA_T if tight else NOVIA) | HOLES
    other = "hv" if net in NTCN else ("ntc" if HVRE.fullmatch(net) else None)
    if other:
        blk = blk | KEEP[other]["t"]
        vblk = vblk | KEEP[other]["v"][0] | KEEP[other]["v"][1]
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
            add_hole(a[1], a[2])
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
    # 同じネットのゾーン（SH・SPのベタなど）の上のパッドは、すでにつながっている
    for li, pg in zones_by_net.get(net, []):
        items.append(({li: pg}, cells(pg.buffer(-.3), li), None))
    # gen_pcb.py の固定の線・ビア（束やパッド内のビア）もつながりに入れる
    for li, sg, w in fixed_t.get(net, []):
        items.append(({li: sg.buffer(w / 2)}, cells(sg.buffer(.06), li), None))
    fv = [(net, x, y, d) for x, y, d in fixed_v.get(net, [])]
    for n2, x, y, d in base_v + new_v + fv:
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
# NTCの線の出口の下書き: 裏面でFETの列の下を左へ、モーターパッドの左を下り、下端で表面へ（相ごとに高さをずらして重ねない）。
# 使われなかった部分は最後の整理で消える
for i, (ref, c) in enumerate((("TH2", 20.8), ("TH3", 40.2), ("TH1", 57.6))):
    nn = next(pd for lst in pads_by_net.values() for pd in lst if pd["ref"] == ref and pd["num"] == "1")
    ntc_net = next(n for n, lst in pads_by_net.items() if nn in lst)
    yb = round(65.2 + DY + .6 * i, 2)
    # 2026-11-28 #7: ビアは gen_pcb.py の NTC_VIA（c-1.9, 57.65+DY）。GHのビア(c-2.0, 56.6+DY)・モーターパッドから0.5mm以上離す
    for p_, q_ in (((c - 1.9, 57.65 + DY), (c - 3.9, 57.65 + DY)), ((c - 3.9, 57.65 + DY), (c - 3.9, yb))):
        new_t.append([ntc_net, "B.Cu", .2, p_, q_])
        add_copper(ntc_net, [1], LineString([p_, q_]).buffer(.1))
    new_v.append([ntc_net, c - 3.9, yb, VD])
    add_hole(c - 3.9, yb)
    add_copper(ntc_net, [0, 1], Point(c - 3.9, yb).buffer(VD / 2))
# GND・+3V3 の表面パッド（切り口の中）から内層へのビア。信号より先に場所を取る
for net in ("GND", "+3V3"):
    for pd in pads_by_net[net]:
        x, y = pd["x"], pd["y"]
        if not pd["smd"] or 0 not in pd["shp"] or not (X0 + 1 < x < X1 and Y0 < y < Y1 - 1) or pd["ref"].startswith("NT") or pd["ref"] in ("R11", "R13", "R15"):    # シャントのGND端は横のGNDの島のビアで落とす
            continue
        # +3V3は内層にしか面が無いので、線もビアも無いパッドは全部。GNDは表面のベタがあるので切り口の近くだけ
        if net == "GND" and not (in_cut(x, y) or pd["ref"] in MOVED or any(a - 1 <= x <= c + 1 and b_ - 1 <= y <= d + 1 for a, b_, c, d in CUT_BOXES)):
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
        vok = ~(vb[0] | vb[1] | NOVIA | HOLES)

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
        add_hole(X0 + i * S, Y0 + j * S)

# マイコンの右のピン8〜11（VBUS_SENSE・ISENSE_A・NTC_A・NTC_B）は出口を取り合うので、近い2本を先に、NTCを次に
FIRST = ("Net-(Q5-G)", "Net-(J4-Pin_1)", "Net-(D9-K)", "Net-(D7-K)", "Net-(U2-VDRAIN)",
         "/制御 (MCU・CAN・エンコーダ)/VBUS_SENSE", "/パワー段/ISENSE_A", "Net-(U3-PB9)", "Net-(U3-PB10)",
         "Net-(U3-PB3)", "Net-(U3-PB4)", "Net-(U3-PB5)")    # ゲート・VDRAIN・LEDを先に引いて道をふさがれないようにする
NTC_ORDER = {}
order = sorted(RER, key=lambda n: (n not in FIRST, FIRST.index(n) if n in FIRST else 99, "NTC" not in n, NTC_ORDER.get(n, 9), n in W40, n))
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
        used = w
        # 引けなければ、細い線（0.25mm）→ 余白を詰めた0.2mmの線で試す（SOT-23-6の真ん中のピンなど出口が狭い所）
        for ww, tg in ((.25, False), (.2, True)):
            if path is not None or (ww >= w and not tg):
                continue
            path, _ = astar(net, ww, list(tree), goal[0], tg)
            if path is not None:
                used = ww
                print("  narrow", net, goal[1], ww, tg)
        if path is None:
            fails.append((net, goal[1]))
            print("  FAIL", net, goal[1])
            continue
        emit(net, used, path)
        tree |= set(path) | goal[0]
    print(net, "ok")

# GND・+3V3 の表面パッド（切り口の中）から内層へのビア
all_t, all_v = prune(base_t + new_t, base_v + new_v, CUTN)


def split_tees(ts):
    """線の端が別の線の途中に乗っているとき、その別の線を端の点で2本に分ける（KiCadはT字の途中をつながりと見ない）"""
    changed = True
    while changed:
        changed = False
        for k, (net, layer, w, p, q) in enumerate(ts):
            sg = LineString([p, q])
            for k2, t2 in enumerate(ts):
                if k2 == k or t2[0] != net or t2[1] != layer:
                    continue
                for e in (t2[3], t2[4]):
                    pe = Point(e)
                    if sg.distance(pe) < .01 and pe.distance(Point(p)) > .02 and pe.distance(Point(q)) > .02:
                        ts[k] = [net, layer, w, p, tuple(e)]
                        ts.append([net, layer, w, tuple(e), q])
                        changed = True
                        break
                if changed:
                    break
            if changed:
                break
    return ts


all_t = split_tees([list(t) for t in all_t])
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
# ビアの無いGND・GND_ISOの島（表・裏）に、空いている所を探してビアを打つ（切り口の整理で古いビアが消えた所など。
# GND_ISOは2026-11-29 絶縁CANの作り直しで、表面のESD・終端のコンデンサの片がつながらなくなったので足した）
added = 0
for GNET in ("GND", "GND_ISO"):
    gv = [Point(t.GetPosition().x / 1e6, t.GetPosition().y / 1e6) for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == GNET]
    gv += [Point(p.GetPosition().x / 1e6, p.GetPosition().y / 1e6) for f in b.Footprints() for p in f.Pads() if p.GetNetname() == GNET and p.GetDrillSizeX() > 0]
    vb = blocked(GNET, "v")
    vok = ~(vb[0] | vb[1] | NOVIA | HOLES)
    for z in b.Zones():
        if z.GetNetname() != GNET:
            continue
        for li, l in enumerate(LAY):
            if not z.IsOnLayer(l):
                continue
            fp = z.GetFilledPolysList(l)
            for k in range(fp.OutlineCount()):
                ol = fp.Outline(k)
                pg = Polygon([(ol.CPoint(j).x / 1e6, ol.CPoint(j).y / 1e6) for j in range(ol.PointCount())]).buffer(0)
                if any(pg.contains(v) for v in gv):
                    continue
                inner = pg.buffer(-(VD / 2 + .05))
                if inner.is_empty:
                    continue
                m = shapely.contains_xy(inner, gx, gy) & vok
                js, is_ = np.nonzero(m)
                if len(js) == 0:
                    print("  %s island without via" % GNET, round(pg.centroid.x, 1), round(pg.centroid.y, 1))
                    continue
                c0 = inner.centroid
                n = int(np.argmin((X0 + is_ * S - c0.x) ** 2 + (Y0 + js * S - c0.y) ** 2))
                x, y = round(X0 + is_[n] * S, 3), round(Y0 + js[n] * S, 3)
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(V(x, y))
                v.SetWidth(MM(VD))
                v.SetDrill(MM(.3))
                v.SetNet(b.FindNet(GNET))
                b.Add(v)
                gv.append(Point(x, y))
                add_hole(x, y)
                vok &= ~HOLES
                added += 1
if added:
    print("GND stitching vias", added)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(OUT)
print("new", len(new_t), "tracks", len(new_v), "vias; fails", fails)
