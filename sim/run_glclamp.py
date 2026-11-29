"""2026-11-29 低側ゲートGLxの負の振れを、GLx–PGNDのショットキーでどこまで抑えられるか（run_50A.py と同じ条件）。

GLxの絶対最大は200nsで−1.5V（DRV8323Rデータシート7.1）。DRVの内部にGLxの負側のクランプの規定は無い。
moteus c1（DRV8323S）は各GLxとGNDPWRの間にBAT41KFILMを入れている。
ダイオードはDRVのピンのそば（ピン〜ダイオード〜PGNDの寄生 LD_CL）に置く想定。

モデル（近似）:
  BAT41KFILM: データシートの2点（0.45V@1mA、1V@200mA）に合わせた Is・N・Rs。Cj 2pF
  1N5819WS（JLC基本部品 C191023、SOD-323、40V 1A、0.6V@1A）・B5819W（C8598、SOD-123）:
    LTspice標準の1N5819（同じ1A 40Vのショットキー）。小さい外形の品の実測ではない
"""
from bridge_sim import run
from run_snub import snub

new = dict(ld=".9n", lsw=".2n", lsh=".8n", lret=".5n", lgh="30n", lgl="30n")
x2 = dict(new, lsw=".4n", lsh="1.6n", ld="1.8n", lret="1n")
k75 = dict(isrc="60m", isnk="120m")
k18 = dict(isrc="30m", isnk="60m")
MODELS = {
    "none": None,
    "BAT41": "D(Is=5.1e-10 N=1.2 Rs=1.9 Cjo=2p Bv=100)",
    "1N5819": "D(Is=31.7u Rs=.051 N=1.373 Cjo=110p M=.35 Eg=.69 Xti=2 Bv=40)",
}


def sn(l45, model, lcl):
    s = snub("1", "4.7n").replace("L45 dh n45 3n", "L45 dh n45 %s" % l45)
    if model:
        s += "\nLcl gl00 kcl %s Rpar=100\nDcl pg kcl DCL\n.model DCL %s\n.meas TRAN idcl_pk MAX I(Dcl) FROM 1u TO 12u\n" % (lcl, model)
    return s


if __name__ == "__main__":
    print("GLx–PGNDの最小値 gl_min（絶対最大 −1.5V/200ns）、ダイオードの電流の最大 idcl_pk、SPxの最小 sp_min")
    for pname, par, l45 in (("new", new, ".8n"), ("x2", x2, "1.6n")):
        for kname, k in (("75k", k75), ("18k", k18)):
            for mname, model in MODELS.items():
                for lcl in (("1n", "3n") if model else ("-",)):
                    for s in (1, -1):
                        tag = "GLC_%s_%s_%s_%s_%s" % (pname, kname, mname, lcl.replace("-", "na"), "out" if s > 0 else "in")
                        run(tag, sign=s, snub=sn(l45, model, lcl), il=50, **dict(par, **k))
