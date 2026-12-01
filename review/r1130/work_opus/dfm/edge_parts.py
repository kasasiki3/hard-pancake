# JLCで載せる部品（CPLにある部品）のパッド・本体（F.Fab/F.CrtYd）と基板の外形の最小距離
import csv, os, sys, pcbnew
ROOT = sys.argv[1]
b = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
cpl = {r["Designator"] for r in csv.DictReader(open(os.path.join(ROOT, "kicad", "production", "pancake_cpl_jlc.csv"), encoding="utf-8-sig"))}
bb = b.GetBoardEdgesBoundingBox(); X0, Y0, X1, Y1 = bb.GetLeft()/1e6, bb.GetTop()/1e6, bb.GetRight()/1e6, bb.GetBottom()/1e6
print("board bbox", X0, Y0, X1, Y1)
rows = []
for f in b.Footprints():
    r = f.GetReference()
    if r not in cpl: continue
    pb = None
    for p in f.Pads():
        q = p.GetBoundingBox()
        box = (q.GetLeft()/1e6, q.GetTop()/1e6, q.GetRight()/1e6, q.GetBottom()/1e6)
        pb = box if pb is None else (min(pb[0], box[0]), min(pb[1], box[1]), max(pb[2], box[2]), max(pb[3], box[3]))
    # body: courtyard or fab bbox
    fb = None
    for it in f.GraphicalItems():
        if it.GetLayer() in (pcbnew.F_CrtYd, pcbnew.F_Fab):
            q = it.GetBoundingBox(); box = (q.GetLeft()/1e6, q.GetTop()/1e6, q.GetRight()/1e6, q.GetBottom()/1e6)
            fb = box if fb is None else (min(fb[0], box[0]), min(fb[1], box[1]), max(fb[2], box[2]), max(fb[3], box[3]))
    def d(bx):
        return min(bx[0]-X0, bx[1]-Y0, X1-bx[2], Y1-bx[3]) if bx else None
    side = None
    if pb:
        ds = {"left": pb[0]-X0, "top": pb[1]-Y0, "right": X1-pb[2], "bottom": Y1-pb[3]}; side = min(ds, key=ds.get)
    rows.append((d(pb), d(fb), r, side, f.GetValue()))
rows.sort(key=lambda t: t[0])
for dp, dfb, r, side, v in rows[:12]:
    print("%-5s pad %.3f mm  body %s mm  (%s edge)  %s" % (r, dp, "%.3f" % dfb if dfb is not None else "-", side, v))
