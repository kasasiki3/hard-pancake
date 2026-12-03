import os, re, subprocess, sys

sys.path.insert(0, r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL")
import spx_extracted as S

LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), "q7")
os.makedirs(W, exist_ok=True)

def run(name, net):
    f = os.path.join(W, name + ".cir")
    open(f, "w", encoding="utf-8").write(net)
    subprocess.run([LT, "-b", f], timeout=300, creationflags=0x08000000)
    raw = open(f[:-4] + ".log", "rb").read()
    t = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?=\s*([-\d.e+]+)", t)}
    return m, t

def netlist(case, vb=25.2, rb=20e-3, lp=1.0e-6, lm=0.5e-6, temp=25):
    rev = case in ("rev", "revc")
    s = [f"* Q7 test {case}", f".param VB={vb:g}"]
    s += [f"Vb bp 0 {{VB}}", f"Rb bp bp1 {rb:g}", f"Lp bp1 plug_p {lp*1e9:g}n", f"Lm 0 plug_m {lm*1e9:g}n"]
    s += [".model SW SW(Ron=1m Roff=100Meg Vt=0.5 Vh=0.01)"]
    if case in ("normal", "rev", "revc"):
        s += ["Vsw sw 0 PWL(0 0 99.9u 0 100u 1)"]
        s += [f"S1 plug_p {'vbus' if not rev else 'dq'} sw 0 SW",
              f"S2 plug_m {'dq' if not rev else 'vbus'} sw 0 SW"]
    elif case == "off":
        s += ["Vsw2 sw2 0 PWL(0 1 99.9u 1 100u 0)",
              "S1 plug_p vbus sw2 0 SW",
              "S2 plug_m dq sw2 0 SW"]
    elif case == "regen_off":
        # Motor regenerating 30A into VBUS, battery unplugged at 100us
        s += ["Vsw2 sw2 0 PWL(0 1 99.9u 1 100u 0)",
              "S1 plug_p vbus sw2 0 SW",
              "S2 plug_m dq sw2 0 SW",
              "Ireg bgnd vbus PWL(0 30 120u 30 125u 0)"]

    # Board: Q7 (NTMFS5C628NL), D=BATT-(dq), S=GND(bgnd), G=g
    # R40=100k (VBUS -> G), D10=BZT52C12 (K=G, A=GND)
    # D1=SMBJ30A (K=VBUS, A=GND)
    # Input caps: 3x 82uF 22mOhm = 246uF 7.3mOhm + ceramics ~18uF
    s += [
        "M7 dq g bgnd bgnd FET",
        S.fet(temp),
        "R40 vbus g 100k",
        "Dz bgnd g DZ",
        ".model DZ D(Is=1e-12 Rs=15 BV=12 IBV=5m N=1 Cjo=60p)",
        "D1 bgnd vbus TVS",
        ".model TVS D(Is=1n Rs=0.8 BV=33.3 IBV=1m Cjo=2n N=1.2)",
        "Lel vbus e1 2n", "Rel e1 e2 7.3m", "Cel e2 bgnd 246u",
        "Cc vbus bgnd 18u Rser=3m",
        "Rleak bgnd 0 10Meg", "Rleak2 dq 0 10Meg",
    ]
    if case in ("normal", "rev"):
        s += ["Rload vbus bgnd 400"]  # ~60mA
    elif case == "revc":
        s += ["Rload vbus bgnd 400", f".ic V(vbus)={vb:g} V(bgnd)=0 V(e2)={vb:g} V(g)=11.8 V(dq)=0"]
    elif case == "off":
        s += ["Rload vbus bgnd 0.84", f".ic V(vbus)={vb:g} V(bgnd)=0.07 V(e2)={vb:g} V(g)=11.8 V(dq)=0.07"]
    elif case == "regen_off":
        s += [f".ic V(vbus)={vb:g} V(bgnd)=0 V(e2)={vb:g} V(g)=11.8 V(dq)=0"]

    s += [".options reltol=1e-3 abstol=1e-9 vntol=1e-5 cshunt=1e-15 gmin=1e-12",
          ".tran 0 5m 0 200n"]
    if case == "normal":
        s += [
            ".meas TRAN vbus_pk MAX V(vbus,bgnd) FROM 100u TO 5m",
            ".meas TRAN vgs_pk MAX V(g,bgnd) FROM 100u TO 5m",
            ".meas TRAN vgs_min MIN V(g,bgnd) FROM 100u TO 5m",
            ".meas TRAN id_pk MAX abs(Id(M7)) FROM 100u TO 5m",
            ".meas TRAN p_q7_pk MAX abs(V(dq,bgnd)*Id(M7)) FROM 100u TO 5m",
            ".meas TRAN e_q7 INTEG abs(V(dq,bgnd)*Id(M7)) FROM 100u TO 5m",
            ".meas TRAN t_vgs3 WHEN V(g,bgnd)=3 CROSS=1 TD=100u",
            ".meas TRAN t_vgs10 WHEN V(g,bgnd)=10 CROSS=1 TD=100u",
            ".meas TRAN i_tvs MAX abs(I(D1)) FROM 100u TO 5m",
            ".meas TRAN vgs_end FIND V(g,bgnd) AT=4.9m",
        ]
    elif case in ("rev", "revc"):
        s += [
            ".meas TRAN vgs_max MAX V(g,bgnd) FROM 100u TO 5m",
            ".meas TRAN vgs_min MIN V(g,bgnd) FROM 100u TO 5m",
            ".meas TRAN vds_max MAX V(dq,bgnd) FROM 100u TO 5m",
            ".meas TRAN vbus_min MIN V(vbus,bgnd) FROM 100u TO 5m",
            ".meas TRAN id_pk MAX abs(Id(M7)) FROM 100u TO 5m",
            ".meas TRAN i_tvs MAX abs(I(D1)) FROM 100u TO 5m",
            ".meas TRAN e_q7 INTEG abs(V(dq,bgnd)*Id(M7)) FROM 100u TO 5m",
            ".meas TRAN e_tvs INTEG abs(V(vbus,bgnd)*I(D1)) FROM 100u TO 5m",
        ]
    else:
        s += [
            ".meas TRAN vbus_pk MAX V(vbus,bgnd) FROM 100u TO 5m",
            ".meas TRAN vgs_max MAX V(g,bgnd) FROM 100u TO 5m",
            ".meas TRAN vgs_min MIN V(g,bgnd) FROM 100u TO 5m",
            ".meas TRAN vdq_max MAX V(dq,bgnd) FROM 100u TO 5m",
            ".meas TRAN vdq_min MIN V(dq,bgnd) FROM 100u TO 5m",
            ".meas TRAN i_tvs MAX abs(I(D1)) FROM 100u TO 5m",
        ]
    s += [".end"]
    return "\n".join(s) + "\n"

if __name__ == "__main__":
    cases = [
        ("normal_25v_std", "normal", dict(vb=25.2, lp=1e-6, lm=0.5e-6, rb=20e-3)),
        ("normal_25v_lowL", "normal", dict(vb=25.2, lp=0.3e-6, lm=0.2e-6, rb=10e-3)),
        ("normal_25v_hiL", "normal", dict(vb=25.2, lp=2.0e-6, lm=1.0e-6, rb=10e-3)),
        ("normal_10v", "normal", dict(vb=10.0, lp=1e-6, lm=0.5e-6, rb=20e-3)),
        ("rev_empty", "rev", dict(vb=25.2)),
        ("rev_charged", "revc", dict(vb=25.2)),
        ("off_30A", "off", dict(vb=25.2, lp=1e-6, lm=0.5e-6)),
        ("regen_off", "regen_off", dict(vb=25.2, lp=1e-6, lm=0.5e-6)),
    ]
    for tag, c, kw in cases:
        m, t = run(tag, netlist(c, **kw))
        out = {k: round(v, 5) for k, v in m.items() if k not in ("tnom", "temp", "options")}
        print(f"{tag:18s}: {out}", flush=True)
