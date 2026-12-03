import json, os, re, sys
from concurrent.futures import ThreadPoolExecutor

P_ = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL"
W_ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2

S1.OUT = os.path.join(W_, "run_snub")
os.makedirs(S1.OUT, exist_ok=True)
LD = {ph: json.load(open(os.path.join(P_, f"L2_{ph}_0.5.json"), encoding="utf-8")) for ph in "AB"}

def one(a):
    ph, vb, il, t, d, csn = a
    net = S2.netlist(ph, LD[ph], il, t, d)
    net = net.replace(".param VB=25.2", f".param VB={vb:g}")
    net = re.sub(r"(?m)^(Rg[12] \S+ \S+) 1\.2$", r"\g<1> 5.9", net)
    net = re.sub(r"(?m)^(Csn[12] \S+ \S+) 2\.0n$", rf"\g<1> {csn:g}n", net)
    ex = [
        "Dgh t_U2_SH gh0 DBODY",
        ".model DBODY D(Is=1e-12 Rs=1 N=1)",
        ".meas TRAN e_sn1 INTEG I(Rsn1)*I(Rsn1)*2.2 FROM 1u TO 12u",
        ".meas TRAN e_sn2 INTEG I(Rsn2)*I(Rsn2)*2.2 FROM 1u TO 12u",
        ".meas TRAN ipk1 MAX abs(I(Rsn1)) FROM 1u TO 12u",
        ".meas TRAN ipk2 MAX abs(I(Rsn2)) FROM 1u TO 12u",
        ".meas TRAN p_pk1 MAX I(Rsn1)*I(Rsn1)*2.2 FROM 1u TO 12u",
        ".meas TRAN p_pk2 MAX I(Rsn2)*I(Rsn2)*2.2 FROM 1u TO 12u",
    ]
    net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
    m = S1.run(f"sn_{ph}_{vb:g}_{il}_{t}_{d}_{csn:g}", net)
    return a, m

if __name__ == "__main__":
    jobs = [(ph, vb, il, 125, d, 2.2) for ph in "AB" for vb in (25.2, 30.0) for il in (10, 40) for d in (1, -1)]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, jobs))
    print("PH  VB   I  dir | E1(uJ) E2(uJ) | P20k(mW) H/L | P40k(mW) H/L | Ipk1/2(A) | Ppk1/2(W)")
    for (ph, vb, il, t, d, csn), m in res:
        e1 = m.get("e_sn1", float("nan")) * 1e6
        e2 = m.get("e_sn2", float("nan")) * 1e6
        print(f"{ph}  {vb:4.1f} {il:2d} {d:2d}  | {e1:6.3f} {e2:6.3f} | {e1*20e-3:5.1f}/{e2*20e-3:5.1f} | {e1*40e-3:5.1f}/{e2*40e-3:5.1f} | {m.get('ipk1',0):4.2f}/{m.get('ipk2',0):4.2f} | {m.get('p_pk1',0):5.1f}/{m.get('p_pk2',0):5.1f}")
