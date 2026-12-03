import math, numpy as np

print("=== 1. INPUT CAPACITOR RIPPLE CURRENT (KOLAR FORMULA & 735) ===")
# 3-phase SVPWM / SPWM DC-link RMS ripple current:
# Kolar & Round (2006): I_cap_rms = I_ph_rms * sqrt( 2*sqrt(3)/pi * M_kolar * (1/4 + cos^2(phi)) - 9/16 * M_kolar^2 * cos^2(phi) )
# where M_kolar = V_ph_peak / (V_dc / 2), max linear SVPWM is M_kolar = 2/sqrt(3) = 1.1547 (m = V_ph_peak / (V_dc/sqrt(3)) = 1.0)
def kolar_ratio_to_ipk(m, cosphi):
    """Returns I_cap_rms / I_ph_pk for linear SVPWM modulation index m in [0, 1]."""
    M = m * (2.0 / math.sqrt(3.0))
    val = (2.0 * math.sqrt(3.0) / math.pi) * M * (0.25 + cosphi**2) - (9.0 / 16.0) * (M**2) * (cosphi**2)
    return (1.0 / math.sqrt(2.0)) * math.sqrt(max(0.0, val))

# Find worst-case m for cosphi=1.0 and cosphi=0.8 and cosphi=0.0
for cosphi in (1.0, 0.85, 0.5, 0.0):
    ms = np.linspace(0, 1.0, 1001)
    rs = [kolar_ratio_to_ipk(m, cosphi) for m in ms]
    im = int(np.argmax(rs))
    print(f"  BLDC cos(phi)={cosphi:.2f}: worst m={ms[im]:.3f} -> I_cap/I_pk={rs[im]:.4f} (I_cap/I_rms={rs[im]*math.sqrt(2):.4f}), at m=1.0: {kolar_ratio_to_ipk(1.0, cosphi):.4f}")
print(f"  BLDC stall (m=0.07, cos(phi)=1.0): I_cap/I_pk={kolar_ratio_to_ipk(0.07, 1.0):.4f}")
# Also check exact 3-phase DC stall (A=+I, B=C=-I/2, D_A=0.5+d, D_B=D_C=0.5-d):
# Actually at stall, if SVPWM zero-centered, D_A ≈ 0.5 + V_A/V_dc, D_B=D_C ≈ 0.5 - V_A/(2*V_dc).
# During the time A is ON and B,C are OFF (width = D_A - D_B = 1.5*V_A/V_dc), I_dc = +I_A. Otherwise I_dc = 0!
# So I_dc_avg = I_A * deltaD, I_dc_rms = I_A * sqrt(deltaD), I_cap_rms = I_A * sqrt(deltaD * (1 - deltaD)).
# For 5010 (R_ph = 0.04 Ohm, I=15A): V_A - V_B = 1.5*15*0.04 = 0.9V -> deltaD = 0.9/25.2 = 0.036 -> sqrt(0.036*0.964) = 0.186!
# For higher R_ph (0.1 Ohm, I=15A): V_AB = 2.25V -> deltaD = 0.089 -> sqrt(0.089*0.911) = 0.285!
print("  BLDC stall exact (deltaD = 1.5*I*Rph/Vbus): deltaD=0.05 -> 0.218*I, deltaD=0.07 -> 0.255*I")

print("\n=== 2. CAPACITOR IMPEDANCE & SHARING AT 20kHz / 40kHz ===")
# 3x HHXF630ARA820MJA0G: 82uF, ESR=22mOhm max (typ ~15mOhm)
# Ceramics on VBUS: 6x 1uF 100V X7R 0805 + 4x 2.2uF 100V X7R 1210 = 14.8uF nominal (~10uF at 25.2V DC bias)
for f in (20e3, 40e3, 60e3):
    w = 2 * math.pi * f
    Z_el1 = complex(0.022, -1.0 / (w * 82e-6))
    Z_el3 = Z_el1 / 3.0
    Z_cer = complex(0.003, -1.0 / (w * 10e-6))  # ~10uF effective
    Z_bat = complex(0.030, w * 1.0e-6)         # 1uH + 30mOhm battery cable
    Y_tot = 1/Z_el3 + 1/Z_cer + 1/Z_bat
    share_el = abs((1/Z_el3) / Y_tot)
    share_cer = abs((1/Z_cer) / Y_tot)
    share_bat = abs((1/Z_bat) / Y_tot)
    print(f"  f={f/1e3:2.0f}kHz: |Z_el1|={abs(Z_el1)*1e3:.1f}mOhm, |Z_el3|={abs(Z_el3)*1e3:.1f}mOhm, |Z_cer|={abs(Z_cer)*1e3:.1f}mOhm, |Z_bat|={abs(Z_bat)*1e3:.1f}mOhm")
    print(f"    Current share: 3xElec={share_el*100:.1f}%, Ceramics={share_cer*100:.1f}%, Battery/Q7={share_bat*100:.1f}%")
    # Imbalance between C3 (close, +0mOhm) and C1 (far, +1.5mOhm + 10nH)
    Z_c3 = Z_el1
    Z_c1 = Z_el1 + complex(0.0015, w * 10e-9)
    print(f"    C3 vs C1 imbalance at {f/1e3:.0f}kHz: |Z_c1|/|Z_c3| = {abs(Z_c1)/abs(Z_c3):.3f}")

