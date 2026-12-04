"""5010 BLDC の斜め上からの線画をシルク用ポリゴンで作る（mm、y下向き、裏から見た向き）。
使い方: python tools/motor_art.py tools -2 → tools/motor_art.json（穴のない多角形と型番の外形）と motor_art.png（確認用）"""
import json, math, sys
import numpy as np
from shapely.geometry import Polygon, LineString, Point, MultiPolygon, box as sbox
from shapely.ops import unary_union
from shapely import affinity
from matplotlib.textpath import TextPath
from matplotlib.font_manager import FontProperties

LW = 0.18          # 線幅
R = 13.5           # 外径の半分
K = 0.56           # 楕円のつぶれ（見下ろし角）
CAP = 1.0          # 銀のふたの厚み（画面上）
H = 5.4            # 本体の高さ（画面上）
RIM = 12.0         # 窓の外周
HUB = 4.7          # 窓の内周（ハブ）
SPOKE = 2.1        # スポーク幅
DEPTH = 1.3        # 窓の奥のコイルの沈み（画面上）
LABEL = ""          # 本体に抜く文字（2026-12-04 本人の指示で型番は入れない）
SHIFT = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0   # 文字を円筒に沿ってずらす（mm、ビア避け）

def proj(u, v, dz=0.0):
    return (u, v * K + dz)

def ell(r, dz=0.0, a0=0, a1=2 * math.pi, n=240):
    t = np.linspace(a0, a1, n)
    return [proj(r * math.cos(a), r * math.sin(a), dz) for a in t]

def stroke(pts, w=LW, closed=False):
    if closed:
        pts = list(pts) + [pts[0]]
    return LineString(pts).buffer(w / 2, cap_style=1, join_style=1)

def proj_geom(g, dz=0.0):
    return affinity.translate(affinity.scale(g, 1, K, origin=(0, 0)), 0, dz)

ink = []

# --- 本体（ベル）: 側面を塗りつぶし、型番を抜く
side_top = ell(R, CAP, 0, math.pi)            # ふたと本体の境（手前の半分）
side_bot = ell(R, CAP + H, 0, math.pi)
bell = Polygon(side_top + side_bot[::-1]).buffer(0)
# ふた（銀）の側面: 外周の手前半分と本体の境のあいだは線だけ
ink.append(stroke(ell(R, 0, 0, math.pi)))
ink.append(stroke([proj(R, 0), proj(R, 0, CAP)]))
ink.append(stroke([proj(-R, 0), proj(-R, 0, CAP)]))

# 型番を円筒に巻き付ける
fp = FontProperties(family="DejaVu Sans", weight="bold")
tp = TextPath((0, 0), LABEL or "x", size=2.1, prop=fp)
txt_polys = []
bb = tp.get_extents()
tw = bb.width
for poly in tp.to_polygons():
    if len(poly) < 3:
        continue
    out = []
    for x, y in poly:
        s = x - bb.x0 - tw / 2 + SHIFT   # 弧長（中心から）
        th = s / R
        u = R * math.sin(th)
        v = R * math.cos(th)
        yy = CAP + H * 0.5 + 1.15 - y      # 本体の高さの中ほど
        out.append(proj(u, v, yy - K * R + K * R))
    txt_polys.append(Polygon(out).buffer(0))
# TextPath は外形と穴を別々に返すので偶奇で合成
text = Polygon()
for p in txt_polys:
    text = text.symmetric_difference(p)
# 実際の円筒の位置へ（proj の v 成分ぶんは上で入っている）
if LABEL:
    bell = bell.difference(text.buffer(0.02))
# 本体の下の縁の陰を少し太く
ink.append(bell)

# --- ふたの上面
ink.append(stroke(ell(R, 0), closed=True))
# 外周のふちの面取り
ink.append(stroke(ell(R - 0.55, 0), w=0.15, closed=True))

# 窓（上面の平面で作ってから射影）
ring = Point(0, 0).buffer(RIM, 256).difference(Point(0, 0).buffer(HUB, 256))
spokes = unary_union([
    affinity.rotate(LineString([(0, 0), (R, 0)]).buffer(SPOKE / 2, cap_style=2), a, origin=(0, 0))
    for a in np.arange(5) * 72 + 90 + 36])
win_flat = ring.difference(spokes).buffer(-0.7).buffer(0.7)   # 角を丸める
windows = [w for w in win_flat.geoms]
win_proj = unary_union([proj_geom(w) for w in windows])
for w in windows:
    pw = proj_geom(w)
    ink.append(stroke(list(pw.exterior.coords)))

