# Re-run the final-layout GLx clamp sims (sim/run/H73_*.cir, read-only) with (1) the board's snubber 2.2R+2.2nF
# and (2) a diode model fitted to the hongjiacheng RB160M-30 datasheet (C7502715): VF 0.48/0.55V@1A, 0.82/0.875V@3A, CD<=120pF@4V
import os, re, subprocess, glob, sys
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "glc")
SRC = sys.argv[1]
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
# fit: VF = N*Vt*ln(I/Is) + I*Rs with N=1.3 -> max: Is=5.7u Rs=0.144 ; typ: Is=58u Rs=0.152
D = {"orig1N5819": None,
     "RO_max": "D(Is=5.7u N=1.3 Rs=.144 Cjo=200p M=.4 VJ=.35 Bv=33)",
     "RO_typ": "D(Is=58u N=1.3 Rs=.152 Cjo=200p M=.4 VJ=.35 Bv=33)"}
MEAS = ".meas TRAN idcl_pk MAX I(Dcl) FROM 1u TO 12u\n.meas TRAN gl_minpin MIN V(tap,pg) FROM 1u TO 12u\n"
def run(src, tag, snub_fix, dmodel):
    s = open(src, encoding="utf-8", errors="ignore").read()
    if snub_fix:
        s = re.sub(r"Rsh1 dh s1 1\b", "Rsh1 dh s1 2.2", s); s = re.sub(r"Rsl1 dl s2 1\b", "Rsl1 dl s2 2.2", s)
        s = s.replace("Csh1 s1b sw 4.7n", "Csh1 s1b sw 2.2n").replace("Csl1 s2b sp 4.7n", "Csl1 s2b sp 2.2n")
    if dmodel: s = re.sub(r"\.model DCL D\([^)]*\)", ".model DCL " + dmodel, s)
    s = s.replace(".end", MEAS + ".end")
    f = os.path.join(OUT, tag + ".cir"); open(f, "w", encoding="utf-8").write(s)
    subprocess.run([LT, "-b", f], timeout=300, creationflags=0x08000000)
    t = open(f[:-4] + ".log", "rb").read(); t = t.decode("utf-16-le" if b"\0" in t[:40] else "utf-8", "ignore")
    return {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?=\s*([-\d.e+]+)", t)}
rows = []
for src in sorted(glob.glob(os.path.join(SRC, "H73_*_out.cir")) + glob.glob(os.path.join(SRC, "H73_*_in.cir"))):
    base = os.path.basename(src)[:-4]
    for vname, sf, dm in (("orig", False, None), ("snub22", True, None), ("snub22_ROmax", True, D["RO_max"]), ("snub22_ROtyp", True, D["RO_typ"])):
        m = run(src, base + "__" + vname, sf, dm)
        rows.append((base, vname, m.get("gl_min"), m.get("gl_minpin"), m.get("sp_min"), m.get("idcl_pk"), m.get("vdsl_pk"), m.get("sw_min")))
        print("%-18s %-14s gl_min=%7.3f gl_pin=%7.3f sp_min=%7.3f idcl=%6.3f vdsl_pk=%5.1f sw_min=%6.2f" % rows[-1], flush=True)
