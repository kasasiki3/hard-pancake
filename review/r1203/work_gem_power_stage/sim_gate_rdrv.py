"""Fast verification of datasheet-fitted FET model with finite DRV8323 ISTRONG resistance (2 ohm) and Rg=0 vs 4.7 ohm at Ls=0.57nH."""
import json, os, re, sys
from concurrent.futures import ThreadPoolExecutor

P_ = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL"
W_ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2

S1.OUT = os.path.join(W_, "run_gate2")
os.makedirs(S1.OUT, exist_ok=True)
LD = {ph: json.load(open(os.path.join(P_, f"L2_{ph}_0.5.json"), encoding="utf-8")) for ph in "B"}

def fet_ds(t):
    a = (t - 25) / 100.0
    L = lambda x, y: x + (y - x) * a
    return (
        f".model FET VDMOS(Rg=0 Vto={L(1.85, 0.7):.3f} Kp={L(75, 55):.1f} "
        f"Rd={L(1.4, 2.21):.3f}m Rs={L(0.4, 0.63):.3f}m Rb={L(1.5, 1.8):.3f}m "
        f"Cgdmax=0.52n Cgdmin=0.028n A=0.25 Cgs=4.25n Cjo=4.5n M=0.42 VJ=0.8 "
        f"Is={1e-12 * 10**(4*a):.3g} TT={L(15, 22):.2f}n BV={L(66, 68):.1f} Ibv=1m Rds=10Meg)"
    )

def one(args):
    tag, rx, r_drv_pull, d = args
    net = S2.netlist("B", LD["B"], 40, 125, d)
    net = re.sub(r"(?m)^\.model FET VDMOS\(.*\)$", fet_ds(125), net)
    net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", r"\g<1> 0.57n", net)
    net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", r"\g<1> 0.13n", net)
    net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", r"\g<1> 1.37n", net)
    net = re.sub(r"(?m)^(Rg[12] \S+ \S+) 1\.2$", rf"\g<1> {1.2 + rx:g}", net)
    if r_drv_pull is not None:
        g_val = 1.0 / r_drv_pull
        net = net.replace("I=limit(4*(", f"I=limit({g_val:.3f}*(")
    ex = [
        "Dgh t_U2_SH gh0 DBODY",
        ".model DBODY D(Is=1e-12 Rs=1 N=1)",
        ".meas TRAN ghs_min MIN V(gh0,t_U2_SH) FROM 1u TO 12u",
        ".meas TRAN glb MAX V(gli,sli) FROM 3u TO 4.5u",
        ".meas TRAN ghb MAX V(ghi,shi) FROM 9u TO 10.5u",
        ".meas TRAN pl INTEG (Id(M1)*V(dhi,shi)+Id(M2)*V(dli,sli)) FROM 1u TO 12u",
    ]
    net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
    m = S1.run(f"g2_{tag}_{d}", net)
    return args, m

if __name__ == "__main__":
    jobs = [
        ("ds_4.7_R2", 4.7, 2.0, 1),
        ("ds_4.7_R2", 4.7, 2.0, -1),
        ("ds_0_R025", 0.0, None, 1),
        ("ds_0_R025", 0.0, None, -1),
    ]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, jobs))
    for (tag, rx, rdrv, d), m in res:
        vdspk = max(m.get("vdsl_pk", 0), m.get("vdsh_pk", 0))
        print(f"{tag:12s} dir={d:2d}: SH={m.get('sh_min',99):6.2f} GHS={m.get('ghs_min',99):6.2f} GL={m.get('gl_min',99):6.2f} SP={m.get('sp_min',99):6.2f} VDS={vdspk:5.1f} | GLb={m.get('glb',-9):.3f} GHb={m.get('ghb',-9):.3f} | E={m.get('pl',0)*1e6:5.1f}uJ", flush=True)
