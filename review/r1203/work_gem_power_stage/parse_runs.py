import glob, os, re

def parse_log(fn):
    raw = open(fn, "rb").read()
    t = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", "ignore")
    m = {}
    for line in t.splitlines():
        mo = re.match(r"(?i)^(\w+):\s*.*?=\s*([-\d.e+]+)", line)
        if mo:
            k, v = mo.group(1).lower(), float(mo.group(2))
            mo_at = re.search(r"\bAT\s+([-\d.e+]+)", line, re.I)
            if mo_at and "when" in line.lower():
                v = float(mo_at.group(1))
            m[k] = v
    return m

print("=== 1. Predecessor work_power_stage/run/id_*.log ===")
logs = sorted(glob.glob("review/r1203/work_power_stage/run/id_*.log"))
print("Found logs:", len(logs))
agg = {}
for fn in logs:
    m = parse_log(fn)
    if "sh_min" not in m:
        continue
    bn = os.path.basename(fn)[:-4]
    parts = bn.split("_")
    cfg = "_".join(parts[1:4])
    ph, temp, il, d = parts[4], int(parts[5]), int(parts[6]), int(parts[7])
    w = agg.setdefault((cfg, il), {"n": 0})
    w["n"] += 1
    for k in ("sh_min", "ghs_min", "gl_min", "sp_min"):
        w[k] = min(w.get(k, 99), m.get(k, 99))
    for k in ("glb", "ghb"):
        w[k + str(temp)] = max(w.get(k + str(temp), -99), m.get(k, -99))
    if temp == 125:
        w["E"] = max(w.get("E", 0), m.get("pl", 0) * 1e6)

for (cfg, il), w in sorted(agg.items(), key=lambda x: (x[0][1], x[0][0])):
    print(f"{cfg:14s} {il}A (n={w['n']:2d}): SH={w['sh_min']:6.2f} GHS={w['ghs_min']:6.2f} GL={w['gl_min']:6.2f} SP={w['sp_min']:6.2f} | GLb25/125={w.get('glb25',-1):.2f}/{w.get('glb125',-1):.2f} GHb25/125={w.get('ghb25',-1):.2f}/{w.get('ghb125',-1):.2f} | E125={w.get('E',0):.1f}uJ")

print("\n=== 2. Our run_gate/g_*.log (so far) ===")
for fn in sorted(glob.glob("review/r1203/work_gem_power_stage/run_gate/g_*.log")):
    m = parse_log(fn)
    bn = os.path.basename(fn)[:-4]
    if "sh_min" in m:
        ton = (m.get("t_on_90", float("nan")) - 3e-6) * 1e9 if "t_on_90" in m else float("nan")
        toff = (m.get("t_off_10", float("nan")) - 7e-6) * 1e9 if "t_off_10" in m else float("nan")
        vdspk = max(m.get("vdsl_pk", 0), m.get("vdsh_pk", 0))
        print(f"{bn:30s}: SH={m['sh_min']:6.2f} GHS={m.get('ghs_min',99):6.2f} GL={m['gl_min']:6.2f} SP={m['sp_min']:6.2f} VDS={vdspk:5.1f} | GLb={m.get('glb',-9):.3f} GHb={m.get('ghb',-9):.3f} | E={m.get('pl',0)*1e6:5.1f}uJ | ton90={ton:5.0f}ns toff10={toff:5.0f}ns")
    else:
        print(f"{bn:30s}: (incomplete/running)")
