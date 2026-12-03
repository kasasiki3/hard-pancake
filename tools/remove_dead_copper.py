"""遠い・浮いたベタを消す（2026-12-03、KiCad 10付属のpythonで実行）。何度実行しても同じ結果。

  <KiCad>/bin/python tools/remove_dead_copper.py --reset   既存の DEAD_CU を消して塗り直す
  <KiCad>/bin/python tools/remove_dead_copper.py           1パス（候補に DEAD_CU を置いて塗り直す）。"added 0" まで繰り返す
  （同じプロセスで基板を読み直すと swig の型が崩れるので、パスごとに別のプロセスで回す）

消す対象（どちらも同じ網のパッド・ビア・配線が中に無いもの）:
  - ぶら下がり: 幅1mm未満の首だけでつながる塊で、首の先が1か所にしか行かない（切っても他の接続は切れない）
  - ひげ: 幅1mm未満の行き止まりの細い銅（面積0.05mm²以上、大きさ・距離は問わない。2026-12-03 に絞りすぎて取り残したため）
消すと切り口に新しいひげ・塊ができるので、候補が無くなるまで繰り返す。
In2の束シールド（IN2_BUNDLE_GND、post_route.py）は意図して置いたものなので除く。
消し方: その層だけのルールエリア（ベタ禁止のみ、名前 DEAD_CU）を置いて塗り直す。元に戻すには DEAD_CU を消して塗り直す。
"""
import math
import os
import sys

import pcbnew
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
NAME = "DEAD_CU"
R = 0.5          # 幅 2R 未満を「細い」とみなす
FAR = 0.0        # ひげ: 最寄りのパッド/ビアからの距離（0=問わない）
MINLEN, MAXW = 0.0, 99.0
MINAREA = 0.05
# 消すと同じ網の塗りの間が切れる範囲（DRCの未接続で見つけた。2026-12-03）。この範囲に掛かる候補は消さない。
# 切り口の横で、KiCadの塗り直しが最小幅0.2mmを割った首を落とすので、shapelyの橋の判定だけでは防げなかった
KEEP = [("In2.Cu", "VBUS", box(33.6, 17.0, 42.4, 34.0)),   # In2 VBUSの上の帯（U2のVM側）と下の片のつなぎ
        ("F.Cu", "GND_ISO", Point(22.0, 1.15).buffer(0.3))]  # F.Cu GND_ISOの上の縁の細い帯
MM = pcbnew.FromMM

b = pcbnew.LoadBoard(PCB)
filler = pcbnew.ZONE_FILLER(b)
if "--reset" in sys.argv:
    for z in list(b.Zones()):
        if z.GetIsRuleArea() and z.GetZoneName().startswith(NAME):
            b.Remove(z)
    filler.Fill(b.Zones())
    b.Save(PCB)
    sys.exit()


def pts(o):
    return [(o.CPoint(n).x / 1e6, o.CPoint(n).y / 1e6) for n in range(o.PointCount())]


def polyset(ps):
    out = []
    for k in range(ps.OutlineCount()):
        out.append(Polygon(pts(ps.Outline(k)), [pts(ps.Hole(k, h)) for h in range(ps.HoleCount(k))]).buffer(0))
    return out


def geoms(g):
    return [] if g.is_empty else (list(g.geoms) if hasattr(g, "geoms") else [g])


