import os, re, subprocess, sys
sys.path.insert(0, r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL")
import spx_extracted as S
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
def run(name, net):
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + ".cir")
    open(f, "w").write(net)
    subprocess.run([LT, "-b", f], timeout=300, creationflags=0x08000000)
    t = open(f[:-4] + ".log", "rb").read(); t = t.decode("utf-16-le" if b"\0" in t[:40] else "utf-8", "ignore")
    return t
for T in (25, 125):
  for vdd, idd in ((48, 50), (25, 50), (25, 20)):
    net = f"""* gate charge test
.param VD={vdd} ID={idd}
Vdd vdd 0 {{VD}}
Idl vdd d {{ID}}
Dfw d vdd DF
.model DF D(Is=1e-9 Rs=1m)
M1 d g 0 0 FET
Ig 0 g PWL(0 0 10n 1m 100u 1m)
{S.fet(T)}
.tran 0 80u 0 20n
.meas TRAN t_th WHEN V(g)=2.0 CROSS=1
.meas TRAN t_pl1 WHEN V(d)={vdd-1} CROSS=1
.meas TRAN t_pl2 WHEN V(d)=1.5 CROSS=1
.meas TRAN t_10 WHEN V(g)=10 CROSS=1
.meas TRAN t_45 WHEN V(g)=4.5 CROSS=1
.meas TRAN vgp FIND V(g) AT=(t_pl1+t_pl2)/2
.end
"""
    t = run(f"qg_{T}_{vdd}_{idd}", net)
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?(?: AT |=)\s*([-\d.e+]+)\s*$", t)}
    q = lambda k: m[k]*1e-3/1e-9 if k in m else float('nan')
    print(T, vdd, idd, "Qg@4.5V=%.1fnC Qg@10V=%.1fnC Qgd(Vds %g->1.5)=%.1fnC  Qg(th2V)=%.1f Vplateau=%.2fV" % (q('t_45'), q('t_10'), vdd, (m['t_pl2']-m['t_pl1'])*1e-3/1e-9, q('t_th'), m.get('vgp', float('nan'))), flush=True)
