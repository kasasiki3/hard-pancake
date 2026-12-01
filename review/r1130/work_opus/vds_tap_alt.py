# Alternative VDRAIN tap: VBUS potential at candidate points vs high-side drain, DC from XT60 (mOhm)
import sys, numpy as np
sys.path.insert(0, sys.argv[1]); from dcgrid import Grid
g = Grid(sys.argv[2]); g.crop(0, 72, 18, 74); g.build("VBUS")
xt = np.concatenate([g.pad("J1", "1", l) for l in range(4)])
taps = {"NT7 now (35.5,46.2)": g.pad("NT7", "2"), "R1.1 bar right end (70,50.3)": g.pad("R1", "1"), "C3+ (66.3,45.9)": g.pad("C3", "1"), "C2+ (48.9,46.2)": g.pad("C2", "1")}
for hs in ("Q1", "Q3", "Q5"):
    dr = g.pad(hs, "5"); g.solve(dr, [(xt, 1.0)])
    print(hs, " ".join("%s: %+.2f" % (k, (g.vavg(c) - g.vavg(dr)) * 1e3) for k, c in taps.items()))
