# copper-to-edge distance per layer (pcbnew + shapely), and silk/mask/pad checks near edge
import pcbnew, sys, os, json, math
from shapely.geometry import Polygon, LineString, Point, MultiPolygon
from shapely.ops import unary_union
ROOT = sys.argv[1]
B = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
mm = lambda v: v/1e6
ops = pcbnew.SHAPE_POLY_SET(); B.GetBoardPolygonOutlines(ops, True)
o = ops.Outline(0)
outline = Polygon([(mm(o.CPoint(j).x), mm(o.CPoint(j).y)) for j in range(o.PointCount())])
ring = outline.exterior
holes_npth = []
for fp in B.GetFootprints():
    for p in fp.Pads():
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
            holes_npth.append((fp.GetReference(), Point(mm(p.GetPosition().x), mm(p.GetPosition().y)).buffer(mm(p.GetDrillSize().x)/2, 64)))
def sps_to_shapely(sps):
    polys = []
    for i in range(sps.OutlineCount()):
        oo = sps.Outline(i)
        ext = [(mm(oo.CPoint(j).x), mm(oo.CPoint(j).y)) for j in range(oo.PointCount())]
        hs = []
        for h in range(sps.HoleCount(i)):
            hh = sps.Hole(i, h); hs.append([(mm(hh.CPoint(j).x), mm(hh.CPoint(j).y)) for j in range(hh.PointCount())])
        if len(ext) >= 3: polys.append(Polygon(ext, hs))
    return polys
res = {}
for lname in ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]:
    lid = B.GetLayerID(lname)
    items = []
    for z in B.Zones():
        if z.IsOnLayer(lid) and not z.GetIsRuleArea():
            for pg in sps_to_shapely(z.GetFilledPolysList(lid)): items.append(("zone " + z.GetNetname(), pg))
    for t in B.GetTracks():
        if t.GetClass() == "PCB_TRACK" and t.GetLayer() == lid:
            items.append(("track " + t.GetNetname(), LineString([(mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))]).buffer(mm(t.GetWidth())/2)))
        elif t.GetClass() == "PCB_VIA":
            items.append(("via " + t.GetNetname(), Point(mm(t.GetPosition().x), mm(t.GetPosition().y)).buffer(mm(t.GetWidth(lid))/2)))
    for fp in B.GetFootprints():
        for p in fp.Pads():
            if p.IsOnLayer(lid) and p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH:
                sps = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(sps, lid, 0, 5000, pcbnew.ERROR_INSIDE)
                for pg in sps_to_shapely(sps): items.append(("pad %s.%s %s" % (fp.GetReference(), p.GetNumber(), p.GetNetname()), pg))
    d_edge = sorted(((ring.distance(g), n, g.centroid.x, g.centroid.y) for n, g in items), key=lambda x: x[0])
    d_npth = sorted(((h.exterior.distance(g) if not h.intersects(g) else -1, n, ref) for n, g in items for ref, h in holes_npth), key=lambda x: x[0])
    print(lname, "edge: closest 6")
    for d, n, x, y in d_edge[:6]: print("   %.3f  %s  (%.2f,%.2f)" % (d, n, x, y))
    print(lname, "NPTH: closest 3")
    for d, n, ref in d_npth[:3]: print("   %.3f  %s  to %s" % (d, n, ref))
