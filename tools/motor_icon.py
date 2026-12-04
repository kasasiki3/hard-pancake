"""裏のシルク用の小さいモータのアイコン（5010 を斜め上から見た形、mm、y下向き、裏から見た向き）。
使い方: python tools/motor_icon.py <出力フォルダ> <silhouette|line> [外径mm]
→ motor_icon_<style>.json（穴のない多角形）と motor_icon_<style>.png（確認用）
silhouette: 全体を塗り、窓・ねじ穴・ふたと本体の境だけを抜く。line: 全部細線、塗りなし。
シルクがつぶれないよう、線幅・抜きの幅は 0.18mm 以上にしてある（2026-12-04）。"""
import json, math, sys
import numpy as np
from shapely.geometry import Polygon, LineString, Point, MultiPolygon, box as sbox
from shapely.ops import unary_union
from shapely import affinity

OUT, STYLE = sys.argv[1], sys.argv[2]
D = float(sys.argv[3]) if len(sys.argv) > 3 else 15.0
s = D / 27.0                     # 大きい版（外径27mm）からの縮尺
R = 13.5 * s
K = 0.56
CAP = 1.0 * s
H = 5.4 * s
SMALL = D < 8                    # 小さいとき（2026-12-04、5mm）はねじ穴・線・面取りを省き、軸とスポークを細くする
RIM = 12.0 * s if not SMALL else R - 0.4
HUB = 4.7 * s if not SMALL else 0.75
SPOKE = max(2.1 * s, 0.9) if not SMALL else 0.32
LW = 0.18                        # 線幅
GAP = 0.22                       # 抜きの幅

def proj(u, v, dz=0.0):
    return (u, v * K + dz)

def ell(r, dz=0.0, a0=0, a1=2 * math.pi, n=240):
    return [proj(r * math.cos(a), r * math.sin(a), dz) for a in np.linspace(a0, a1, n)]

def pg(g, dz=0.0):
    return affinity.translate(affinity.scale(g, 1, K, origin=(0, 0)), 0, dz)

def line(pts, w=LW):
    return LineString(pts).buffer(w / 2, cap_style=1, join_style=1)

# 上面の窓（平面で作って射影）
ring = Point(0, 0).buffer(RIM, 256).difference(Point(0, 0).buffer(HUB, 256))
spokes = unary_union([affinity.rotate(LineString([(0, 0), (R, 0)]).buffer(SPOKE / 2, cap_style=2), a, origin=(0, 0))
                      for a in np.arange(5) * 72 + 126])
rr = 0.7 * s + 0.15 if not SMALL else 0.12
win = pg(ring.difference(spokes).buffer(-rr).buffer(rr))
holes = [affinity.translate(affinity.scale(Point(0, 0).buffer(max(0.75 * s, 0.32), 64), 1, K),
                            *proj(3.0 * s * math.cos(math.radians(a)), 3.0 * s * math.sin(math.radians(a))))
         for a in (45, 135, 225, 315)]
SR, SH = (max(1.05 * s, 0.55), 2.0 * s) if not SMALL else (0.28, 0.45)
if SMALL:
    holes = []
shaft_side = Polygon(ell(SR, -SH, 0, math.pi) + ell(SR, 0, 0, math.pi)[::-1]).buffer(0)
shaft_top = Polygon(ell(SR, -SH)).buffer(0)
top_face = Polygon(ell(R)).buffer(0)
body = Polygon(ell(R, 0, 0, math.pi) + ell(R, CAP + H, 0, math.pi)[::-1]).buffer(0)   # ふた＋本体の側面
seam = LineString(ell(R, CAP, 0, math.pi))                                           # ふたと本体の境

# 線（3本、左の側面から出る）
a0 = math.radians(160)
sx, sy = proj(R * math.cos(a0), R * math.sin(a0), CAP + H * 0.55)
wires = []
for j, off in enumerate((-0.6, 0.0, 0.6)):
    pts = [(sx + 0.2 - 3.6 * s * t, sy + off * s * 1.4 + 2.0 * s * t * t + j * 0.2 * s * t) for t in np.linspace(0, 1, 30)]
    wires.append(LineString(pts))
WW = max(0.5 * s, 0.3)

