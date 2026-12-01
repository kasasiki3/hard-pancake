# min copper distance between CAN-island nets and the rest, per layer (pcbnew + shapely)
import pcbnew, sys, os
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union
ROOT = sys.argv[1]
B = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
mm = lambda v: v/1e6
ISO = {"GND_ISO", "Net-(U10-OUT)", "Net-(U10-IN)", "Net-(JP1-A)", "Net-(JP2-B)", "Net-(JP1-B)", "Net-(JP2-A)", "Net-(C44-Pad1)",
       "Net-(JP3-A)", "Net-(JP3-B)", "Net-(JP4-A)", "Net-(JP4-B)"}
def sps(s):
    out = []
    for i in range(s.OutlineCount()):
        o = s.Outline(i); pts = [(mm(o.CPoint(j).x), mm(o.CPoint(j).y)) for j in range(o.PointCount())]
        if len(pts) >= 3: out.append(Polygon(pts).buffer(0))
    return out
for lname in ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]:
    lid = B.GetLayerID(lname); iso, oth = [], []
    def add(net, g, tag):
        (iso if net in ISO else oth).append((g, net, tag))
    for z in B.Zones():
        if z.IsOnLayer(lid) and not z.GetIsRuleArea():
            for g in sps(z.GetFilledPolysList(lid)): add(z.GetNetname(), g, "zone")
    for t in B.GetTracks():
        if t.GetClass() == "PCB_TRACK" and t.GetLayer() == lid:
            add(t.GetNetname(), LineString([(mm(t.GetStart().x), mm(t.GetStart().y)), (mm(t.GetEnd().x), mm(t.GetEnd().y))]).buffer(mm(t.GetWidth())/2), "track")
        elif t.GetClass() == "PCB_VIA":
            add(t.GetNetname(), Point(mm(t.GetPosition().x), mm(t.GetPosition().y)).buffer(mm(t.GetWidth(lid))/2), "via")
    for fp in B.GetFootprints():
        for p in fp.Pads():
            if p.IsOnLayer(lid) and p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH:
                s = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(s, lid, 0, 2000, pcbnew.ERROR_INSIDE)
                for g in sps(s): add(p.GetNetname(), g, "pad %s.%s" % (fp.GetReference(), p.GetNumber()))
    ui = unary_union([g for g, _, _ in iso])
    best = sorted(((ui.distance(g), net, tag, g.centroid.x, g.centroid.y) for g, net, tag in oth), key=lambda r: r[0])[:5]
    print(lname)
    for d, net, tag, x, y in best:
        # which iso item is nearest
        near = min(iso, key=lambda it: it[0].distance(Point(x, y)))
        print("   %.3f mm  %s %s (%.2f,%.2f)  <->  %s %s" % (d, tag, net, x, y, near[2], near[1]))
