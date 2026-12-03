"""Compare current FET model (Qgd=2.4nC) vs datasheet-fitted FET model (Qgd=4.5nC, Qg=52nC)
in sim/loopL/spx_extracted2 with R44-49=4.7ohm, IDRIVE=60/120mA (R7=75k), and also check IDRIVE=30/60mA (18k)
and finite ISTRONG resistance (1.5ohm vs ideal 0.25ohm).
"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

P_ = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL"
W_ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2

LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
S1.OUT = os.path.join(W_, "run_gate")
os.makedirs(S1.OUT, exist_ok=True)
LD = {ph: json.load(open(os.path.join(P_, f"L2_{ph}_0.5.json"), encoding="utf-8")) for ph in "AB"}

def fet_ds(t):
    # Datasheet-fitted NTMFS5C628NL: Qg@10V~52nC, Qg@4.5V~24nC, Qgd~4.5nC, Qgs~12nC, Vgp~3.0V
    a = (t - 25) / 100.0
    L = lambda x, y: x + (y - x) * a
    # Vto: 25C typ 1.85V (plateau 3.0V at 50A with Kp=75), 125C worst-case min Vth=0.7V -> use L(1.85, 0.7) for worst-case dV/dt
    return (
        f".model FET VDMOS(Rg=0 Vto={L(1.85, 0.7):.3f} Kp={L(75, 55):.1f} "
        f"Rd={L(1.4, 2.21):.3f}m Rs={L(0.4, 0.63):.3f}m Rb={L(1.5, 1.8):.3f}m "
        f"Cgdmax=0.52n Cgdmin=0.028n A=0.25 Cgs=4.25n Cjo=4.5n M=0.42 VJ=0.8 "
        f"Is={1e-12 * 10**(4*a):.3g} TT={L(15, 22):.2f}n BV={L(66, 68):.1f} Ibv=1m Rds=10Meg)"
    )

# First verify fet_ds(25) gate charge
def verify_qg():
    net = f"""* qg verify
Vdd vdd 0 48
Idl vdd d 50
Dfw d vdd DF
.model DF D(Is=1e-9 Rs=1m)
M1 d g 0 0 FET
Ig 0 g PWL(0 0 10n 1m 100u 1m)
{fet_ds(25)}
.tran 0 70u 0 20n
.meas TRAN t_45 WHEN V(g)=4.5 CROSS=1
.meas TRAN t_10 WHEN V(g)=10 CROSS=1
.meas TRAN t_pl1 WHEN V(d)=47 CROSS=1
.meas TRAN t_pl2 WHEN V(d)=1.5 CROSS=1
.end
"""
    f = os.path.join(S1.OUT, "verify_qg.cir")
    open(f, "w", encoding="utf-8").write(net)
    subprocess.run([LT, "-b", f], timeout=120, creationflags=0x08000000)
    raw = open(f[:-4] + ".log", "rb").read()
    t = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?(?: AT |=)\s*([-\d.e+]+)\s*$", t)}
    print(f"Verify fet_ds(25): Qg@4.5={m['t_45']*1e6:.1f}nC, Qg@10={m['t_10']*1e6:.1f}nC, Qgs={m['t_pl1']*1e6:.1f}nC, Qgd={(m['t_pl2']-m['t_pl1'])*1e6:.1f}nC", flush=True)

def one(args):
    tag, use_ds, rx, ls, ld, lg, r_drv_pull, ph, t, il, d = args
    net = S2.netlist(ph, LD[ph], il, t, d)
    if use_ds:
        net = re.sub(r"(?m)^\.model FET VDMOS\(.*\)$", fet_ds(t), net)
    net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", rf"\g<1> {ls:g}n", net)
    net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", rf"\g<1> {ld:g}n", net)
    net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", rf"\g<1> {lg:g}n", net)
    net = re.sub(r"(?m)^(Rg[12] \S+ \S+) 1\.2$", rf"\g<1> {1.2 + rx:g}", net)
    if r_drv_pull is not None:
        # Replace ideal 0.25 ohm (4*V) conductance with 1/r_drv_pull
        g_val = 1.0 / r_drv_pull
        net = net.replace("I=limit(4*(", f"I=limit({g_val:.3f}*(")
    ex = [
        "Dgh t_U2_SH gh0 DBODY",
        ".model DBODY D(Is=1e-12 Rs=1 N=1)",
        ".meas TRAN ghs_min MIN V(gh0,t_U2_SH) FROM 1u TO 12u",
        ".meas TRAN glb MAX V(gli,sli) FROM 3u TO 4.5u",
        ".meas TRAN ghb MAX V(ghi,shi) FROM 9u TO 10.5u",
        ".meas TRAN t_on_90 WHEN V(ghi,shi)=9.0 CROSS=1 TD=3u",
        ".meas TRAN t_off_10 WHEN V(ghi,shi)=1.0 CROSS=1 TD=7u",
        ".meas TRAN pl INTEG (Id(M1)*V(dhi,shi)+Id(M2)*V(dli,sli)) FROM 1u TO 12u",
    ]
    net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
    m = S1.run(f"g_{tag}_{ph}_{t}_{il}_{d}", net)
    return args, m

if __name__ == "__main__":
    verify_qg()
    cfgs = [
        # (tag, use_ds, rx, ls, ld, lg, r_drv_pull)
        ("cur_4.7_0.57", False, 4.7, 0.57, 0.13, 1.37, None),
        ("ds_4.7_0.57",  True,  4.7, 0.57, 0.13, 1.37, None),
        ("cur_4.7_1.0",  False, 4.7, 1.00, 0.005, 1.84, None),
        ("ds_4.7_1.0",   True,  4.7, 1.00, 0.005, 1.84, None),
        ("ds_4.7_1.0_R2",True,  4.7, 1.00, 0.005, 1.84, 2.0),
        ("ds_0_1.0",     True,  0.0, 1.00, 0.005, 1.84, None),
    ]
    jobs = [(c[0], c[1], c[2], c[3], c[4], c[5], c[6], ph, t, 40, d) for c in cfgs for ph in "B" for t in (125,) for d in (1, -1)]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, jobs))
    print("\nCFG            PH dir | SHmin  GHSmin GLmin  SPmin | VdsPk | GLb(125C) GHb(125C) | E_fet(uJ) | ton90(ns)")
    for (tag, use_ds, rx, ls, ld, lg, rdrv, ph, t, il, d), m in res:
        ton = (m.get("t_on_90", float("nan")) - 3e-6) * 1e9 if "t_on_90" in m else float("nan")
        vdspk = max(m.get("vdsl_pk", 0), m.get("vdsh_pk", 0))
        print(f"{tag:14s} {ph}  {d:2d}  | {m.get('sh_min',99):6.2f} {m.get('ghs_min',99):6.2f} {m.get('gl_min',99):6.2f} {m.get('sp_min',99):6.2f} | {vdspk:5.1f} | {m.get('glb',-9):9.3f} {m.get('ghb',-9):9.3f} | {m.get('pl',0)*1e6:9.1f} | {ton:7.0f}")
