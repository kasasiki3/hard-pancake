# Independent CPL check: place EasyEDA footprint (cached JSON) at the CPL position/rotation as JLC would,
# and compare each EasyEDA pad (by number) with the board pad of the same number (absolute coords).
# Both JLC rotation sign conventions are evaluated; the right one must give ~0 error for all parts.
import pcbnew, json, math, csv, os, sys
ROOT = sys.argv[1]
B = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
CPL = {r["Designator"]: r for r in csv.DictReader(open(os.path.join(ROOT, "review/r1130/jlc/pancake_cpl_jlc.csv"), encoding="utf-8-sig"))}
EDA = os.path.join(ROOT, "tools", "build", "eda")
def eda(lcsc):
    d = json.load(open(os.path.join(EDA, lcsc + ".json"), encoding="utf-8"))["result"]
    pd = d["packageDetail"]; ds = pd["dataStr"]
    hx, hy = float(ds["head"]["x"]), float(ds["head"]["y"])
    pads = []
    for s in ds["shape"]:
        if s.startswith("PAD~"):
            a = s.split("~")
            pads.append((a[8], (float(a[2]) - hx) * 0.254, (float(a[3]) - hy) * 0.254))
    return pd["title"], pads
res = []
for fp in B.GetFootprints():
    ref = fp.GetReference()
    if ref not in CPL: continue
    f = fp.GetField("LCSC"); lcsc = f.GetText() if f else ""
    if not os.path.exists(os.path.join(EDA, lcsc + ".json")):
        res.append((ref, lcsc, "no eda cache")); continue
    title, ep = eda(lcsc)
    c = CPL[ref]
    cx = float(c["Mid X"].replace("mm", "")); cy = -float(c["Mid Y"].replace("mm", ""))
    rot = float(c["Rotation"])
    bp = {}
    for p in fp.Pads():
        q = p.GetPosition(); bp.setdefault(p.GetNumber(), []).append((q.x / 1e6, q.y / 1e6, p.GetNetname()))
    out = []
    for sign in (+1, -1):
        r = math.radians(rot) * sign
        err = []; detail = []
        for num, x, y in ep:
            # visual CCW rotation in y-down coordinates when sign=+1
            xr = x * math.cos(r) + y * math.sin(r); yr = -x * math.sin(r) + y * math.cos(r)
            ax, ay = cx + xr, cy + yr
            if num in bp:
                d = min(math.hypot(ax - u, ay - v) for u, v, _ in bp[num]); err.append(d)
                # nearest board pad of any number
                nn = min(((math.hypot(ax - u, ay - v), n2, net) for n2, l in bp.items() for u, v, net in l))
                detail.append((num, round(d, 2), nn[1], nn[2][:18], round(nn[0], 2)))
        out.append((sign, max(err) if err else 99, detail))
    res.append((ref, lcsc, title[:30], rot, [(s, round(e, 2)) for s, e, _ in out], out))
for r in sorted(res, key=lambda t: t[0]):
    if len(r) == 3: print(r); continue
    ref, lcsc, title, rot, summ, out = r
    best = min(out, key=lambda t: t[1])
    flag = "" if best[1] < 0.3 else "  <-- MISMATCH"
    print(f"{ref:5s} {lcsc:10s} {title:30s} rot={rot:5.0f} maxerr(CCW)={summ[0][1]:6.2f} maxerr(CW)={summ[1][1]:6.2f}{flag}")
    if flag or ref in ("U10","U6","D1","D3","D7","D10","Q7","Y1","U7","D2","D6","U1","U4","C1"):
        for d in out[0][2]: print("      CCW pad", d)