n = found = 0
if True:
    fills, seeds, shield = {}, {}, {}
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for l in z.GetLayerSet().CuStack():
            fills.setdefault((l, z.GetNetname()), []).extend(polyset(z.GetFilledPolysList(l)))
            if z.GetZoneName() == "IN2_BUNDLE_GND":
                shield.setdefault(l, []).extend(polyset(z.GetFilledPolysList(l)))


    def add_seed(obj, l):
        ps = pcbnew.SHAPE_POLY_SET()
        obj.TransformShapeToPolygon(ps, l, 0, 5000, pcbnew.ERROR_INSIDE)
        seeds.setdefault((l, obj.GetNetname()), []).extend(polyset(ps))


    for fp in b.GetFootprints():
        for p in fp.Pads():
            for l in p.GetLayerSet().CuStack():
                add_seed(p, l)
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            for l in t.GetLayerSet().CuStack():
                add_seed(t, l)
        else:
            add_seed(t, t.GetLayer())

    cands = []
    Fmap = {}
    for (l, net), fl in fills.items():
        F = Fmap[(l, net)] = unary_union(fl)
        seed = unary_union(seeds.get((l, net), []))
        pv = unary_union([g for g in seeds.get((l, net), [])])  # パッド・ビア・配線
        body = F.buffer(-R, join_style=2).buffer(R, join_style=2).intersection(F)
        thin = F.difference(body.buffer(0.001))
        B = [g for g in geoms(body) if g.area > 0.05]
        T = [g for g in geoms(thin) if g.area > 0.02]
        Bs = [g.buffer(0.01) for g in B]
        for t in T:
            if t.intersects(seed):
                continue
            tb = t.buffer(0.01)
            if sum(tb.intersects(x) for x in Bs) > 1 or t.area < MINAREA:
                continue
            far = max(pv.distance(Point(c)) for c in t.exterior.coords) if not pv.is_empty else 99
            rr = list(t.minimum_rotated_rectangle.exterior.coords)
            length = max(math.dist(rr[0], rr[1]), math.dist(rr[1], rr[2]))
            if far >= FAR and length >= MINLEN and t.area / length <= MAXW:
                cands.append((l, net, "ひげ", t))
        for j, g in enumerate(B):
            if g.intersects(seed):
                continue
            links = [t for t in T if t.buffer(0.01).intersects(Bs[j])]
            others = set()
            for t in links:
                tb = t.buffer(0.01)
                if t.intersects(seed):
                    others.add("seed")
                others |= {k for k, x in enumerate(Bs) if k != j and tb.intersects(x)}
            if len(others) <= 1:
                cands.append((l, net, "ぶら下がり", unary_union([g] + links)))

    sh = {l: unary_union(v) for l, v in shield.items()}
    for l, net, kind, g in cands:
        if l in sh and g.intersection(sh[l]).area > 0.01:
            continue
        if any(b.GetLayerName(l) == kl and net == kn and g.intersects(kg) for kl, kn, kg in KEEP):
            continue
        # 消すと同じ網の塗りが2つ以上に分かれる（橋になっている）なら消さない
        rest = Fmap[(l, net)].difference(g.buffer(0.06, join_style=2))
        gb = g.buffer(0.12, join_style=2)
        if sum(1 for x in geoms(rest) if x.area > 0.01 and x.intersects(gb)) > 1:
            continue
        Fmap[(l, net)] = rest    # 同じパスで並んだ2本のつなぎを両方消さないよう、消した後の形で次を判定する
        for p in geoms(g.buffer(0.05, join_style=2).simplify(0.01)):
            z = pcbnew.ZONE(b)
            z.SetIsRuleArea(True)
            z.SetZoneName(NAME)
            z.SetLayer(l)
            z.SetDoNotAllowZoneFills(True)
            z.SetDoNotAllowTracks(False)
            z.SetDoNotAllowVias(False)
            z.SetDoNotAllowPads(False)
            z.SetDoNotAllowFootprints(False)
            ol = z.Outline()
            ol.NewOutline()
            for x, y in list(p.exterior.coords)[:-1]:
                ol.Append(MM(x), MM(y))
            b.Add(z)
            n += 1
            found += 1
        c = g.centroid
        print(f"{b.GetLayerName(l):7s} {net:10s} {kind:6s} {g.area:6.2f}mm2 ({c.x:.1f},{c.y:.1f})")

    filler.Fill(b.Zones())
    b.Save(PCB)
    print("added", found)
