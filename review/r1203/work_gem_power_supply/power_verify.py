import math

print("==========================================================")
print("1. XT60 Hot-plug Inrush + SMBJ30A Clamp + Q7 Body Diode")
print("==========================================================")
C_bus = 3*82e-6 + 10e-6 + 4*2.2e-6 + 6*1e-6 # 246 + 10 + 8.8 + 6 = 270.8 uF (approx 260 uF with DC bias)
C_eff = 260e-6
ESR_bus = 0.022 / 3 # 7.33 mOhm (dominated by 3x hybrid elec)
# SMBJ30A: VBR_min=33.3V, VC=48.4V @ 12.4A -> Rdyn = (48.4-33.3)/12.4 = 1.22 ohm (or from 35V -> 1.08 ohm)
VBR_tvs = 33.3
R_tvs = (48.4 - 33.3) / 12.4

def sim_inrush(L, Rb, V0=25.2, use_tvs=True):
    dt = 10e-9
    T = 400e-6
    i = 0.0
    vc = 0.0
    vgs = 0.0
    Ciss = 3600e-12
    Rgate = 100e3
    ip = 0.0; tp = 0.0; vp = 0.0; i2t = 0.0
    e_q7 = 0.0; p_q7_pk = 0.0
    i_tvs_pk = 0.0; e_tvs = 0.0
    t = 0.0
    while t < T:
        # Q7 voltage drop: parallel of body diode (Vsd=0.8+0.002*i) and channel if vgs > 1.6V
        if i > 0:
            if vgs < 1.6:
                v_q7 = 0.8 + 0.002 * i
            elif vgs < 4.5:
                rds = 0.0024 * (4.5 - 1.6) / max(0.1, (vgs - 1.6))
                v_ch = rds * i
                v_bd = 0.8 + 0.002 * i
                v_q7 = min(v_ch, v_bd)
            else:
                v_q7 = 0.0024 * i
        else:
            v_q7 = 0.0024 * i if vgs >= 4.5 else 0.0 # reverse current blocked if off, or flows if on

        # VBUS node
        vbus = vc + ESR_bus * i
        i_tvs = 0.0
        if use_tvs and vbus > VBR_tvs:
            i_tvs = (vbus - VBR_tvs) / R_tvs
            # simple clamp adjustment on vbus
            vbus = VBR_tvs + i_tvs * R_tvs

        i_cap = i - i_tvs
        vbus = vc + ESR_bus * i_cap
        if use_tvs and vbus > VBR_tvs:
            # solve vc + ESR*(i - i_tvs) = VBR + R_tvs*i_tvs
            i_tvs = (vc + ESR_bus * i - VBR_tvs) / (R_tvs + ESR_bus)
            i_cap = i - i_tvs
            vbus = VBR_tvs + R_tvs * i_tvs

        di = (V0 - Rb * i - v_q7 - vbus) / L
        i += di * dt
        if i < 0 and vgs < 1.6:
            i = 0.0
        vc += (i_cap / C_eff) * dt

        # Q7 gate charging through R40=100k from VBUS, clamped by D10=12V
        if vbus > vgs:
            dvgs = ((vbus - vgs) / Rgate) / Ciss * dt
            vgs = min(12.0, vgs + dvgs)

        p_q7 = abs(v_q7 * i)
        e_q7 += p_q7 * dt
        if p_q7 > p_q7_pk: p_q7_pk = p_q7
        if i > ip: ip = i; tp = t
        if vbus > vp: vp = vbus
        if i_tvs > i_tvs_pk: i_tvs_pk = i_tvs
        if i_tvs > 0: e_tvs += vbus * i_tvs * dt
        i2t += i * i * dt
        t += dt
    return ip, tp*1e6, vp, i2t, p_q7_pk, e_q7*1e3, i_tvs_pk, e_tvs*1e3

for L in (0.2e-6, 0.5e-6, 1.0e-6):
    for Rb in (0.01, 0.03, 0.06):
        ip, tp, vp, i2t, pq7, eq7, itvs, etvs = sim_inrush(L, Rb, use_tvs=True)
        print(f"L={L*1e6:.1f}uH Rb={Rb*1e3:2.0f}mOhm: Ipk={ip:5.1f}A @{tp:4.1f}us | VBUS_pk={vp:4.1f}V | I2t={i2t:4.2f}A2s | Q7_pk={pq7:5.0f}W E_q7={eq7:5.2f}mJ | TVS_Ipk={itvs:4.1f}A E_tvs={etvs:5.2f}mJ")

