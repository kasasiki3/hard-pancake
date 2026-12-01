import math

print("=================================================================")
print("1. HSE Crystal (Y1: Yangxing X322516MLB4SI, LCSC C13738, 16MHz)")
print("=================================================================")
# From jlc_api_cache/C13738.json & STM32G431 datasheet Table 42 (p.104)
# Y1 specs: f = 16 MHz, CL_spec = 12 pF (or 9/12/20pF, let's check C13738.json), ESR (Rm) <= 50 ohm, C0 <= 3~5 pF
import json
with open('review/r1130/work_argon/jlc_api_cache/C13738.json', 'r', encoding='utf-8') as f:
    c13738 = json.load(f)
print("C13738 describe:", c13738['data'].get('describe'))

# External load caps: C35 = 10 pF, C36 = 10 pF
CL1 = 10.0 # pF
CL2 = 10.0 # pF
# STM32G431 pin capacitance CIO = 5 pF typ (Table 55 p.115), PCB trace capacitance ~1-2 pF per trace
# Total stray capacitance Cs per pin = ~5 pF (pin) + 1.5 pF (trace) -> combined series Cs = (6.5 * 6.5)/(13) + C0_pkg ≈ 3.25 + 1.5 ≈ 4.5 to 5 pF
for Cs in [3.0, 4.0, 5.0]:
    CL_actual = (CL1 * CL2) / (CL1 + CL2) + Cs
    print(f"  Stray Cs={Cs:.1f}pF -> Actual CL = {CL_actual:.2f} pF (Target CL=12pF -> offset = {CL_actual-12.0:+.2f}pF)")

# Frequency pulling: df/f ≈ - C1 / (2 * (C0 + CL)) * (dCL / (C0 + CL))
# With C1 ~ 25 fF, C0 ~ 3 pF, CL_spec = 12 pF:
C1_mot = 25e-15
for Cs in [3.0, 4.0, 5.0]:
    CL_act = 5.0 + Cs
    pull_ppm = (C1_mot / (2 * (12e-12 + 3e-12)) - C1_mot / (2 * (CL_act*1e-12 + 3e-12))) * 1e6
    print(f"  Stray Cs={Cs:.1f}pF (CL={CL_act:.1f}pF) -> Frequency pull vs 12pF = {pull_ppm:+.1f} ppm")

# Critical transconductance gm_crit:
# gm_crit = 4 * ESR * (2 * pi * f)^2 * (C0 + CL)^2
f = 16e6
for esr in [40.0, 50.0, 80.0]:
    for c0 in [3.0e-12, 5.0e-12]:
        cl = 10.0e-12
        gm_crit = 4 * esr * (2 * math.pi * f)**2 * (c0 + cl)**2 * 1000 # in mA/V
        # Table 42: Gm_crit_max = 1.5 mA/V (means crystal gm_crit must be < 1.5 mA/V, guarantees gain margin > 5)
        margin = (5 * 1.5) / gm_crit
        print(f"  ESR={esr:.0f}ohm, C0={c0*1e12:.0f}pF, CL=10pF -> gm_crit = {gm_crit:.4f} mA/V (STM32 max allowed gm_crit = 1.5 mA/V, Gain Margin = {margin:.1f}x)")

print("\n=================================================================")
print("2. ADC & COMP Current/Voltage Sensing Error & Timing Budget")
print("=================================================================")
# Shunt: R_shunt = 0.5 mOhm ±1% (RLM25FEGMR50M, TCR = ±50 ppm/°C)
# DRV8323R CSA:
#   Gain = 40 V/V (GAIN connected to DVDD, Table 7.5 p.16: min 38.8, typ 40, max 41.2 V/V -> ±3.0%)
#   VOFF = ±4 mV input offset (with CAL=3.3V execution, p.17)
#   VDRIFT = 10 uV/°C input offset drift
#   tSET (±1% settling, VO_STEP=0.5V, G=40) = 1200 ns (p.16)
#   VBIAS = VREF/2 (H/W device, p.17)
#   VLINEAR = 0.25 V to VREF - 0.25 V (i.e. 0.25 V to 3.05 V at VREF=3.3V -> ±1.40 V around 1.65V -> ±70 A!)
# External RC filter: R4/R5/R6 = 100 ohm, C7/C8/C9 = 1 nF -> tau = 100 ns, fc = 1.59 MHz
# STM32G431 ADC (Table 62, 63, 68):
#   PA1 = ADC12_IN2 (Fast channel: IN1..IN5)
#   PA7 = ADC2_IN4 (Fast channel: IN1..IN5)
#   PB0 = ADC1_IN15 (Slow channel: >IN5!) -> NOTE THIS! PB0 is a SLOW CHANNEL!
print("ADC Channel Speed Classification (Table 63 Note 3 & 4, p.126):")
print("  PA0 (VBUS_SENSE) = ADC12_IN1  -> Fast channel (IN1..IN5)")
print("  PA1 (ISENSE_A)   = ADC12_IN2  -> Fast channel (IN1..IN5)")
print("  PA7 (ISENSE_B)   = ADC2_IN4   -> Fast channel (IN1..IN5)")
print("  PB0 (ISENSE_C)   = ADC1_IN15  -> SLOW CHANNEL (not in IN1..IN5!)")
print("  PA2 (NTC_A)      = ADC1_IN3   -> Fast channel (IN1..IN5), Source R = 10k || 10k = 5k (at 25C)")
print("  PA3 (NTC_B)      = ADC1_IN4   -> Fast channel (IN1..IN5), Source R = 5k (at 25C)")
print("  PB11 (NTC_SENSE) = ADC12_IN14 -> SLOW CHANNEL, Source R = 5k (at 25C)")

