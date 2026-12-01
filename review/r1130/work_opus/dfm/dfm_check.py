# DFM: via/drill sizes, annular rings, track widths, copper-to-edge, NPTH clearance (pcbnew, KiCad 10)
import pcbnew, sys, os, collections, math
ROOT = sys.argv[1]
B = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
mm = lambda v: v/1e6
# design settings
ds = B.GetDesignSettings()
print("design rules: min track %.3f, min clearance %.3f, min via dia %.3f, min through hole %.3f, min annular %.3f, copper-edge %.3f, hole-to-hole %.3f, hole clearance %.3f" % (
    mm(ds.m_TrackMinWidth), mm(ds.m_MinClearance), mm(ds.m_ViasMinSize), mm(ds.m_MinThroughDrill), mm(ds.m_ViasMinAnnularWidth), mm(ds.m_CopperEdgeClearance), mm(ds.m_HoleToHoleMin), mm(ds.m_HoleClearance)))
# vias
vc = collections.Counter(); minann = 9; minann_at=None
for t in B.GetTracks():
    if t.GetClass() == "PCB_VIA":
        d = mm(t.GetDrill()); w = mm(t.GetWidth(pcbnew.F_Cu))
        vc[(round(d,3), round(w,3))] += 1
        ann = (w-d)/2
        if ann < minann: minann, minann_at = ann, (mm(t.GetPosition().x), mm(t.GetPosition().y), t.GetNetname())
print("vias (drill, dia): count")
for k, v in sorted(vc.items()): print("  ", k, v)
print("min via annular %.3f at %s" % (minann, minann_at))
# tracks
tw = collections.Counter()
for t in B.GetTracks():
    if t.GetClass() == "PCB_TRACK":
        tw[(round(mm(t.GetWidth()),3), B.GetLayerName(t.GetLayer()))] += 1
print("track widths (width, layer): count (smallest 10)")
for k in sorted(tw)[:12]: print("  ", k, tw[k])
# pads with holes
ph = collections.Counter(); minpann = 9; minpann_at = None
for fp in B.GetFootprints():
    for p in fp.Pads():
        if p.GetDrillSize().x > 0:
            dx, dy = mm(p.GetDrillSize().x), mm(p.GetDrillSize().y)
            sx, sy = mm(p.GetSize(pcbnew.F_Cu).x), mm(p.GetSize(pcbnew.F_Cu).y)
            attr = p.GetAttribute()
            kind = {pcbnew.PAD_ATTRIB_PTH: "PTH", pcbnew.PAD_ATTRIB_NPTH: "NPTH"}.get(attr, str(attr))
            ph[(fp.GetReference(), kind, round(dx,2), round(dy,2), round(sx,2), round(sy,2))] += 1
            if kind == "PTH":
                ann = min(sx-dx, sy-dy)/2
                if ann < minpann: minpann, minpann_at = ann, (fp.GetReference(), p.GetNumber(), dx, sx, sy)
print("pads with holes (ref, kind, drill, size): count")
for k, v in sorted(ph.items()): print("  ", k, v)
print("min PTH pad annular %.3f at %s" % (minpann, minpann_at))
# copper to board edge: distance from Edge.Cuts outline to any copper item
edge = B.GetBoardEdgesBoundingBox()
print("board bbox: (%.2f,%.2f)-(%.2f,%.2f)" % (mm(edge.GetX()), mm(edge.GetY()), mm(edge.GetRight()), mm(edge.GetBottom())))
outline = pcbnew.SHAPE_POLY_SET()
B.GetBoardPolygonOutlines(outline, True)
ol = outline.Outline(0)
def edge_dist(x, y):
    p = pcbnew.VECTOR2I(int(x*1e6), int(y*1e6))
    return mm(ol.SquaredDistance(p) ** 0.5) if hasattr(ol, "SquaredDistance") else None
res = []
for z in B.Zones():
    for li in range(z.GetLayerSet().Seq().size() if hasattr(z.GetLayerSet().Seq(), 'size') else 0):
        pass
# sample copper: pads, tracks, zone fill outlines
items = []
for fp in B.GetFootprints():
    for p in fp.Pads():
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH: continue
        sh = p.GetEffectivePolygon(pcbnew.F_Cu) if p.IsOnLayer(pcbnew.F_Cu) else p.GetEffectivePolygon(pcbnew.B_Cu)
        for i in range(sh.OutlineCount()):
            o = sh.Outline(i)
            for j in range(o.PointCount()):
                pt = o.CPoint(j); items.append((mm(pt.x), mm(pt.y), "pad %s.%s" % (fp.GetReference(), p.GetNumber())))
for t in B.GetTracks():
    s = t.GetStart(); e = t.GetEnd(); w = mm(t.GetWidth()) if t.GetClass()=="PCB_TRACK" else mm(t.GetWidth(pcbnew.F_Cu))
    for pt in (s, e):
        items.append((mm(pt.x), mm(pt.y), "%s %s w%.2f" % (t.GetClass(), t.GetNetname(), w), w/2))
for z in B.Zones():
    for lyr in z.GetLayerSet().CuStack():
        fp_ = z.GetFilledPolysList(lyr)
        for i in range(fp_.OutlineCount()):
            o = fp_.Outline(i)
            for j in range(o.PointCount()):
                pt = o.CPoint(j); items.append((mm(pt.x), mm(pt.y), "zone %s %s" % (z.GetNetname(), B.GetLayerName(lyr))))
best = []
for it in items:
    x, y = it[0], it[1]
    p = pcbnew.VECTOR2I(int(x*1e6), int(y*1e6))
    d = mm(math.sqrt(ol.SquaredDistance(p))) - (it[3] if len(it) > 3 else 0)
    best.append((d, it[2], x, y))
best.sort()
print("closest copper to edge:")
seen = set()
for d, n, x, y in best:
    key = n.split()[0] + n.split()[1] if len(n.split())>1 else n
    if key in seen: continue
    seen.add(key); print("  %.3f mm  %s at (%.2f,%.2f)" % (d, n, x, y))
    if len(seen) > 12: break
