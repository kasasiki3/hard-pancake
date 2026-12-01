# シルクの文字の大きさ（JLC: 線幅0.153mm以上・高さ1.0mm以上を推奨）と、手はんだする穴の部品のパッドのベタ接続
import os, sys, pcbnew
b = pcbnew.LoadBoard(os.path.join(sys.argv[1], "kicad", "pancake.kicad_pcb"))
small = []
def chk(t, where):
    if not t.IsVisible(): return
    L = b.GetLayerName(t.GetLayer())
    if "Silk" not in L: return
    h = t.GetTextHeight() / 1e6; w = t.GetTextThickness() / 1e6
    if h < 0.8 or w < 0.15:
        small.append((h, w, L, where, t.GetShownText(True)[:30]))
for d in b.GetDrawings():
    if d.GetClass() in ("PCB_TEXT", "PTEXT"): chk(d, "board")
for f in b.Footprints():
    for t in [f.Reference(), f.Value()] + [g for g in f.GraphicalItems() if g.GetClass() in ("PCB_TEXT", "FP_TEXT")]:
        chk(t, f.GetReference())
print("シルク文字 高さ<0.8mm または 線幅<0.15mm:", len(small))
for s in sorted(small)[:30]: print("  h=%.2f w=%.3f %s %s '%s'" % s)
# 穴のパッドとベタの接続
for f in b.Footprints():
    pads = [p for p in f.Pads() if p.GetDrillSizeX() > 0 and p.GetNetCode() > 0]
    if not pads: continue
    out = []
    for p in pads[:3]:
        zc = p.GetLocalZoneConnection()
        out.append("%s:%s zc=%s" % (p.GetNumber(), p.GetNetname()[:12], zc))
    print(f.GetReference(), f.GetFPID().GetLibItemName(), " / ".join(out))
for z in b.Zones():
    if z.GetNetname() in ("VBUS", "GND", "Net-(J1-Pin_2)", "Net-(J2-Pin_1)"):
        print("zone", z.GetNetname(), b.GetLayerName(z.GetFirstLayer()), "pad connection", z.GetPadConnection(), "thermal gap", z.GetThermalReliefGap() / 1e6, "spoke", z.GetThermalReliefSpokeWidth() / 1e6)
