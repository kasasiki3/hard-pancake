"""CSA 入口の RC フィルタ（各線に直列 R、SP–SN 間に C）の効き目（2026-12-04）。python sim/sense_filter.py

ハーフブリッジは sim/bridge_sim.py と同じ（近似 VDMOS・寄生 1 倍）。変えた所:
- シャント 1mΩ＋ESL（LTspice のコイルは既定で Rser=1mΩ が付くので、ESL は Rser=1n にする。付けたままだと 2mΩ になる）（RLP25 は非公開なので 0.3／1nH の2通り）
- ケルビン線: シャントの両端 → U2 のピン。対の線 各 18nH（約 30mm、0.6nH/mm の見積もり）、結合 k=0.9
- フィルタ: 各線に R_F、U2 のピンの間に C_F（R_F=0 は無し）
- CSA: データシートの図（7.3.6）どおり SPx・SNx から 10kΩ で演算増幅器へ、帰還 200kΩ（20 倍）、基準 VREF/2=1.65V。
  増幅器は利得帯域 10MHz の 1 次（UGB、データシート 7.5）。出力 0.25〜3.05V で頭打ち（内部の状態も同じ幅で止める＝飽和からの戻りは
  楽観的。実物の戻りの時間はデータシートに無い）
見るもの: 低側が ON した後の SOx の誤差（理想 1.65−20mV/A×I との差、A 換算）、CSA の入口の差電圧の最大、SPx ピンの最小電圧（絶対最大 −3V/200ns）
"""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bridge_sim as BS   # noqa: E402

LT = BS.LT
OUT = os.path.join(HERE, "run", "sense_filter")
os.makedirs(OUT, exist_ok=True)

CSA = """
* --- shunt 1m + ESL
Rsh sp sx 1m
Lesl sx sn {esl} Rser=1n Rpar=100
* --- kelvin pair to U2 pins (pg = U2 GND)
Lkp sp kp 18n Rpar=1k
Lkn sn kn 18n Rpar=1k
Kk Lkp Lkn 0.9
Rfp kp pinp {rf}
Rfn kn pinn {rf}
{cf}
* --- CSA (gain 20): pinp -> 10k -> inv, pinn -> 10k -> nin, nin -> 200k -> ref(1.65V vs pg), out -> 200k -> inv
Vref ref pg 1.65
Rip pinp inv 10k
Rin pinn nin 10k
Rbr nin ref 200k
Rfb so inv 200k
* opamp: 1-pole, UGB 10MHz, internal state clamped (no windup)
Bint 0 x I=V(nin,inv)*2*pi*10Meg*1e-9
Cint x 0 1n
Dhi x xh DCL
Vhi xh 0 3.05
Dlo xl x DCL
Vlo xl 0 0.25
.model DCL D(Ron=1m Roff=1G Vfwd=0 Ilimit=10)
Bso so 0 V=V(x)
"""


def run(name, esl, rf, cf, il=30, sign=1, gear=False):
    d = dict(lcap="0.35n", ld="1n", lsw=".6n", lsh="1.8n", lret=".8n", lgh="24n", lgl="20n", isrc="60m", isnk="120m", il=il, vb=25.2,
             lbulk="8n", rbulk="30m", lbulk2="10n", snub="Rsn sw s1 2.2\nCsn s1 sp 2.2n", tt="15n", lpg="3n", vto=2.1)
    d["ldir"] = "sw 0 {IL}" if sign > 0 else "0 sw {IL}"
    d.update(th="3u", ton="4u", tl="1.5u", cl0=1, cl1=0, toff="7.5u", b0="3u", b1="7u", c0="9u", c1="12u")
    net = BS.NET.format(**d)
    net = net.replace("Rsh sp sn 0.5m\n", CSA.format(esl=esl, rf=rf if rf else "1u", cf=("Cf pinp pinn %s" % cf) if cf else ""))
    net = net.replace(".tran 0 12u 0 1n", ".tran 0 13u 0 1n")
    if gear:
        net = net.replace(".options reltol=2e-3", ".options method=gear reltol=2e-3")
    # 低側が再び ON するのは 9us（cl: 1.5us で OFF、7.5us 後に ON）。理想値との差を ON 後に測る
    meas = "\n".join([
        ".meas TRAN vd_pk MAX abs(V(pinp,pinn)) FROM 8.9u TO 13u",
        ".meas TRAN spin_min MIN V(pinp,pg) FROM 1u TO 13u",
        ".meas TRAN i_true AVG I(Rsh) FROM 11.9u TO 12u",
    ] + [".meas TRAN so_%d FIND V(so,pg) AT %gu" % (k, 9 + k / 10) for k in (5, 10, 15, 20, 25, 30)])
    net = net.replace(".end", meas + "\n.end")
    f = os.path.join(OUT, name + ".cir")
    open(f, "w").write(net)
    subprocess.run([LT, "-b", f], timeout=300, creationflags=0x08000000)
    log = open(f[:-4] + ".log", "rb").read()
    log = log.decode("utf-16-le" if b"\0" in log[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?=\s*([-\d.e+]+)", log)}
    if "i_true" not in m:
        if not gear:
            return run(name, esl, rf, cf, il, sign, gear=True)
        print(name, "収束せず"); return None
    i = m["i_true"]
    err = {k: (1.65 - m["so_%d" % k]) / 0.02 - i for k in (5, 10, 15, 20, 25, 30)}
    print("%-26s I=%5.1fA 入口差最大 %.3fV SPxピン最小 %+.2fV  誤差[A] " % (name, i, m["vd_pk"], m["spin_min"])
          + " ".join("%.1fus:%+.2f" % (k / 10, err[k]) for k in (5, 10, 15, 20, 25, 30)), flush=True)
    return m


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for esl in ("0.3n", "1n"):
        for il in (30, 40):
            for s in (1, -1):
                for tag, rf, cf in (("なし", 0, None), ("22Ω+4.7nF", 22, "4.7n"), ("22Ω+2.2nF", 22, "2.2n"), ("47Ω+4.7nF", 47, "4.7n")):
                    run("esl%s_%dA_%s_%s" % (esl, il, "out" if s > 0 else "in", tag.replace("Ω", "R").replace("+", "_")), esl, rf, cf, il, s)
