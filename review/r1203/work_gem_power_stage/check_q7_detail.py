"""Extract exact Q7 gate rise time and check VM=10V / 25.2V / 30V VGS range & D10 Zener current."""
import glob, os, re

for fn in sorted(glob.glob("review/r1203/work_gem_power_stage/q7/normal_*.log")):
    raw = open(fn, "rb").read()
    t = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?(?: AT |=)\s*([-\d.e+]+)\s*$", t)}
    t3 = (m.get("t_vgs3", float("nan")) - 100e-6) * 1e6
    t10 = (m.get("t_vgs10", float("nan")) - 100e-6) * 1e6
    print(f"{os.path.basename(fn):22s}: t(Vgs=3V)={t3:6.1f}us  t(Vgs=10V)={t10:6.1f}us  Vgs_pk={m.get('vgs_pk',0):.2f}V  Vbus_pk={m.get('vbus_pk',0):.2f}V  Id_pk={m.get('id_pk',0):.1f}A  E_q7={m.get('e_q7',0)*1e3:.2f}mJ")

print("\n=== Analytical Q7 VGS and D10 (BZT52C12) static check ===")
# BZT52C12: Vz = 11.4..12.7V @ Iz=5mA (knee current is lower; at 0.13mA Vz is ~11.0-11.8V)
for vb in (10.0, 12.0, 14.8, 25.2, 30.0, 48.4):
    if vb <= 11.4:
        vgs = vb
        iz = 0.0
    else:
        vgs = 12.0  # nominal clamp
        iz = (vb - vgs) / 100e3
    p_r40 = ((vb - vgs)**2) / 100e3
    p_d10 = vgs * iz
    print(f"VBUS={vb:4.1f}V -> Vgs~{vgs:4.1f}V, Iz={iz*1e6:5.1f}uA, P_R40={p_r40*1e3:5.2f}mW, P_D10={p_d10*1e3:5.2f}mW")
