# For every via: distance from drill hole edge to the solder-mask opening of every SMD pad (F.Cu), and copper overlap.
import pcbnew, sys, os
from shapely.geometry import Polygon, Point
ROOT = sys.argv[1]
B = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
mm = lambda v: v/1e6
def poly(sps):
    out = []
    for i in range(sps.OutlineCount()):
        o = sps.Outline(i); out.append(Polygon([(mm(o.CPoint(j).x), mm(o.CPoint(j).y)) for j in range(o.PointCount())]))
    return out
ds = B.GetDesignSettings()
print("board solder mask expansion %.3f, min web %.3f" % (mm(ds.m_SolderMaskExpansion), mm(ds.m_SolderMaskMinWidth)))
pads = []
for fp in B.GetFootprints():
    for p in fp.Pads():
        if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD,) and p.IsOnLayer(pcbnew.F_Cu):
            cu = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(cu, pcbnew.F_Cu, 0, 2000, pcbnew.ERROR_INSIDE)
            exp = p.GetSolderMaskExpansion(pcbnew.F_Mask) if hasattr(p, "GetSolderMaskExpansion") else ds.m_SolderMaskExpansion
            mk = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(mk, pcbnew.F_Cu, exp, 2000, pcbnew.ERROR_OUTSIDE)
            pads.append((fp.GetReference(), p.GetNumber(), p.GetNetname(), poly(cu), poly(mk), mm(exp)))
rows = []
for t in B.GetTracks():
    if t.GetClass() != "PCB_VIA": continue
    c = Point(mm(t.GetPosition().x), mm(t.GetPosition().y)); r_h = mm(t.GetDrill())/2; r_c = mm(t.GetWidth(pcbnew.F_Cu))/2
    for ref, num, net, cu, mk, exp in pads:
        for pc, pm in zip(cu, mk):
            d_hole_mask = pm.exterior.distance(c) - r_h if not pm.contains(c) else -(r_h + pm.exterior.distance(c))
            d_cu = pc.distance(c) - r_c   # <0: via copper overlaps pad copper
            d_hole_cu = pc.distance(c) - r_h
            if d_hole_mask < 0.35:
                rows.append((d_hole_mask, d_hole_cu, d_cu, ref, num, net, t.GetNetname(), c.x, c.y, exp))
rows.sort()
print("vias whose hole is within 0.35mm of an SMD pad mask opening (sorted):  hole->mask_open, hole->pad_cu, viaCu->padCu")
for r in rows[:40]:
    print("  %6.3f %6.3f %6.3f  %s.%s (%s) via %s at (%.3f,%.3f) maskexp %.3f" % r)
print("count <0.35:", len(rows), " hole overlapping mask opening (<=0):", sum(1 for r in rows if r[0] <= 0), " via copper overlapping pad copper (<0):", sum(1 for r in rows if r[2] < -1e-3))
