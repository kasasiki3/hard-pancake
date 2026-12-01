"""1) U6 (ISO1044BDR) 直下の +5V トラックの接続関係・スタブ判定・画像切り出し
2) 全基板の全ネットの未接続端(アンテナスタブ)検査
3) RLM25 (Ni/Snめっき + 0.6mm MnCu合金板 + 1oz Cuパッド) 0.05mm 3層精密有限差分解析
"""
import math
import os
from collections import defaultdict
import numpy as np

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")

def analyze_pcb_stubs_and_u6():
    import pcbnew
    b = pcbnew.LoadBoard(PCB_PATH)

    print("=== 1. +5V ネットのグラフ構造・スタブ解析 ===")
    # Collect all pads, vias,zones, and track segments on +5V
    pads_5v = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if p.GetNetname() == "+5V":
                pt = p.GetPosition()
                pads_5v.append((round(pt.x/1e6, 2), round(pt.y/1e6, 2), f"{fp.GetReference()}.{p.GetNumber()}"))
    print("  +5V Pads:", pads_5v)

    adj = defaultdict(list)
    segs_5v = []
    for t in b.GetTracks():
        if t.GetNetname() == "+5V":
            if t.Type() == pcbnew.PCB_VIA_T:
                pt = t.GetPosition()
                print(f"  +5V Via: ({pt.x/1e6:.2f}, {pt.y/1e6:.2f})")
            else:
                s, e = t.GetStart(), t.GetEnd()
                p1 = (round(s.x/1e6, 2), round(s.y/1e6, 2))
                p2 = (round(e.x/1e6, 2), round(e.y/1e6, 2))
                l = b.GetLayerName(t.GetLayer())
                w = round(t.GetWidth()/1e6, 2)
                segs_5v.append((l, w, p1, p2, round(t.GetLength()/1e6, 2)))
                adj[p1].append((p2, l, w))
                adj[p2].append((p1, l, w))

    pad_pts = { (x,y): name for x,y,name in pads_5v }
    print("  Degree-1 endpoints on +5V tracks:")
    for pt, nbrs in sorted(adj.items()):
        if len(nbrs) == 1:
            # Check if near any pad or zone
            near = [f"{nm}(d={math.hypot(pt[0]-px, pt[1]-py):.2f})" for px,py,nm in pads_5v if math.hypot(pt[0]-px, pt[1]-py) < 1.5]
            print(f"    Endpoint {pt} -> {nbrs[0]} | near_pads={near}")

    print("\n=== 2. 全ネットの Degree-1 トラック端（パッド・ゾーンから0.5mm以上離れたスタブ）スキャン ===")
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    # Build pad & zone polygons per (net, layer)
    pz_map = defaultdict(list)
    for fp in b.GetFootprints():
        for p in fp.Pads():
            nn = p.GetNetname()
            if not nn: continue
            for lid in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
                if p.IsOnLayer(lid):
                    ps = pcbnew.SHAPE_POLY_SET()
                    p.TransformShapeToPolygon(ps, lid, 0, pcbnew.FromMM(0.01))
                    for i in range(ps.OutlineCount()):
                        ol = ps.Outline(i)
                        pts = [(ol.CPoint(k).x/1e6, ol.CPoint(k).y/1e6) for k in range(ol.PointCount())]
                        if len(pts) >= 3:
                            pz_map[(nn, b.GetLayerName(lid))].append(Polygon(pts).buffer(0))
    for z in b.Zones():
        nn = z.GetNetname()
        if not nn: continue
        for lid in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
            if z.IsOnLayer(lid):
                ps = z.GetFilledPolysList(lid)
                for i in range(ps.OutlineCount()):
                    ol = ps.Outline(i)
                    pts = [(ol.CPoint(k).x/1e6, ol.CPoint(k).y/1e6) for k in range(ol.PointCount())]
                    if len(pts) >= 3:
                        pz_map[(nn, b.GetLayerName(lid))].append(Polygon(pts).buffer(0))

    pz_union = {k: unary_union(v) for k, v in pz_map.items() if v}

    net_nodes = defaultdict(lambda: defaultdict(int))
    via_pts = defaultdict(list)
    for t in b.GetTracks():
        nn = t.GetNetname()
        if not nn: continue
        if t.Type() == pcbnew.PCB_VIA_T:
            vp = t.GetPosition()
            via_pts[nn].append((round(vp.x/1e6, 3), round(vp.y/1e6, 3)))
        else:
            ln = b.GetLayerName(t.GetLayer())
            s, e = t.GetStart(), t.GetEnd()
            p1 = (round(s.x/1e6, 3), round(s.y/1e6, 3))
            p2 = (round(e.x/1e6, 3), round(e.y/1e6, 3))
            if p1 != p2:
                net_nodes[(nn, ln)][p1] += 1
                net_nodes[(nn, ln)][p2] += 1

    stubs = []
    for (nn, ln), degs in sorted(net_nodes.items()):
        u = pz_union.get((nn, ln))
        vlist = via_pts.get(nn, [])
        for pt, cnt in degs.items():
            if cnt == 1:
                # check via
                if any(math.hypot(pt[0]-vx, pt[1]-vy) < 0.25 for vx, vy in vlist):
                    continue
                d_pz = u.distance(Point(pt[0], pt[1])) if u is not None else 999.0
                if d_pz > 0.15:
                    stubs.append((nn, ln, pt, round(d_pz, 2)))
    print(f"  Found {len(stubs)} open track stubs across entire board:")
    for st in stubs:
        print("   ", st)

    # 3. Also check all silkscreen texts on F.SilkS and B.SilkS to catch any other outdated text!
    print("\n=== 3. 全シルクテキスト一覧 (F.Silkscreen / B.Silkscreen) ===")
    for d in b.GetDrawings():
        if hasattr(d, "GetText"):
            ln = b.GetLayerName(d.GetLayer())
            if "Silk" in ln:
                p = d.GetPosition()
                print(f"  {ln:12s} ({p.x/1e6:5.1f}, {p.y/1e6:5.1f}): {d.GetText()!r}")

if __name__ == "__main__":
    analyze_pcb_stubs_and_u6()
