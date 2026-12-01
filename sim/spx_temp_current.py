"""SPxの負側の電流・温度の依存（2026-12-01）。査読r1130のGemini Carbonの回路（review/r1130/work_carbon/ltspice_part2.py の SPX_NET、スナバ2.2Ω＋2.2nF、IDRIVE 60/120mA）で、FETのモデルをCarbonの25℃（図7の容量）と125℃の間で直線内挿して回す。"""
import re, os, subprocess, sys
src = open(r"review/r1130/work_carbon/ltspice_part2.py", encoding="utf-8").read()
NET = re.search(r'SPX_NET = """(.*?)"""', src, re.S).group(1).replace(".param VB=25.2 IL=50", ".param VB=25.2 IL={il}")
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run", "spxsw"); os.makedirs(OUT, exist_ok=True)
def model(t):    # Carbon の M_FIG7(25℃) と M_125C の間を温度で直線内挿（Is は対数）
    a = (t - 25) / 100
    L = lambda x, y: x + (y - x) * a
    return (".model FET VDMOS(Rg=0 Vto=%.3f Kp=%.1f Rd=%.3fm Rs=%.3fm Rb=%.3fm Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n "
            "M=0.42 VJ=0.8 Is=%.3g TT=%.2fn BV=%.1f Ibv=1m Rds=10Meg)" % (L(1.6, .7), L(121, 90), L(1.4, 2.17), L(.4, .62), L(1.5, 1.8),
                                                                         1e-12 * 10 ** (4 * a), L(15, 22), L(66, 68)))
OLD = ".model FET VDMOS(Rg=0 Vto=2.1 Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.9n Cgdmin=0.028n A=1.2 Cgs=3.55n Cjo=9.5n M=0.5 VJ=0.8 Is=1p TT=15n BV=66 Ibv=1m Rds=10Meg)"
P = {"1x": dict(ld="0.9n", lsw="0.2n", lsh="0.8n", lret="0.5n", l45="0.7n"), "2x": dict(ld="1.8n", lsw="0.4n", lsh="1.6n", lret="1.0n", l45="1.4n")}
def run(tag, mod, il, par):
    f = os.path.join(OUT, tag + ".cir")
    open(f, "w").write(NET.format(fet_model=mod, rsn="2.2", csn="2.0n", c45v="1.2u", isrc="60m", isnk="120m", il=il, **par))
    subprocess.run([LT, "-b", f], timeout=300, creationflags=0x08000000)
    t = open(f[:-4] + ".log", "rb").read(); t = t.decode("utf-16-le" if b"\0" in t[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?=\s*([-\d.e+]+)", t)}
    return m.get("sp_min", float("nan")), m.get("t_sp_lt3v_ns", 0)
print("model   T    I   | 1x            | 2x")
for name, T in (("old", 25), ("fig7", 25), ("fig7", 80), ("fig7", 125)):
    for il in (10, 20, 30, 40, 50):
        mod = OLD if name == "old" else model(T)
        r = [run("%s_%d_%d_%s" % (name, T, il, k), mod, il, P[k]) for k in ("1x", "2x")]
        print("%-5s %4d %4d | %6.2fV %4.1fns | %6.2fV %4.1fns" % (name, T, il, r[0][0], r[0][1], r[1][0], r[1][1]), flush=True)
