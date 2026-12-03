"""VDS監視しきい値と過電流保護電流、COMP+DAC保護の総合検算"""
import math

# NTMFS5C628NL (DS p.2, p.3 Fig.3, Fig.5)
rds_25_typ = 2.0e-3
rds_25_max = 2.4e-3

# Normalized RDS(on) vs TJ from Fig.5 (VGS=10V, ID=50A)
k_temp = {25: 1.00, 80: 1.28, 100: 1.40, 125: 1.58, 150: 1.78, 175: 2.00}

# VGS=6.3V (VM=10V min VGSH from DRV8323R DS Table 7.5 p.15) -> Fig.3 ~2.25mOhm vs 2.0mOhm (+12.5%)
k_vgs_10v = 1.125

# Copper resistance added to HS VDS monitor (from review/r1130/修正報告.md after NT7 move to C2+)
# A: 0.72 mOhm, B: 0.49 mOhm, C: 0.80 mOhm (at 25C, Cu tempco +0.393%/C -> at 100C x1.295)
r_cu_hs_25 = {"A": 0.72e-3, "B": 0.49e-3, "C": 0.80e-3}

# DRV8323RH VDS_LVL (R8=75k to AGND) -> 0.26V typ (DS Table 7.5 p.17 has NO min/max!)
v_vds_typ = 0.26

print("=== 1. HS VDS_OCP trip current (VVDS_OCP = 0.26V typ) ===")
print("Note: Cu tempco at T_board=85C (~x1.24) is also checked.")
for T in (25, 100, 125, 150):
    r_typ = rds_25_typ * k_temp[T]
    r_max = rds_25_max * k_temp[T]
    # Board Cu temperature roughly 25C (cold) or 85C (hot)
    k_cu = 1.0 if T == 25 else 1.0 + 0.00393 * (min(T - 30, 85) - 25)
    for ph in ("A", "B", "C"):
        rcu = r_cu_hs_25[ph] * k_cu
        i_typ = v_vds_typ / (r_typ + rcu)
        i_max = v_vds_typ / (r_max + rcu)
        i_max_10v = v_vds_typ / (r_max * k_vgs_10v + rcu)
        i_max_tol = (v_vds_typ * 0.85) / (r_max + rcu)  # assuming -15% VDS_OCP tol
        if ph == "C" or T in (25, 125, 150):
            print(f"T={T:3d}C Ph={ph}: RDS_max={r_max*1e3:.2f}m + Cu={rcu*1e3:.2f}m | Itrip(typ)={i_typ:5.1f}A  Itrip(max)={i_max:5.1f}A  @VM10V={i_max_10v:5.1f}A  @Vth-15%={i_max_tol:5.1f}A")

print("\n=== 2. LS VDS_OCP trip current (SHx to SPx, excludes 0.5mOhm shunt) ===")
# Small Cu between LS drain (SHx tap) and LS source (NTx) ~ 0.15-0.3mOhm estimate
for T in (25, 125, 150):
    r_typ = rds_25_typ * k_temp[T]
    r_max = rds_25_max * k_temp[T]
    for rcu_ls in (0.0, 0.3e-3):
        print(f"T={T:3d}C Cu={rcu_ls*1e3:.1f}m: Itrip(typ)={v_vds_typ/(r_typ+rcu_ls):5.1f}A  Itrip(max)={v_vds_typ/(r_max+rcu_ls):5.1f}A")

print("\n=== 3. CSA + COMP + DAC relationship ===")
vref = 3.3
gain_nom, gain_min, gain_max = 40.0, 38.8, 41.2
r_shunt = 0.5e-3
sens_nom = gain_nom * r_shunt  # 20 mV/A
v_off_max = 4e-3  # +/-4 mV input referred -> +/-160 mV output referred -> +/-8A!
print(f"CSA sensitivity: {sens_nom*1e3:.2f} mV/A (gain tol +/-3%: {gain_min*r_shunt*1e3:.2f}..{gain_max*r_shunt*1e3:.2f} mV/A)")
print(f"CSA offset: +/-4mV input = +/-{v_off_max*gain_nom*1e3:.0f}mV output = +/-{v_off_max/r_shunt:.1f}A (before calibration)")
print(f"CSA linear range: 0.25..3.05V -> +/-{(1.65-0.25)/sens_nom:.1f}A")
for i_set in (40, 45, 50, 55, 60):
    v_out = 1.65 - sens_nom * i_set
    # With STM32G474 ES0430 2.9.1 COMP offset (-20..+3mV = -1.0A..+0.15A) and 1% shunt + 3% CSA gain + 2.5% C-phase layout
    i_min_err = (1.65 - v_out - 0.020) / (gain_max * r_shunt * 1.035)
    i_max_err = (1.65 - v_out + 0.003) / (gain_min * r_shunt * 0.965)
    print(f"COMP target {i_set}A (Vdac={v_out:.3f}V): actual trip range (calibrated zero, incl. gain/shunt/COMP err) = {i_min_err:.1f}..{i_max_err:.1f}A")