print("\n==========================================================")
print("2. Regen Cutoff (Battery Disconnect) with SMBJ30A")
print("==========================================================")
def sim_regen(L_mot, I0, V0=30.0):
    dt = 50e-9
    T = 500e-6
    i = I0
    vc = V0
    vp = V0; itvs_pk = 0.0; e_tvs = 0.0
    t = 0.0
    while t < T and i > 0:
        vbus = vc + ESR_bus * i
        i_tvs = 0.0
        if vbus > VBR_tvs:
            i_tvs = (vc + ESR_bus * i - VBR_tvs) / (R_tvs + ESR_bus)
            vbus = VBR_tvs + R_tvs * i_tvs
        i_cap = i - i_tvs
        di = -vbus / L_mot # worst case: motor EMF = 0 or freewheeling inductance energy dumped into VBUS
        i += di * dt
        if i < 0: i = 0
        vc += (i_cap / C_eff) * dt
        if vbus > vp: vp = vbus
        if i_tvs > itvs_pk: itvs_pk = i_tvs
        if i_tvs > 0: e_tvs += vbus * i_tvs * dt
        t += dt
    return vp, itvs_pk, e_tvs*1e3

for L_m in (50e-6, 100e-6, 200e-6):
    for I0 in (30.0, 40.0):
        for V0 in (28.0, 30.0):
            vp, itvs, etvs = sim_regen(L_m, I0, V0)
            print(f"L={L_m*1e6:3.0f}uH I={I0:2.0f}A V0={V0:2.0f}V: VBUS_pk={vp:4.1f}V | TVS_Ipk={itvs:4.1f}A | E_tvs={etvs:5.2f}mJ")

print("\n==========================================================")
print("3. Buck Regulator (LMR16006X) Worst-case Check")
print("==========================================================")
for fsw_tag, fsw in (("min 595kHz", 595e3), ("typ 700kHz", 700e3), ("max 805kHz", 805e3)):
    for vin in (10.0, 25.2, 30.0, 48.4, 60.0):
        vo = 5.015
        D = vo / vin
        ton = D / fsw * 1e9
        dI = vo * (1 - D) / (22e-6 * 0.8 * fsw) # -20% L
        ipk_06 = 0.6 + dI / 2
        print(f"  {fsw_tag} Vin={vin:4.1f}V: D={D:.3f} tON={ton:5.0f}ns (min~80ns) | dI(-20%L)={dI:.3f}A Ipk@0.6A={ipk_06:.2f}A")

print("\n==========================================================")
print("4. RT9013 Startup Inrush through BAT54C")
print("==========================================================")
C_3v3_board = (1 + 4.7 + 1 + 1 + 1 + 8*0.1) * 1e-6 # 9.5 uF
for C_ext in (0, 4.7e-6, 10e-6):
    C_tot = C_3v3_board + C_ext
    Q = C_tot * 3.3
    # RT9013 ILIM typ ~750mA (min 500mA, max ~1000mA)
    for ilim in (0.7, 1.0):
        t_chg = Q / ilim
        i2t = ilim**2 * t_chg
        print(f"  C_3v3={C_tot*1e6:4.1f}uF Ilim={ilim:.1f}A: t_charge={t_chg*1e6:4.1f}us I2t={i2t*1e6:5.1f} uA2s (BAT54C 0.6A/10ms I2t=3600 uA2s)")

print("\n==========================================================")
print("5. 12V CAN Bus Daisy-chain Trace (0.4mm, 1oz, 25mm J8-J9)")
print("==========================================================")
# 1oz = 35um, rho_Cu(60C) = 1.72e-8 * (1 + 0.00393*40) = 1.99e-8 ohm*m
rho = 1.99e-8
A = 0.4e-3 * 35e-6
R_25mm = rho * 0.025 / A
R_41mm = rho * 0.0408 / A
for I in (0.15, 0.30, 0.50):
    print(f"  I={I:.2f}A: Vdrop(25mm J8-J9)={I*R_25mm*1e3:.1f}mV, Vdrop(41mm tot)={I*R_41mm*1e3:.1f}mV (R_25={R_25mm*1e3:.0f}mOhm)")