# Check maximum RAIN vs sampling cycles at fADC = 60 MHz (or 42.5 MHz = 170MHz/4)
# For ISENSE_C (PB0, Slow channel, RAIN = 100 ohm + CSA Rout):
# Table 63: For 12-bit Slow channel:
#   2.5 cycles (41.67ns @60MHz): N/A (not allowed for slow channel!)
#   6.5 cycles (108.33ns @60MHz): RAIN max = 100 ohm!
#   12.5 cycles (208.33ns @60MHz): RAIN max = 470 ohm!
print("\n[IMPORTANT] PB0 (ISENSE_C = ADC1_IN15) is a Slow Channel:")
print("  In Table 63 (p.125), 2.5 sampling cycles is N/A for Slow channels!")
print("  At 6.5 cycles (@60MHz = 108ns), RAIN_max for Slow channel is exactly 100 ohm (R6=100 ohm + DRV8323 SOA output impedance slightly exceeds 100 ohm; though C9=1nF=200*CADC provides charge reservoir, 6.5 or 12.5 cycles is required on ADC1/ADC2 synchronized injected conversions).")
print("  For PB11 (NTC_SENSE = ADC12_IN14, Slow channel), at -40°C NTC=195k -> R_source = 10k||195k = 9.5k -> Table 63 requires >= 247.5 cycles (RAIN_max = 10k for slow channel)!")

# Check COMP1/2/4 overcurrent trip accuracy at 65A (or 60A):
# At I = +65 A: V_shunt = 65 * 0.5m = 32.5 mV
# Ideal V_SOx = 1.65 V + 32.5mV * 40 = 1.65 + 1.30 = 2.95 V
# Errors on V_SOx at 65A (after software zero-current offset calibration at startup, or hardware):
# Wait: COMP threshold is set by DAC or VREFINT. If startup software calibrates zero-current offset with ADC and sets DAC threshold relative to measured V_zero, VOFF (±4mV*40 = ±160mV = ±8A) is cancelled!
# What if VOFF is NOT cancelled in DAC threshold, or what remains after zero-offset calibration?
# 1) Without software zero-calibration of COMP DAC threshold:
#    - CSA input offset VOFF: ±4 mV -> *40 = ±160 mV (±8.0 A)
#    - CSA offset drift (dT = 75°C): ±10 uV/°C * 75 = ±0.75 mV -> *40 = ±30 mV (±1.5 A)
#    - Shunt tolerance: ±1% + 50ppm/°C * 100°C (±0.5%) = ±1.5% -> ±0.98 A
#    - CSA gain error: ±3.0% -> ±1.95 A
#    - COMP offset error (Table 75 p.147): -9 mV to +3 mV -> -0.45 A to +0.15 A
#    - DAC TUE (Table 71 buffer OFF ±12 LSB = ±9.7 mV, or Table 73 DAC3 ±5 LSB = ±4.0 mV): ±0.48 A (or ±0.20 A)
#    Total worst-case error without zero-cal: ±(8.0 + 1.5 + 0.98 + 1.95 + 0.45 + 0.48) = ±13.36 A! (At 65A setting, trips between 51.6 A and 78.4 A!)
# 2) With software zero-calibration (measuring V_SOx at I=0 with ADC and offsetting DAC code):
#    - VOFF (±8.0 A) is cancelled to within ADC+DAC quantization/INL (~±5mV = ±0.25A)
#    - Remaining worst-case error: drift (±1.5A) + shunt (±0.98A) + CSA gain (±1.95A) + COMP offset (-0.45/+0.15A) + DAC/ADC INL (±0.4A) = ±5.28 A (±8.1%)
print("\nCOMP Overcurrent Trip Error Budget (at I_trip = 65 A, V_sense = 1.30 V):")
print("  Without startup zero-offset subtraction on DAC threshold: ±13.36 A (±20.6%) [dominated by DRV8323 VOFF=±4mV -> ±8.0A even after DRV_CAL]")
print("  With startup ADC zero-offset subtraction on DAC threshold: ±5.28 A (±8.1%)")