if STYLE == "silhouette":
    art = unary_union([top_face, body])
    art = art.difference(win.buffer(0))                               # 窓を抜く
    # 円筒の右側に縦の抜きを並べて陰影にする（端ほど詰める）
    for f in ((0.62, 0.78, 0.89, 0.96) if not SMALL else (0.72, 0.9)):
        x = R * f
        y0 = math.sqrt(max(R * R - x * x, 0)) * K
        art = art.difference(LineString([(x, y0 + CAP + GAP), (x, y0 + CAP + H + 0.5)]).buffer(GAP / 2, cap_style=2))
    art = art.difference(seam.buffer(GAP / 2))                         # ふたと本体の境
    if not SMALL:
        art = art.difference(LineString(ell(R - 0.45 * s - 0.2, 0)).buffer(GAP / 2))   # ふちの面取り
    for h in holes:
        art = art.difference(h)
    shaft = shaft_side.union(shaft_top)
    art = art.difference(shaft.buffer(GAP)).union(shaft)               # 軸のまわりを抜いて軸を置く
    art = art.difference(LineString(ell(SR, -SH, 0, math.pi)).buffer(GAP / 2))   # 軸の上面と側面の境
    wire_g = unary_union([w.buffer(WW / 2, cap_style=1) for w in wires])
    if not SMALL:
        art = art.union(wire_g.difference(body.buffer(-0.01)))
elif STYLE == "line":
    parts = [line(ell(R)), line(ell(R, CAP, 0, math.pi)), line(ell(R, CAP + H, 0, math.pi)),
             line([proj(R, 0), proj(R, 0, CAP + H)]), line([proj(-R, 0), proj(-R, 0, CAP + H)])]
    for w in (win.geoms if hasattr(win, "geoms") else [win]):
        parts.append(line(list(w.exterior.coords)))
    for h in holes:
        parts.append(h.exterior.buffer(LW / 2))
    parts += [line(ell(SR, -SH)), line([proj(SR, 0, -SH), proj(SR, 0)]), line([proj(-SR, 0, -SH), proj(-SR, 0)]),
              line(ell(SR, 0, 0, math.pi))]
    for w in wires:
        cut = w.difference(body)
        parts.append(cut.buffer(LW / 2, cap_style=1))
    art = unary_union(parts).difference(shaft_side.buffer(-0.01).difference(shaft_top.buffer(0.01)))
    art = art.union(line(ell(SR, 0, 0, math.pi)))
else:
    raise SystemExit("style: silhouette | line")

art = art.buffer(0.02).buffer(-0.02)       # 細すぎるかけらを落とす

def split_holes(p):
    """穴のある多角形を、穴を通る縦線で切って穴のない多角形に分ける（KiCad の keyhole の跡を出さない）"""
    if not p.interiors:
        return [p]
    h = p.interiors[0]
    cx = (min(h.coords.xy[0]) + max(h.coords.xy[0])) / 2
    x0, y0, x1, y1 = p.bounds
    out = []
    for g in (p.intersection(sbox(x0 - 1, y0 - 1, cx, y1 + 1)), p.intersection(sbox(cx, y0 - 1, x1 + 1, y1 + 1))):
        for q in (g.geoms if hasattr(g, "geoms") else [g]):
            if q.geom_type == "Polygon" and q.area > 1e-4:
                out += split_holes(q)
    return out

polys = []
for p in (list(art.geoms) if isinstance(art, MultiPolygon) else [art]):
    if p.area > 0.01:
        polys += split_holes(p)
minx, miny, maxx, maxy = art.bounds
print("%s: %.1f x %.1f mm, %d polys" % (STYLE, maxx - minx, maxy - miny, len(polys)))
json.dump({"bounds": art.bounds, "polys": [{"ext": list(p.exterior.coords), "holes": []} for p in polys]},
          open(f"{OUT}/motor_icon_{STYLE}.json", "w"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(4, 4 * (maxy - miny + 2) / (maxx - minx + 2)), dpi=200)
fig.patch.set_facecolor("#1d3b22"); ax.set_facecolor("#1d3b22")
for p in polys:
    ax.fill(*p.exterior.xy, color="white", lw=0)
ax.set_xlim(minx - 1, maxx + 1); ax.set_ylim(maxy + 1, miny - 1); ax.set_aspect("equal"); ax.axis("off")
fig.savefig(f"{OUT}/motor_icon_{STYLE}.png", bbox_inches="tight", facecolor=fig.get_facecolor())
