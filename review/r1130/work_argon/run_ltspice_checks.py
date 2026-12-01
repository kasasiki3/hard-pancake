import subprocess
import os
import re
import math

ltspice_exe = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
work_dir = os.path.abspath("review/r1130/work_argon")

# -------------------------------------------------------------------------
# Simulation 1: CAN 12V / 24V Hot-Plug LC Ringing at U10 (L78M05) Input
# -------------------------------------------------------------------------
# J8/J9 pin 4-5 -> Net-(U10-IN) -> C43 (1uF 50V 0603 X5R, effective C ~ 0.5uF at 12-24V bias, ESR ~ 20mOhm)
# Cable inductance L_cable = 1uH (typical 1.5m UTP pair) and 2uH (3m UTP pair), R_cable = 0.1 ohm
cir1 = """* CAN Bus Power Hot-Plug Transient
.param Lcab=1u Rcab=0.1 Cmlcc=0.5u
Vbus N_src 0 PULSE(0 {Vsup} 1u 50n 50n 1m 2m)
L1 N_src N_cab {Lcab}
R1 N_cab N_in {Rcab}
C43 N_in 0 {Cmlcc} Rser=0.02
* L78M05 input equivalent (quiescent + load current ~50mA above 7V)
B_u10 N_in 0 I=if(V(N_in)>7, 0.05, max(0, V(N_in)*0.001))
.step param Vsup LIST 12 16 24
.step param Lcab LIST 0.5u 1u 2u
.tran 0 100u 0 20n
.meas TRAN V_peak MAX V(N_in)
.meas TRAN I_peak MAX I(L1)
.end
"""

cir1_path = os.path.join(work_dir, "sim_can_hotplug.cir")
with open(cir1_path, "w", encoding="ascii") as f:
    f.write(cir1)

subprocess.run([ltspice_exe, "-b", cir1_path], check=True)
with open(os.path.join(work_dir, "sim_can_hotplug.log"), "r", encoding="utf-8", errors="ignore") as f:
    print("=== Simulation 1: CAN Hot-Plug Log ===")
    print(f.read())

# -------------------------------------------------------------------------
# Simulation 2: Q7 (NTMFS5C628NL) Reverse Polarity FET Inrush & Turn-on Delay
# -------------------------------------------------------------------------
# VBUS = 24V and 30V hot-plugged via XT60 (L_wire = 0.5uH, R_wire = 10mOhm)
# Bulk caps: C1..C3 = 3 x 100uF hybrid (ESR = 20mOhm each -> 300uF, ESR=6.7mOhm) + MLCCs (~20uF, ESR=2mOhm)
# Q7: Drain at J1_2 (battery negative = 0V ref), Source at GND (board ground)
# R40 = 100k from VBUS to Q7_G, D10 = BZT52C12 (12V Zener, Cj=200pF) from Q7_G to GND
cir2 = """* Q7 Low-Side Reverse Protection FET Hot-Plug Inrush
.param Vbat=30
V1 N_batp 0 PULSE(0 {Vbat} 1u 100n 100n 5m 10m)
L_wire N_batp VBUS 0.5u Rser=0.015

* Board bulk capacitance between VBUS and GND_BRD
C_bulk VBUS GND_BRD 300u Rser=0.007
C_mlcc VBUS GND_BRD 20u Rser=0.002

* R40 (100k) and D10 (BZT52C12) gate drive for Q7
R40 VBUS Q7_G 100k
D10 GND_BRD Q7_G BZT52C12

* Q7 (NTMFS5C628NL behavioural + body diode + Ciss/Crss/Coss)
* Drain = 0 (Battery negative J1.2), Source = GND_BRD, Gate = Q7_G
C_gs Q7_G GND_BRD 3.6n
C_gd Q7_G 0 0.15n
C_ds 0 GND_BRD 1.2n
* Body diode: Anode = Source (GND_BRD), Cathode = Drain (0)
D_body GND_BRD 0 D_Q7
* Channel current (Vth = 2.2V, Kp = 200, Rdson = 1.5mOhm)
B_ch 0 GND_BRD I=if(V(Q7_G,GND_BRD)>2.2, (0 - V(GND_BRD))/0.0015 * tanh(max(0, V(Q7_G,GND_BRD)-2.2)*2), 0)

.model BZT52C12 D(Is=1n Rs=2 Bv=12.0 Ibv=5m Cjo=200p)
.model D_Q7 D(Is=10n Rs=0.002 N=1.1)

.step param Vbat LIST 22.2 30
.tran 0 2m 0 100n
.meas TRAN I_inrush_pk MAX I(L_wire)
.meas TRAN I_body_pk MAX I(D_body)
.meas TRAN V_gnd_drop_pk MAX V(GND_BRD)
.meas TRAN t_vgs_th WHEN V(Q7_G,GND_BRD)=2.2
.meas TRAN t_vgs_4v5 WHEN V(Q7_G,GND_BRD)=4.5
.meas TRAN E_body INTEG (V(GND_BRD)*I(D_body)) FROM 0 TO 2m
.meas TRAN E_ch INTEG (V(GND_BRD)*(-I(B_ch))) FROM 0 TO 2m
.end
"""

cir2_path = os.path.join(work_dir, "sim_q7_inrush.cir")
with open(cir2_path, "w", encoding="ascii") as f:
    f.write(cir2)

subprocess.run([ltspice_exe, "-b", cir2_path], check=True)
with open(os.path.join(work_dir, "sim_q7_inrush.log"), "r", encoding="utf-8", errors="ignore") as f:
    print("=== Simulation 2: Q7 Inrush Log ===")
    print(f.read())
