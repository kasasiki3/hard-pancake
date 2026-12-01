# Print per-pad vectors (EasyEDA placed per CPL, CCW) vs board pads for selected refs
import pcbnew, json, math, csv, os, sys
ROOT = sys.argv[1]; refs = sys.argv[2].split(",")
B = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
CPL = {r["Designator"]: r for r in csv.DictReader(open(os.path.join(ROOT, "review/r1130/jlc/pancake_cpl_jlc.csv"), encoding="utf-8-sig"))}
EDA = os.path.join(ROOT, "tools", "build", "eda")
for ref in refs:
    fp = B.FindFootprintByReference(ref)
    lcsc = fp.GetField("LCSC").GetText()
    d = json.load(open(os.path.join(EDA, lcsc + ".json"), encoding="utf-8"))["result"]
    ds = d["packageDetail"]["dataStr"]; hx, hy = float(ds["head"]["x"]), float(ds["head"]["y"])
    c = CPL[ref]; cx = float(c["Mid X"][:-2]); cy = -float(c["Mid Y"][:-2]); r = math.radians(float(c["Rotation"]))
    print(ref, lcsc, d["packageDetail"]["title"], "CPL", cx, cy, c["Rotation"], "board fp pos", fp.GetPosition().x/1e6, fp.GetPosition().y/1e6, "rot", fp.GetOrientationDegrees())
    eps=[]
    for s in ds["shape"]:
        if s.startswith("PAD~"):
            a = s.split("~"); x=(float(a[2])-hx)*0.254; y=(float(a[3])-hy)*0.254
            w=float(a[4])*0.254; h=float(a[5])*0.254
            xr = x*math.cos(r)+y*math.sin(r); yr=-x*math.sin(r)+y*math.cos(r)
            eps.append((a[8], cx+xr, cy+yr, w, h, a[1]))
    for num, ax, ay, w, h, shp in eps:
        bp = [(p.GetNumber(), p.GetPosition().x/1e6, p.GetPosition().y/1e6, p.GetNetname(), p.GetSize().x/1e6, p.GetSize().y/1e6) for p in fp.Pads()]
        same = [b for b in bp if b[0]==num]
        near = min(bp, key=lambda b: math.hypot(ax-b[1], ay-b[2]))
        s = same[0] if same else None
        print(f"   eda pad {num:3s} at ({ax:7.3f},{ay:7.3f}) size {w:.2f}x{h:.2f} {shp:8s} | board same# {('(%.3f,%.3f) d=(%.2f,%.2f) %s'%(s[1],s[2],ax-s[1],ay-s[2],s[3])) if s else 'none'} | nearest board pad {near[0]} {near[3]} dist {math.hypot(ax-near[1],ay-near[2]):.2f}")
    allb=[(p.GetPosition().x/1e6,p.GetPosition().y/1e6) for p in fp.Pads()]
    print("   board pad centroid (%.3f,%.3f), eda pad centroid (%.3f,%.3f)"%(sum(x for x,_ in allb)/len(allb),sum(y for _,y in allb)/len(allb),sum(e[1] for e in eps)/len(eps),sum(e[2] for e in eps)/len(eps)))
