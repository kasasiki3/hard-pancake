import glob, os, re

print("=== 1. Existing FET model Qg simulation logs ===")
for fn in sorted(glob.glob("review/r1203/work_power_stage/qg_*.log")):
    raw = open(fn, "rb").read()
    t = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?(?: AT |=)\s*([-\d.e+]+)\s*$", t)}
    q = lambda k: m[k] * 1e-3 / 1e-9 if k in m else float("nan")
    qgd = (m["t_pl2"] - m["t_pl1"]) * 1e-3 / 1e-9 if "t_pl1" in m and "t_pl2" in m else float("nan")
    print(f"{os.path.basename(fn):18s}: Qg@4.5V={q('t_45'):5.1f}nC  Qg@10V={q('t_10'):5.1f}nC  Qgd={qgd:5.1f}nC  Qg_th={q('t_th'):4.1f}nC  Vpl={m.get('vgp', float('nan')):.2f}V")

print("\n=== 2. DRV8323R datasheet key sections ===")
t = open("review/r1203/work_power_stage/drv8323r.txt", encoding="utf-8").read()
pages = re.split(r"=====PAGE (\d+)=====", t)
pdict = {}
for i in range(1, len(pages), 2):
    pdict[int(pages[i])] = pages[i + 1]

for kw in ["Absolute Maximum Ratings", "Recommended Operating Conditions", "tDRIVE", "IDRIVE Pin", "VDS Pin", "MODE Pin", "GAIN Pin", "Table 8-4", "Table 8-5", "Table 8-6", "Table 8-7", "Strong Pulldown", "I_HOLD", "IHOLD", "IVCP", "VCP", "75 k"]:
    hits = [p for p, txt in sorted(pdict.items()) if kw.lower() in txt.lower()]
    print(f"{kw:35s}: {hits[:20]}")
