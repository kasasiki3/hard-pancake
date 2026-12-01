# GND potential differences caused by the battery return current (shunt GND ends -> Q7 source), per 1A, relative to MCU VSSA
import sys, numpy as np
sys.path.insert(0, sys.argv[1]); from dcgrid import Grid
g = Grid(sys.argv[2]); g.crop(0, 72, 8, 74); g.build("GND")
q7s = np.concatenate([g.pad("Q7", n) for n in ("1", "2", "3")])
pts = {"MCU VSSA U3.19": g.pad("U3", "19"), "MCU VSS U3.47": g.pad("U3", "47"), "DRV pad U2.49": g.pad("U2", "49"), "DRV AGND U2.35": g.pad("U2", "35"),
       "TH2(A) GND": g.pad("TH2", "2"), "TH3(B) GND": g.pad("TH3", "2"), "TH1(C) GND": g.pad("TH1", "2"),
       "SNA tap NT2.2": g.pad("NT2", "2"), "SNB tap NT4.2": g.pad("NT4", "2"), "SNC tap NT6.2": g.pad("NT6", "2"),
       "C7 (ISENSE_A filter) GND": g.pad("C7", "2"), "R2 (VBUS_SENSE) GND": g.pad("R2", "2"), "U6 GND1": g.pad("U6", "4")}
for case, shunt in (("A", "R11"), ("B", "R13"), ("C", "R15")):
    g.solve(q7s, [(g.pad(shunt, "2"), 1.0)])
    ref = g.vavg(pts["MCU VSSA U3.19"])
    print("return via shunt %s (mV per A, relative to MCU VSSA):" % case, " | ".join("%s %+.3f" % (k, (g.vavg(c) - ref) * 1e3) for k, c in pts.items()))
