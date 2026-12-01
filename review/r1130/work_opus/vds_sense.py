# Copper drops seen by the DRV8323 VDS monitors (DC, 1A scale) for each FET.
# High-side: V(VDRAIN tap = NT7 VBUS pad) - V(SHx tap = U2 SHx pin through its sense trace) = VDS + copper drops.
# Low-side:  V(SHx tap) - V(SPx tap = NTx pad on the shunt side) = VDS + copper drops.
import sys, numpy as np
sys.path.insert(0, sys.argv[1]); from dcgrid import Grid
g = Grid(sys.argv[2]); g.crop(0, 72, 18, 74)
PH = {"A": dict(hs="Q1", ls="Q2", sh="Net-(J2-Pin_1)", mp="J2", shpin="9", sp="Net-(C45-Pad2)", nt="NT1", shunt="R11"),
      "B": dict(hs="Q3", ls="Q4", sh="Net-(J3-Pin_1)", mp="J3", shpin="16", sp="Net-(C46-Pad2)", nt="NT3", shunt="R13"),
      "C": dict(hs="Q5", ls="Q6", sh="Net-(J4-Pin_1)", mp="J4", shpin="19", sp="Net-(C47-Pad2)", nt="NT5", shunt="R15")}
res = {}
# VBUS: XT60+ -> high-side drain (DC from battery) ; NT7 tap
g.build("VBUS")
xt = np.concatenate([g.pad("J1", "1", l) for l in range(4)])
nt7 = g.pad("NT7", "2")
for ph, d in PH.items():
    dr = g.pad(d["hs"], "5")
    g.solve(dr, [(xt, 1.0)])
    res[ph + "_vbus"] = (g.vavg(nt7) - g.vavg(dr)) * 1e3   # mV per A  (positive adds to sensed VDS)
    res[ph + "_xt"] = g.vavg(xt) * 1e3
# SHx: high-side source -> motor pad (HS on, current out to motor) ; LS: motor pad -> LS drain
for ph, d in PH.items():
    g.build(d["sh"])
    src = np.concatenate([g.pad(d["hs"], n) for n in ("1", "2", "3")]); mp = np.concatenate([g.pad(d["mp"], "1", l) for l in range(4)])
    tap = g.pad("U2", d["shpin"]); lsd = g.pad(d["ls"], "5")
    g.solve(mp, [(src, 1.0)])
    res[ph + "_sh_hs"] = (g.vavg(src) - g.vavg(tap)) * 1e3        # adds to HS sensed VDS
    g.solve(lsd, [(mp, 1.0)])
    res[ph + "_sh_ls"] = (g.vavg(tap) - g.vavg(lsd)) * 1e3        # adds to LS sensed VDS
    # SPx: LS source -> shunt pad 1 ; tap = NT pad on shunt side
    g.build(d["sp"])
    lss = np.concatenate([g.pad(d["ls"], n) for n in ("1", "2", "3")]); sh1 = g.pad(d["shunt"], "1"); ntp = g.pad(d["nt"], "2")
    g.solve(sh1, [(lss, 1.0)])
    res[ph + "_sp"] = (g.vavg(lss) - g.vavg(ntp)) * 1e3           # adds to LS sensed VDS
for ph in "ABC":
    hs = res[ph + "_vbus"] + res[ph + "_sh_hs"]; ls = res[ph + "_sh_ls"] + res[ph + "_sp"]
    print("%s: XT60->HS drain %.2f mOhm | HS sense extra %.2f mV/A (VBUS NT7->drain %.2f, SH src->tap %.2f) | LS sense extra %.2f mV/A (SH tap->drain %.2f, SP src->NT %.2f)" % (
        ph, res[ph + "_xt"], hs, res[ph + "_vbus"], res[ph + "_sh_hs"], ls, res[ph + "_sh_ls"], res[ph + "_sp"]))
