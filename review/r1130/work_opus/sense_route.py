# VBUS_SENSE・ISENSE・NTCの線: 長さ、層、スイッチングするネット（SHx・GHx・GLx・VBUSのうち揺れるもの）との最小距離と並走長
import os, sys, math, pcbnew
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
b = pcbnew.LoadBoard(os.path.join(sys.argv[1], "kicad", "pancake.kicad_pcb"))
def P(v): return (v.x / 1e6, v.y / 1e6)
for r in ("R1", "R2", "C6", "R4", "R5", "R6", "C7", "C8", "C9", "U3", "U2"):
    f = b.FindFootprintByReference(r); print(r, "%.2f,%.2f" % P(f.GetPosition()), b.GetLayerName(f.GetLayer()))
LAY = {pcbnew.F_Cu: "F", pcbnew.In1_Cu: "In1", pcbnew.In2_Cu: "In2", pcbnew.B_Cu: "B"}
noisy = ["Net-(J2-Pin_1)", "Net-(J3-Pin_1)", "Net-(J4-Pin_1)", "Net-(Q1-G)", "Net-(Q3-G)", "Net-(Q5-G)", "Net-(D7-K)", "Net-(D8-K)", "Net-(D9-K)", "Net-(D3-K)"]
geo = {}
for t in b.GetTracks():
    if t.Type() != pcbnew.PCB_TRACE_T: continue
    n = t.GetNetname(); L = t.GetLayer()
    geo.setdefault((n, L), []).append(LineString([P(t.GetStart()), P(t.GetEnd())]).buffer(t.GetWidth() / 2e6))
for z in b.Zones():
    for L in LAY:
        if z.IsOnLayer(L) and not z.GetIsRuleArea():
            ps = z.GetFilledPolysList(L)
            for k in range(ps.OutlineCount()):
                o = ps.Outline(k); geo.setdefault((z.GetNetname(), L), []).append(Polygon([P(o.CPoint(i)) for i in range(o.PointCount())]))
for f in b.Footprints():
    for p in f.Pads():
        for L in LAY:
            if p.IsOnLayer(L):
                ps = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(ps, L, 0, 5000, pcbnew.ERROR_OUTSIDE)
                for k in range(ps.OutlineCount()):
                    o = ps.Outline(k); geo.setdefault((p.GetNetname(), L), []).append(Polygon([P(o.CPoint(i)) for i in range(o.PointCount())]))
noisyU = {L: unary_union([g for n in noisy for g in geo.get((n, L), [])]) for L in LAY}
for sig in ("/制御 (MCU・CAN・エンコーダ)/VBUS_SENSE", "/パワー段/ISENSE_A", "/パワー段/ISENSE_B", "/パワー段/ISENSE_C", "/パワー段/NTC_SENSE", "/パワー段/NTC_A", "/パワー段/NTC_B", "Net-(U2-VDRAIN)"):
    tot = 0; out = []
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() == sig:
            tot += t.GetLength() / 1e6
    for L, nm in LAY.items():
        segs = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() == sig and t.GetLayer() == L]
        if not segs: continue
        ln = sum(t.GetLength() for t in segs) / 1e6
        line = unary_union([LineString([P(t.GetStart()), P(t.GetEnd())]) for t in segs])
        d = line.distance(noisyU[L]) if not noisyU[L].is_empty else float("inf")
        near = line.intersection(noisyU[L].buffer(1.0)).length if not noisyU[L].is_empty else 0
        out.append("%s %.1fmm(最近 %.2fmm、1mm以内 %.1fmm)" % (nm, ln, d, near))
    print("%-45s 計%.1fmm: %s" % (sig, tot, "  ".join(out)))
