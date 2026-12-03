"""Fit LTspice VDMOS parameters to NTMFS5C628NL datasheet (Qg@10V=52nC, Qg@4.5V=24nC, Qgd=4.5nC, Qgs=12nC, Vgp=3.0V, Ciss=3.6nF, Crss@25V=28pF)."""
import os, re, subprocess

LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fit_fet")
os.makedirs(W, exist_ok=True)

def test_model(tag, params):
    net = f"""* gate charge fit {tag}
Vdd vdd 0 48
Idl vdd d 50
Dfw d vdd DF
.model DF D(Is=1e-9 Rs=1m)
M1 d g 0 0 FET
Ig 0 g PWL(0 0 10n 1m 100u 1m)
.model FET VDMOS({params})
.tran 0 70u 0 20n
.meas TRAN t_45 WHEN V(g)=4.5 CROSS=1
.meas TRAN t_10 WHEN V(g)=10 CROSS=1
.meas TRAN t_pl1 WHEN V(d)=47 CROSS=1
.meas TRAN t_pl2 WHEN V(d)=1.5 CROSS=1
.meas TRAN vgp FIND V(g) AT=(t_pl1+t_pl2)/2
.end
"""
    f = os.path.join(W, f"{tag}.cir")
    open(f, "w", encoding="utf-8").write(net)
    subprocess.run([LT, "-b", f], timeout=120, creationflags=0x08000000)
    raw = open(f[:-4] + ".log", "rb").read()
    t = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?(?: AT |=)\s*([-\d.e+]+)\s*$", t)}
    q45 = m.get("t_45", float("nan")) * 1e6
    q10 = m.get("t_10", float("nan")) * 1e6
    qgd = (m.get("t_pl2", float("nan")) - m.get("t_pl1", float("nan"))) * 1e6
    qgs = m.get("t_pl1", float("nan")) * 1e6
    vgp = m.get("vgp", float("nan"))
    print(f"{tag:14s}: Qg@4.5={q45:5.1f}nC (DS 24) | Qg@10={q10:5.1f}nC (DS 52) | Qgs={qgs:5.1f}nC (DS 12) | Qgd={qgd:4.1f}nC (DS 4.5) | Vgp={vgp:.2f}V (DS 3.0)")

# Current model in sim/loopL/spx_extracted.py (25C)
test_model("current_25C", "Rg=0 Vto=1.6 Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=1e-12 TT=15n BV=66 Ibv=1m Rds=10Meg")

# Candidate datasheet-fitted models
# Note: in LTspice VDMOS, Cgs is constant. For Qg(10V) ~ 52nC with Qgd=4.5nC,
# Cgs*10V + Qgd + Cgdmax*(10-Vgp) ~ 52nC -> Cgs ~ 4.1-4.3nF, Cgdmax ~ 0.6-0.9n, A ~ 0.15-0.25
for tag, cgs, cgdmax, a_val, kp, vto in [
    ("fit1", 4.1, 0.70, 0.20, 65, 2.0),
    ("fit2", 4.2, 0.60, 0.15, 70, 2.0),
    ("fit3", 4.2, 0.55, 0.12, 80, 2.0),
    ("fit4", 4.3, 0.50, 0.10, 80, 2.0),
]:
    p = f"Rg=0 Vto={vto} Kp={kp} Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax={cgdmax}n Cgdmin=0.028n A={a_val} Cgs={cgs}n Cjo=4.5n M=0.42 VJ=0.8 Is=1e-12 TT=15n BV=66 Ibv=1m Rds=10Meg"
    test_model(tag, p)
