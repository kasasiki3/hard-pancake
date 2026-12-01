# Q7 reverse-polarity FET: hot-plug transients (forward / reverse) with LTspice batch
import os, re, subprocess, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
FET = ".model FET VDMOS(Rg=0 Vto={vto} Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.9n Cgdmin=0.028n A=1.2 Cgs=3.55n Cjo=9.5n M=0.5 VJ=0.8 Is=1p TT=15n BV=66 Ibv=1m Rds=10Meg)"
NET = """* Q7 hot plug ({mode})
* battery: ideal source + ESR, contact closes as 20ns ramp; cable L/R on both conductors
Vb bat 0 PWL(0 0 1u 0 1.02u {vb})
Rbi bat b1 {rbat}
Lp b1 cp {lc} Rpar=50
Rp cp cp2 5m
Ln 0 cn {lc} Rpar=50
Rn cn cn2 5m
* forward: + -> VBUS, - -> BATT- (Q7 drain). reverse: + -> BATT-, - -> VBUS
{conn}
* board between vbus and bgx (bgx = Q7 source)
Cbk vbus k1 300u
Rbk k1 k2 10m
Lbk k2 bgx 5n
Ccer vbus c1 10u
Rcer c1 bgx 3m
* TVS SMBJ30A (VBR 33.3-36.8V, clamp 48.4V@12.4A): anode bgx, cathode vbus
Dtvs bgx vbus TVS
.model TVS D(Is=1e-11 N=1.6 Rs=0.9 BV=34 IBV=1m Cjo=1.5n M=0.4)
* bridge body diodes (3 phases: LS + HS in series), bgx -> vbus
Dlb bgx sw BD
Dhb sw vbus BD
.model BD D(Is=3p N=1.1 Rs=0.7m Cjo=20n M=0.5 TT=15n)
* Q7: D=bm, G=g7, S=bgx
M7 bm g7 bgx bgx FET
R40 vbus g7 100k
Dz bgx g7 ZEN
.model ZEN D(Is=1e-14 N=1.0 Rs=15 BV=11.6 IBV=1m Cjo=80p M=0.33)
{fet}
.options reltol=1e-3 abstol=1e-7 vntol=1e-5 cshunt=1e-15
.tran 0 {tend} 0 {tstep}
.meas TRAN vds_max MAX V(bm,bgx)
.meas TRAN vds_min MIN V(bm,bgx)
.meas TRAN vgs_max MAX V(g7,bgx)
.meas TRAN vgs_min MIN V(g7,bgx)
.meas TRAN vbus_max MAX V(vbus,bgx)
.meas TRAN vbus_min MIN V(vbus,bgx)
.meas TRAN id_max MAX Id(M7)
.meas TRAN id_min MIN Id(M7)
.meas TRAN ptot INTEG V(bm,bgx)*Id(M7)
.meas TRAN itvs_max MAX -I(Dtvs)
.meas TRAN etvs INTEG -V(vbus,bgx)*I(Dtvs)
.meas TRAN vbus_end FIND V(vbus,bgx) AT {tend}
.meas TRAN vgs_end FIND V(g7,bgx) AT {tend}
.meas TRAN t_on WHEN V(g7,bgx)=4 RISE=1
.end
"""
def run(name, mode, vb=25.2, lc="0.5u", rbat="20m", vto=1.6, tend="2m", tstep="10n"):
    conn = {"fwd": "Rcp cp2 vbus 1m\nRcn cn2 bm 1m", "rev": "Rcp cp2 bm 1m\nRcn cn2 vbus 1m"}[mode]
    f = os.path.join(HERE, name + ".cir")
    open(f, "w").write(NET.format(mode=mode, vb=vb, lc=lc, rbat=rbat, conn=conn, fet=FET.format(vto=vto), tend=tend, tstep=tstep))
    subprocess.run([LT, "-b", f], timeout=600, creationflags=0x08000000)
    log = open(f[:-4] + ".log", "rb").read()
    log = log.decode("utf-16-le" if b"\0" in log[:40] else "utf-8", "ignore")
    m = {a.lower(): b for a, b in re.findall(r"(?im)^(\w+):\s*.*?=\s*([-\d.e+]+)", log)}
    print("%-26s" % name, " ".join("%s=%s" % (k, ("%.3g" % float(v))) for k, v in m.items()) if m else log[-800:], flush=True)
    return m
if __name__ == "__main__":
    for mode in ("rev", "fwd"):
        for lc, rbat in (("0.5u", "20m"), ("1u", "10m"), ("0.2u", "30m")):
            for vto in (1.2, 1.6, 2.0):
                run("q7_%s_L%s_R%s_vt%s" % (mode, lc, rbat, vto), mode, lc=lc, rbat=rbat, vto=vto)

def sweep_rev():
    # reverse plug: sweep cable L and battery ESR, also 4S/6S full charge
    for vb in (16.8, 25.2):
        for lc in ("0.1u", "0.2u", "0.5u", "1u", "2u"):
            for rbat in ("5m", "15m", "30m"):
                run("rev_v%s_L%s_R%s" % (vb, lc, rbat), "rev", vb=vb, lc=lc, rbat=rbat, vto=1.6, tend="200u", tstep="2n")
