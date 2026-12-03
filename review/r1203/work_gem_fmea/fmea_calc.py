import math

print("=== 1. Motor Short Circuit during tOCP_DEG = 4us (VBUS=25.2V) ===")
Vbus = 25.2
t_deg = 4e-6
R_fet_25 = 2.4e-3
R_fet_125 = 2.4e-3 * 1.55
# Phase-to-phase: 2 FETs + 1 shunt (0.5m) + PCB (~2m) + wire
# Phase-to-GND (HS ON): 1 FET + PCB (~1.5m) + wire
for mode, n_fet, r_pcb in [("Phase-Phase", 2, 3e-3), ("Phase-GND (HS)", 1, 2e-3)]:
    print(f"\n[{mode}]")
    for L_uH, R_wire in [(0.05, 0.005), (0.1, 0.010), (0.2, 0.015), (0.5, 0.025), (1.0, 0.050)]:
        L = L_uH * 1e-6
        R_tot = n_fet * R_fet_25 + r_pcb + R_wire
        tau = L / R_tot
        # I(t) = (Vbus/R_tot) * (1 - exp(-t/tau)), capped at rough IDsat ~ 600A
        I_4us = (Vbus / R_tot) * (1 - math.exp(-t_deg / tau))
        I_cap = min(I_4us, 600.0)
        # If I_4us > 600A, FET saturates early and takes full Vbus!
        if I_4us > 600.0:
            t_sat = -tau * math.log(1 - 600.0 * R_tot / Vbus)
            t_in_sat = t_deg - t_sat
            E_fet = (Vbus / n_fet) * 600.0 * t_in_sat
            note = f"SATURATES at {t_sat*1e6:.2f}us -> P_fet={(Vbus/n_fet)*600/1e3:.1f}kW, E_fet={E_fet*1e3:.1f}mJ (EXCEEDS SOA!)"
        else:
            # Linear region: E_fet ~ integral(I^2 * Rfet dt)
            # Approx I(t) linear for rough E
            E_fet = (I_4us**2 / 3.0) * R_fet_25 * t_deg
            E_ind = 0.5 * L * I_4us**2
            note = f"Linear region, E_fet={E_fet*1e3:.2f}mJ, E_L={E_ind*1e3:.1f}mJ"
        print(f"  L={L_uH:4.2f}uH, Rw={R_wire*1e3:2.0f}mR: I(4us)={I_4us:6.1f}A -> {note}")

print("\n=== 2. Regen / Battery Disconnect (Current C_bus = 3x82uF = 246uF) ===")
# C_bus: 246uF nominal (+10uF ceramic = 256uF), -20% elec = 197uF (+10uF ceramic = 207uF)
# VBUS_SENSE: R1=100k, R2=5.6k, C6=1nF -> R_th = 5.303k, tau = 5.30us
# COMP3 trip at VBUS=30V (V_sense = 30 * 5.6/105.6 = 1.5909V)
# During ramp dV/dt, RC lag = dV/dt * tau (steady state ramp lag) -> VBUS overshoots 30V by dV/dt * tau
tau_sense = (100e3 * 5.6e3 / (100e3 + 5.6e3)) * 1e-9
t_comp_brk = 0.2e-6 # COMP3 + TIM1_BKIN + DRV turnoff ~ 0.2-0.5us
V_tvs_br = 35.0
R_tvs = 1.08 # SMBJ30A: VBR~35V, VC=48.4V @ 12.4A -> R_dyn ~ (48.4-35)/12.4 = 1.08 ohm

for label, Cbus in [("C_bus min (-20%, 207uF)", 207e-6), ("C_bus nom (256uF)", 256e-6)]:
    print(f"\n[{label}]")
    for I_reg in [10, 20, 30, 40]:
        dvdt = I_reg / Cbus # V/s
        t_to_30 = (30.0 - 25.2) / dvdt
        # Exact RC ramp response: V_cap(t) = V0 + dvdt * (t - tau*(1 - exp(-t/tau)))
        # Approximate overshoot at trip:
        V_trip = 30.0 + dvdt * (tau_sense + t_comp_brk)
        # After all-OFF, motor inductance L dumps 0.5*L*I^2 into Cbus + TVS
        res_str = []
        for L_uH in [50, 100, 200, 400]:
            L = L_uH * 1e-6
            # Simulate numerically with dt=0.1us
            v = V_trip
            i = float(I_reg)
            e_tvs = 0.0
            dt = 0.1e-6
            v_max = v
            for _ in range(5000):
                if i <= 0:
                    break
                i_tvs = max(0.0, (v - V_tvs_br) / R_tvs)
                e_tvs += v * i_tvs * dt
                v += ((i - i_tvs) / Cbus) * dt
                # Motor phase decelerates against Vbus (approx di/dt = -v / L, ignoring BEMF<Vbus)
                # Conservative: BEMF = 25.2V opposes? No, in regen BEMF drives current INTO Vbus!
                # Wait: when all FETs OFF, body diode conducts only if BEMF + L*di/dt > Vbus.
                # Worst case (just before OFF, L has energy 0.5*L*I^2, and BEMF <= 25.2V):
                # L*di/dt = BEMF - Vbus => di/dt = -(Vbus - BEMF)/L!
                di = -max(0.1, (v - 25.2)) / L * dt
                i += di
                if v > v_max:
                    v_max = v
            res_str.append(f"L={L_uH}uH:Vpk={v_max:.1f}V(Etvs={e_tvs*1e3:.0f}mJ)")
        print(f"  I={I_reg:2d}A: dV/dt={dvdt*1e-6:.3f}V/us, t30={t_to_30*1e6:4.1f}us, Vtrip={V_trip:.1f}V | " + ", ".join(res_str))

print("\n=== 3. Gate Resistor 4.7R impact on VGS Handshaking + 100ns tDEAD ===")
# IDRIVE sink = 120mA (R7=75k), R_gate = 4.7 ohm
V_drop = 0.120 * 4.7
# Qgs = 12nC, Qg(th) = 6nC, Vth(125C) = 1.2V - 0.005*100 = 0.7V
# Charge removed in tDEAD=100ns at 120mA = 12nC
print(f"  V_drop across 4.7R at 120mA = {V_drop:.3f}V")
print(f"  Charge removed in tDEAD=100ns at 120mA = {0.120*100e-9*1e9:.1f} nC (vs Qg(th)=6.0nC, Qgs=12nC)")
