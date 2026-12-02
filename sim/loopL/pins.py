"""DRV8323Rの絶対最大（7.1）のうち、過渡で効くピンを全部U2のピン基準で測る（2026-12-02）。
GHx−SHx（−1.6〜18V）、SHx の最大（VM+7）、SPx・SNx の最大、連続定格（SPx/SNx ±1V、GLx −0.5V、SHx −5V）を超えている時間の合計（各パルスの最長ではなく1周期の合計）。
FETのパッケージは NTMFS4955N（ソース1.0nH／ドレイン0.005nH／ゲート1.84nH、最悪側）と従来の0.3/0.3/1.0nH。使い方: python sim/loopL/pins.py"""
import json, os, re, sys
P_ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2
S1.OUT = os.path.join(P_, "run")
K = ["sp_min", "sp_max", "sn_min", "sn_max", "gl_min", "sh_min", "sh_max", "ghs_min", "ghs_max", "vm_max", "t_sp1", "t_sn1", "t_gl05", "t_sh5"]
for il in (40, 50):
    for tag, ls, ld, lg in (("0.3nH", .3, .3, 1.0), ("4955N", 1.0, .005, 1.84)):
        for ph in "ABC":
            Ld = json.load(open(os.path.join(P_, "L2_%s_0.5.json" % ph), encoding="utf-8"))
            w = {}
            for t in (25, 125):
                for d in (1, -1):
                    net = S2.netlist(ph, Ld, il, t, d)
                    net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", r"\g<1> %gn" % ls, net)
                    net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", r"\g<1> %gn" % ld, net)
                    net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", r"\g<1> %gn" % lg, net)
                    sh, pg, sp, sn = "t_U2_SH", "t_U2_GND", "t_U2_SP", "t_U2_SN"
                    vm = S2.PH[ph]["hs"] + ".D"
                    ex = [".meas TRAN ghs_min MIN V(gh0,%s) FROM 1u TO 12u" % sh, ".meas TRAN ghs_max MAX V(gh0,%s) FROM 1u TO 12u" % sh,
                          ".meas TRAN vm_max MAX V(dh,%s) FROM 1u TO 12u" % pg,
                          ".meas TRAN t_sp1 INTEG (if(abs(V(%s,%s))>1, 1e9, 0)) FROM 1u TO 12u" % (sp, pg),
                          ".meas TRAN t_sn1 INTEG (if(abs(V(%s,%s))>1, 1e9, 0)) FROM 1u TO 12u" % (sn, pg),
                          ".meas TRAN t_gl05 INTEG (if(V(gl00,%s)<-0.5, 1e9, 0)) FROM 1u TO 12u" % pg,
                          ".meas TRAN t_sh5 INTEG (if(V(%s,%s)<-5, 1e9, 0)) FROM 1u TO 12u" % (sh, pg)]
                    net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
                    m = S1.run("pin_%s_%s_%d_%d_%d" % (tag, ph, il, t, d), net)
                    for k in K:
                        v = m.get(k, float("nan"))
                        w[k] = v if k not in w else (max(w[k], v) if (k.endswith("max") or k.startswith("t_")) else min(w[k], v))
            print("%dA %-5s %s " % (il, tag, ph) + " ".join("%s=%.2f" % (k, w[k]) for k in K), flush=True)
