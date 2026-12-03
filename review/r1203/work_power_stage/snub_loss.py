"""スナバ抵抗(2.2Ω 1206 0.25W)の1周期あたりのエネルギーを、基板抽出寄生入りの既存ネットリスト(sim/loopL/spx_extracted2.netlist)で測る。
追加: .meas で Rsn1(高側スナバR)・Rsn2(低側スナバR)の I^2*R を積分し、1周期(1〜12µs)のエネルギーを出す。電圧25.2V・30V、電流10/40A、25/125℃、電流の向き2つ。
実際のスナバ容量は 2.2nF X7R 100V 0603 (DCバイアスで下がる)。ネットリストは2.0nF。
"""
import json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
P_ = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL"
W_ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2
S1.OUT = os.path.join(W_, "run_snub"); os.makedirs(S1.OUT, exist_ok=True)
LD = {ph: json.load(open(os.path.join(P_, "L2_%s_0.5.json" % ph), encoding="utf-8")) for ph in "ABC"}


def one(a):
    ph, vb, il, t, d = a
    net = S2.netlist(ph, LD[ph], il, t, d)
    net = net.replace(".param VB=25.2", ".param VB=%g" % vb)
    # 実装値に合わせる: ゲート抵抗4.7Ω(+ドライバ内1.2Ω)、ソース0.57nH
    net = re.sub(r"(?m)^(Rg[12] \S+ \S+) 1\.2$", r"\g<1> 5.9", net)
    ex = [".meas TRAN e_sn1 INTEG I(Rsn1)*I(Rsn1)*2.2 FROM 1u TO 12u", ".meas TRAN e_sn2 INTEG I(Rsn2)*I(Rsn2)*2.2 FROM 1u TO 12u",
          ".meas TRAN ipk1 MAX abs(I(Rsn1)) FROM 1u TO 12u", ".meas TRAN ipk2 MAX abs(I(Rsn2)) FROM 1u TO 12u",
          ".meas TRAN e_fet INTEG (Id(M1)*V(dhi,shi)+Id(M2)*V(dli,sli)) FROM 1u TO 12u"]
    net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
    m = S1.run("sn_%s_%g_%d_%d_%d" % (ph, vb, il, t, d), net)
    return a, m


if __name__ == "__main__":
    jobs = [(ph, vb, il, t, d) for ph in "AB" for vb in (25.2, 30) for il in (10, 40) for t in (125,) for d in (1, -1)]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, jobs))
    print("相 VB I T 向き | E_Rsn1(高側)µJ E_Rsn2(低側)µJ Ipk1 Ipk2 | 20kHz mW(高/低) 40kHz mW | FET損失(Id*Vds積分)µJ")
    for (ph, vb, il, t, d), m in res:
        e1, e2 = m.get("e_sn1", float("nan")) * 1e6, m.get("e_sn2", float("nan")) * 1e6
        print("%s %4.1f %3d %3d %2d | %.3f %.3f %.2fA %.2fA | %.1f/%.1f %.1f/%.1f | %.1f" % (
            ph, vb, il, t, d, e1, e2, m.get("ipk1", 0), m.get("ipk2", 0), e1 * 20e-3, e2 * 20e-3, e1 * 40e-3, e2 * 40e-3, m.get("e_fet", 0) * 1e6))
