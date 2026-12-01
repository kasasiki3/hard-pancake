# GND return path: shunt GND ends -> Q7 source; BATT- island: XT60- -> Q7 drain. 30A battery current.
import sys, numpy as np
sys.path.insert(0, sys.argv[1]); from dcgrid import Grid
g = Grid(sys.argv[2]); I = 30.0
g.crop(0, 72, 33, 74)
g.build("GND")
q7s = np.concatenate([g.pad("Q7", n) for n in ("1", "2", "3")])
sh = {"A(R11)": g.pad("R11", "2"), "B(R13)": g.pad("R13", "2"), "C(R15)": g.pad("R15", "2")}
print("== GND: shunt GND end -> Q7 source (S1-S3 pads at 0V)")
for k, c in sh.items():
    g.solve(q7s, [(c, 1.0)]); print("  R %s -> Q7 source = %.3f mOhm" % (k, g.vavg(c) * 1e3))
cases = {"all A": {"A(R11)": 1}, "all B": {"B(R13)": 1}, "all C": {"C(R15)": 1}, "split": {"A(R11)": 1/3, "B(R13)": 1/3, "C(R15)": 1/3}}
for name, w in cases.items():
    g.solve(q7s, [(sh[k], I * f) for k, f in w.items()])
    vc = g.via_currents(); top = sorted(vc.items(), key=lambda t: -t[1])[:6]
    near = [(k, a) for k, a in vc.items() if g.VIAS[k][0] < 16 and g.VIAS[k][1] > 67]
    jd = g.layer_density(0); jmax = np.nanmax(jd)
    jj, ii = np.unravel_index(np.nanargmax(jd), jd.shape)
    print("  %-6s 30A: max via %.2fA at (%.2f,%.2f); Q7-source vias: %s; sum=%.1fA; F.Cu max %.1f A/mm at (%.1f,%.1f)" % (
        name, top[0][1], g.VIAS[top[0][0]][0], g.VIAS[top[0][0]][1], " ".join("%.1f" % a for _, a in sorted(near)), sum(a for _, a in near),
        jmax, g.X0 + ii * g.S, g.Y0 + jj * g.S))
    if name == "all A":
        for k, a in top: print("      via (%.2f,%.2f) %.2fA" % (g.VIAS[k][0], g.VIAS[k][1], a))
# BATT- island
g.build("Net-(J1-Pin_2)")
q7d = g.pad("Q7", "5"); j1 = np.concatenate([g.pad("J1", "2", l) for l in range(4)])
g.solve(q7d, [(j1, I)])
vc = g.via_currents(); top = sorted(vc.items(), key=lambda t: -t[1])[:5]
print("== BATT-: XT60- -> Q7 drain R = %.3f mOhm; max via %.2fA at (%.2f,%.2f); vias carrying >1A: %d of %d" % (
    g.vavg(j1) / I * 1e3, top[0][1], g.VIAS[top[0][0]][0], g.VIAS[top[0][0]][1], sum(1 for a in vc.values() if a > 1), len(vc)))
jd = g.layer_density(0); print("   F.Cu max density %.1f A/mm" % np.nanmax(jd))