# 窓の奥: ステータの歯とコイル（12スロット、少し下に沈めて視差を出す）
inner = win_proj.buffer(-LW * 1.2)
coils = []
for i in range(12):
    a = math.radians(i * 30 + 15)
    ca, sa = math.cos(a), math.sin(a)
    tx, ty = -sa, ca                       # 接線方向
    wid = 1.4
    r0, r1 = 5.8, 11.3
    # コイルの外形（角丸の長方形）
    box = Polygon([(r0 * ca + wid * tx, r0 * sa + wid * ty), (r1 * ca + wid * tx, r1 * sa + wid * ty),
                   (r1 * ca - wid * tx, r1 * sa - wid * ty), (r0 * ca - wid * tx, r0 * sa - wid * ty)])
    box = box.buffer(-0.5).buffer(0.5)
    coils.append(stroke(list(proj_geom(box, DEPTH).exterior.coords), w=0.16))
    # 巻線（接線方向の線を半径方向に並べる）
    r = r0 + 0.55
    while r < r1 - 0.4:
        p0 = (r * ca + (wid - 0.35) * tx, r * sa + (wid - 0.35) * ty)
        p1 = (r * ca - (wid - 0.35) * tx, r * sa - (wid - 0.35) * ty)
        seg = affinity.translate(affinity.scale(LineString([p0, p1]), 1, K, origin=(0, 0)), 0, DEPTH)
        coils.append(seg.buffer(0.075, cap_style=1))
        r += 0.62
ink.append(unary_union(coils).intersection(inner))

# --- ハブ: ねじ穴4つと軸
for i in range(4):
    a = math.radians(i * 90 + 45)
    c = proj(3.3 * math.cos(a), 3.3 * math.sin(a))
    hole = affinity.scale(Point(0, 0).buffer(0.75, 64), 1, K)
    hole = affinity.translate(hole, *c)
    ink.append(hole.difference(affinity.scale(hole, 0.45, 0.45)))
SR, SH = 1.05, 2.0
ink.append(Polygon(ell(SR, -SH, 0, math.pi) + ell(SR, 0, 0, math.pi)[::-1]).buffer(0))  # 軸の側面（塗り）
top = Polygon(ell(SR, -SH)).buffer(0)
ink.append(top.exterior.buffer(LW / 2))
# 軸の周りのつば
ink.append(stroke(ell(1.9, 0, 0, math.pi), w=0.15))

# --- 線（3本、左下の側面から出る）
start_a = math.radians(160)
sx, sy = proj(R * math.cos(start_a), R * math.sin(start_a), CAP + H * 0.55)
sleeve = Polygon([(sx + 0.3, sy - 1.0), (sx - 2.2, sy - 0.5), (sx - 2.2, sy + 1.7), (sx + 0.3, sy + 1.2)])
ink.append(sleeve.buffer(0.3).buffer(-0.3))
for j, off in enumerate((-0.15, 0.6, 1.35)):
    pts = []
    for t in np.linspace(0, 1, 30):
        x = sx - 2.0 - 4.2 * t
        y = sy + off + 2.2 * t * t + j * 0.25 * t
        pts.append((x, y))
    ink.append(LineString(pts).buffer(0.26, cap_style=1))
art = unary_union(ink)
# 本体とふたの境の線（塗りの上端）を見せるため、本体の上に細い隙間
gap = LineString(side_top).buffer(0.12)
art = art.difference(gap).union(LineString(side_top).buffer(0.0001))
art = art.buffer(0.001).buffer(-0.001)

def split_holes(p):
    """穴のある多角形を、穴を通る縦線で切って穴のない多角形に分ける（KiCad の keyhole の跡を出さない）"""
    if not p.interiors:
        return [p]
    h = p.interiors[0]
    cx = (min(h.coords.xy[0]) + max(h.coords.xy[0])) / 2
    x0_, y0_, x1_, y1_ = p.bounds
    left = p.intersection(sbox(x0_ - 1, y0_ - 1, cx, y1_ + 1))
    right = p.intersection(sbox(cx, y0_ - 1, x1_ + 1, y1_ + 1))
    out = []
    for g in (left, right):
        for q in (g.geoms if hasattr(g, "geoms") else [g]):
            if q.geom_type == "Polygon" and q.area > 1e-4:
                out += split_holes(q)
    return out
polys = []
for p in (list(art.geoms) if isinstance(art, MultiPolygon) else [art]):
    polys += split_holes(p)
textg = MultiPolygon() if not LABEL else text if text.geom_type == "MultiPolygon" else MultiPolygon([text])
minx, miny, maxx, maxy = art.bounds
print("size %.1f x %.1f mm, %d polys" % (maxx - minx, maxy - miny, len(polys)))
json.dump({"bounds": art.bounds, "polys": [
    {"ext": list(p.exterior.coords), "holes": []} for p in polys],
    "text": [list(q.exterior.coords) for q in textg.geoms]},
    open(sys.argv[1] + "/motor_art.json", "w"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch
from matplotlib.path import Path
fig, ax = plt.subplots(figsize=(8, 8 * (maxy - miny + 2) / (maxx - minx + 2)), dpi=150)
fig.patch.set_facecolor("#1d3b22"); ax.set_facecolor("#1d3b22")
for p in polys:
    verts, codes = [], []
    for ring_ in [p.exterior] + list(p.interiors):
        c = list(ring_.coords)
        verts += c; codes += [Path.MOVETO] + [Path.LINETO] * (len(c) - 2) + [Path.CLOSEPOLY]
    ax.add_patch(PathPatch(Path(verts, codes), fc="white", ec="none"))
ax.set_xlim(minx - 1, maxx + 1); ax.set_ylim(maxy + 1, miny - 1); ax.set_aspect("equal"); ax.axis("off")
fig.savefig(sys.argv[1] + "/motor_art.png", bbox_inches="tight", facecolor=fig.get_facecolor())
