"""2026-11-28 基板の銅箔を層ごと・ネットごとに格子へ焼き、過渡熱計算（sim/thermal_50A.py）の入力を作る。
KiCadのpythonで実行: "C:/Program Files/KiCad/10.0/bin/python.exe" sim/thermal_raster.py
出力: tools/build/thermal_grid.npz（net[4,NY,NX]=ネット番号(0=銅なし)、ビア、部品のパッド）"""
import json
import os
import sys

import numpy as np
import pcbnew
import shapely
from shapely.geometry import Polygon

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
b = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
S = 0.2
bb = b.GetBoardEdgesBoundingBox()
X0, Y0 = bb.GetLeft() / 1e6, bb.GetTop() / 1e6
NX, NY = int(bb.GetWidth() / 1e6 / S) + 1, int(bb.GetHeight() / 1e6 / S) + 1
LAY = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
xs = X0 + (np.arange(NX) + .5) * S
ys = Y0 + (np.arange(NY) + .5) * S


def polys(ps):
    out = []
    for k in range(ps.OutlineCount()):
        o = ps.Outline(k)
        sh = Polygon([(o.CPoint(i).x / 1e6, o.CPoint(i).y / 1e6) for i in range(o.PointCount())],
                     [[(ps.Hole(k, h).CPoint(i).x / 1e6, ps.Hole(k, h).CPoint(i).y / 1e6) for i in range(ps.Hole(k, h).PointCount())]
                      for h in range(ps.HoleCount(k))])
        out.append(sh if sh.is_valid else shapely.make_valid(sh))
    return out


def burn(grid, sh, val):
    x0, y0, x1, y1 = sh.bounds
    i0, i1 = max(0, int((x0 - X0) / S) - 1), min(NX, int((x1 - X0) / S) + 2)
    j0, j1 = max(0, int((y0 - Y0) / S) - 1), min(NY, int((y1 - Y0) / S) + 2)
    if i1 <= i0 or j1 <= j0:
        return
    gx, gy = np.meshgrid(xs[i0:i1], ys[j0:j1])
    m = shapely.contains_xy(sh, gx, gy)
    grid[j0:j1, i0:i1][m] = val


net = np.zeros((4, NY, NX), np.int32)
names = {}
for li, l in enumerate(LAY):
    g = net[li]
    for z in b.Zones():
        if z.IsOnLayer(l) and z.GetNetCode() > 0 and not z.GetIsRuleArea():
            for sh in polys(z.GetFilledPolysList(l)):
                burn(g, sh, z.GetNetCode())
            names[z.GetNetCode()] = z.GetNetname()
    for t in b.GetTracks():
        if t.IsOnLayer(l) and t.GetNetCode() > 0:
            ps = pcbnew.SHAPE_POLY_SET()
            t.TransformShapeToPolygon(ps, l, 0, 5000, pcbnew.ERROR_OUTSIDE)
            for sh in polys(ps):
                burn(g, sh, t.GetNetCode())
            names[t.GetNetCode()] = t.GetNetname()
    for f in b.Footprints():
        for p in f.Pads():
            if p.IsOnLayer(l) and p.GetNetCode() > 0:
                ps = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(ps, l, 0, 5000, pcbnew.ERROR_OUTSIDE)
                for sh in polys(ps):
                    burn(g, sh, p.GetNetCode())
                names[p.GetNetCode()] = p.GetNetname()

vias = []
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T:
        q = t.GetPosition()
        vias.append((q.x / 1e6, q.y / 1e6, t.GetDrillValue() / 1e6, t.GetNetCode()))
for f in b.Footprints():
    for p in f.Pads():
        if p.GetDrillSizeX() and p.GetNetCode() > 0:
            q = p.GetPosition()
            vias.append((q.x / 1e6, q.y / 1e6, p.GetDrillSizeX() / 1e6, p.GetNetCode()))

parts = {}
for f in b.Footprints():
    r = f.GetReference()
    pads = []
    for p in f.Pads():
        bx = p.GetBoundingBox()
        pads.append(dict(num=p.GetNumber(), net=p.GetNetname(), code=p.GetNetCode(),
                         box=(bx.GetLeft() / 1e6, bx.GetTop() / 1e6, bx.GetRight() / 1e6, bx.GetBottom() / 1e6)))
    q = f.GetPosition()
    parts[r] = dict(pos=(q.x / 1e6, q.y / 1e6), layer=f.GetLayerName(), val=f.GetValue(), pads=pads)

os.makedirs(os.path.join(ROOT, "tools", "build"), exist_ok=True)
np.savez_compressed(os.path.join(ROOT, "tools", "build", "thermal_grid.npz"), net=net, vias=np.array(vias),
                    meta=np.array(json.dumps(dict(S=S, X0=X0, Y0=Y0, NX=NX, NY=NY, names=names, parts=parts))))
print("grid", NX, NY, "vias", len(vias), "copper cells/layer", [(net[i] > 0).sum() for i in range(4)])
