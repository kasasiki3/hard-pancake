# BATT- island: XT60- -> Q7 drain, with/without the 4 vias whose ring overlaps Q7.5 (30A)
import sys, numpy as np
sys.path.insert(0, sys.argv[1]); from dcgrid import Grid
BAD = [(8.970, 67.000), (8.970, 66.000), (10.000, 62.680), (13.600, 62.680)]
for drop in (False, True):
    g = Grid(sys.argv[2]); I = 30.0
    g.crop(0, 30, 50, 74)
    if drop:
        V = g.VIAS.copy()
        for k, (x, y, dr, vc) in enumerate(V):
            if any(abs(x - bx) < 0.02 and abs(y - by) < 0.02 for bx, by in BAD): V[k][3] = 0
        g.VIAS = V
    g.build("Net-(J1-Pin_2)")
    q7d = g.pad("Q7", "5"); j1 = np.concatenate([g.pad("J1", "2", l) for l in range(4)])
    g.solve(q7d, [(j1, I)])
    vc = g.via_currents(); top = sorted(vc.items(), key=lambda t: -t[1])[:6]
    print("drop4=%s: R(XT60- -> Q7.5) = %.3f mOhm, vias=%d, top via currents: %s" % (drop, g.vavg(j1) / I * 1e3, len(vc),
          ", ".join("(%.2f,%.2f) %.2fA" % (g.VIAS[k][0], g.VIAS[k][1], a) for k, a in top)))
    jd = g.layer_density(0); print("   F.Cu max density %.1f A/mm" % np.nanmax(jd))