print("\n=== 3. NON-FET COMPONENT POWER & THERMAL MARGINS (Ta=40C) ===")
# Snubbers R31..R36: 2.2 Ohm 1206 0.25W, C51..C56 = 2.2nF
for f in (20e3, 40e3):
    for V in (25.2, 30.0):
        P = 2.2e-9 * V**2 * f
        print(f"  Snubber R31..R36 (2.2nF, {V}V, {f/1e3:.0f}kHz): {P*1e3:.1f} mW/each (1206 0.25W derated @110C PCB = {250*(155-110)/85:.0f} mW)")

# Gate resistors R44..R49: 4.7 Ohm 0603 0.1W
Qg = 52e-9
for f in (20e3, 40e3):
    P = (0.06 * 4.7 * Qg + 0.12 * 4.7 * Qg) * f
    print(f"  Gate R44..R49 (4.7 Ohm, {f/1e3:.0f}kHz): {P*1e3:.2f} mW/each")

# Shunts R11, R13, R15: RLM25FEGMR50M 0.5mOhm 3W@70C -> 0W@170C
for I, D, desc in [(15, 1.0, "735 15A cont"), (20, 1.0, "735 20A cont"), (30, 1.0, "735 30A peak"), (40, 1.0, "735 40A peak")]:
    P = I**2 * 0.5e-3 * D
    print(f"  Shunt ({desc}): {P:.2f} W (allowable @120C={3*(170-120)/100:.2f} W, 5s overload=15W)")

# DRV8323RHRGZR (U2): RthJA=26.6 C/W
for f, ibuck, ivm, desc in [(20e3, 0.10, 0.0105, "typ 20kHz 100mA"), (20e3, 0.30, 0.014, "high 20kHz 300mA"), (40e3, 0.60, 0.014, "max 40kHz 600mA")]:
    ig = 3 * Qg * f  # high-side = ig, low-side = ig
    p_q = 25.2 * ivm
    p_drv = 25.2 * (2 * ig + ig)  # conservative: doubler 2*ig + VGLS ig
    p_buck = (5.0 * ibuck) * (1/0.83 - 1)
    ptot = p_q + p_drv + p_buck
    print(f"  DRV8323RH ({desc}): P={ptot:.2f}W (q={p_q:.2f}, drv={p_drv:.2f}, buck={p_buck:.2f}) -> dT={ptot*26.6:.1f}K, Tj@40C={40+ptot*26.6:.0f}C")

# RT9013-33GB (U1, RthJA=250 C/W, Tj_max=125C op / 150C abs) & BAT54C (D2, IF_max=200mA)
for i33 in (0.08, 0.12, 0.15, 0.20):
    vf = 0.50
    p_d2 = vf * i33
    p_u1 = (5.0 - vf - 3.3) * i33
    print(f"  3.3V load {i33*1e3:3.0f}mA: BAT54C P={p_d2*1e3:4.0f}mW (dT~{p_d2*350:.0f}K) | RT9013 P={p_u1*1e3:3.0f}mW (dT={p_u1*250:.0f}K -> Tj@40C={40+p_u1*250:.0f}C, @60C_pcb={60+p_u1*250:.0f}C)")

# L78M05 (U10, DPAK, RthJA=100 C/W min pad / ~45 C/W on 4L pour) & ISO1044 (U6, RthJA=119.5 C/W)
for vin, icc2, desc in [(12.0, 0.030, "12V avg 30mA"), (12.0, 0.070, "12V dom max 70mA"), (14.4, 0.070, "14.4V dom max 70mA")]:
    p_u10 = (vin - 5.0) * (icc2 + 0.006)
    p_u6 = 5.0 * icc2 - (0.067 if icc2 > 0.05 else 0.030)
    print(f"  CAN ISO ({desc}): L78M05 P={p_u10:.2f}W (dT={p_u10*100:.0f}K@100C/W, {p_u10*45:.0f}K@45C/W) | ISO1044 P={p_u6:.2f}W (dT={p_u6*119.5:.0f}K)")

# XT60PW-M (J1): RC=45A, MC=60A, CR=0.5mOhm/pin, Tmax=120C
for ib in (15, 20, 30, 40):
    print(f"  XT60PW-M (Ibat={ib}A): contact loss (2 pins) = {ib**2 * 1.0e-3:.2f} W (rated 45A cont / 60A peak, Tmax=120C)")

print("\n=== 4. VIA CURRENT & RESISTANCE CHECK (0.3mm drill, 20um plating, 1.6mm board) ===")
# Single via resistance (full 1.6mm): L / (sigma * pi * d * t)
r_via_20 = 1.6e-3 / (5.8e7 * math.pi * 0.3e-3 * 20e-6)
r_via_110 = r_via_20 * (1 + 0.00393 * 90)
print(f"  Single 0.3mm via (20um Cu, 1.6mm): R(20C)={r_via_20*1e3:.2f} mOhm, R(110C)={r_via_110*1e3:.2f} mOhm")
print(f"  Single 0.3mm via cross-section: {math.pi*0.3*0.02:.4f} mm^2 (equivalent to 0.54mm wide 1oz trace -> IPC-2152 ~1.2-1.5A @ +10C, ~2.5A @ +30C)")
