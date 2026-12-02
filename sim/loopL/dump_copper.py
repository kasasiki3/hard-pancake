"""KiCadの基板から電力ループの銅箔（ゾーンの塗り・配線・パッド・ビア）を層・ネットごとにJSONへ書き出す。KiCad付属のpythonで回す。
使い方: "C:\\Program Files\\KiCad\\10.0\\bin\\python.exe" sim/loopL/dump_copper.py kicad/pancake.kicad_pcb sim/loopL/copper.json"""
import json, sys
import pcbnew

NETS = ["VBUS", "GND", "Net-(J2-Pin_1)", "Net-(J3-Pin_1)", "Net-(J4-Pin_1)", "Net-(C45-Pad2)", "Net-(C46-Pad2)", "Net-(C47-Pad2)"] + \
       ["Net-(C%d-Pad1)" % i for i in range(51, 57)] + \
       ["Net-(Q1-G)", "Net-(Q3-G)", "Net-(Q5-G)", "Net-(D7-K)", "Net-(D8-K)", "Net-(D9-K)"] + ["Net-(U2-%s)" % s for s in ("SPA", "SNA", "SPB", "SNB", "SPC", "SNC")]
LAYERS = {"F.Cu": pcbnew.F_Cu, "In1.Cu": pcbnew.In1_Cu, "In2.Cu": pcbnew.In2_Cu, "B.Cu": pcbnew.B_Cu}
MM = 1e-6


def polys(sps):
    # SHAPE_POLY_SET → [[outline, hole, ...], ...]（mm）
    out = []
    for i in range(sps.OutlineCount()):
        rings = [sps.Outline(i)] + [sps.Hole(i, j) for j in range(sps.HoleCount(i))]
        out.append([[(r.CPoint(k).x * MM, r.CPoint(k).y * MM) for k in range(r.PointCount())] for r in rings])
    return out


b = pcbnew.LoadBoard(sys.argv[1])
cu = {ln: {n: [] for n in NETS} for ln in LAYERS}
for ln, lid in LAYERS.items():
    for z in b.Zones():
        # ゾーンは全ネット（関係ないネットの面も渦電流の流れる導体として使う）
        if z.IsOnLayer(lid) and not z.GetIsRuleArea():
            cu[ln].setdefault(z.GetNetname(), [])
            cu[ln][z.GetNetname()] += polys(z.GetFilledPolysList(lid))

    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname() in NETS and p.IsOnLayer(lid):
                s = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(s, lid, 0, 5000, pcbnew.ERROR_INSIDE)
                cu[ln][p.GetNetname()] += polys(s)
# 配線は線分のまま（幅つき）。太いものは extract 側で面として扱う
tracks = []
for t in b.GetTracks():
    if t.GetNetname() in NETS and t.Type() == pcbnew.PCB_TRACE_T:
        ln = [k for k, v in LAYERS.items() if v == t.GetLayer()]
        if ln:
            s, e = t.GetStart(), t.GetEnd()
            tracks.append(dict(net=t.GetNetname(), layer=ln[0], x1=s.x * MM, y1=s.y * MM, x2=e.x * MM, y2=e.y * MM, w=t.GetWidth() * MM))
    elif t.GetNetname() in NETS and t.Type() == pcbnew.PCB_ARC_T:
        print("円弧の配線あり（未対応）", t.GetNetname())
vias = []
for t in b.GetTracks():
    if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() in NETS:
        p = t.GetPosition()
        vias.append(dict(net=t.GetNetname(), x=p.x * MM, y=p.y * MM, drill=t.GetDrillValue() * MM, d=t.GetWidth(pcbnew.F_Cu) * MM))
for f in b.GetFootprints():
    for p in f.Pads():
        # 貫通パッド（取付穴以外）もビアとして扱う
        if p.GetNetname() in NETS and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            q = p.GetPosition()
            vias.append(dict(net=p.GetNetname(), x=q.x * MM, y=q.y * MM, drill=p.GetDrillSize().x * MM, d=p.GetSize(pcbnew.F_Cu).x * MM))
pads = []
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNetname() in NETS:
            s = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(s, pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu, 0, 5000, pcbnew.ERROR_INSIDE)
            q = p.GetPosition()
            pads.append(dict(ref=f.GetReference(), num=p.GetNumber(), net=p.GetNetname(), x=q.x * MM, y=q.y * MM,
                             layer="F.Cu" if p.IsOnLayer(pcbnew.F_Cu) else "B.Cu", poly=polys(s)))
json.dump(dict(copper=cu, tracks=tracks, vias=vias, pads=pads), open(sys.argv[2], "w"))
json.dump({f.GetReference(): str(f.GetFPID().GetLibItemName()) for f in b.GetFootprints()},
          open(__import__("os").path.join(__import__("os").path.dirname(sys.argv[2]), "footprints.json"), "w", encoding="utf-8"), ensure_ascii=False)
print("tracks", len(tracks), "vias", len(vias), "pads", len(pads), {ln: {n: len(v) for n, v in d.items() if v} for ln, d in cu.items()})
