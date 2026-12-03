import fitz

# 1. Check UMW SN74LVC1G17 input voltage max rating (5V tolerant at VCC=3.3V?)
doc = fitz.open("datasheet/SN74LVC1G17DBVR_UMW(C7394021).pdf")
print("=== UMW SN74LVC1G17 Absolute Max & Recommended Operating Conditions ===")
for p in range(2, 6):
    txt = doc[p].get_text()
    if "VI" in txt or "Input" in txt or "5.5" in txt or "6.5" in txt:
        print(f"--- Page {p+1} ---")
        print(txt[:2000])

# 2. Check STM32G431 Table 12 AF & Additional functions for every used pin
doc2 = fitz.open("datasheet/STM32G431CBT6.pdf")
pins = {}
for p in range(50, 62):
    for t in doc2[p].find_tables().tables:
        for row in t.extract():
            if len(row) < 10:
                continue
            lqfp48 = (row[3] or '').strip()
            if lqfp48.isdigit():
                pins[int(lqfp48)] = (
                    (row[9] or '').replace('\n', ' ').strip(),
                    (row[11] or '').replace('\n', ' ').strip(),
                    (row[13] or '').replace('\n', ' ').strip() if len(row) > 13 else '',
                    (row[14] or '').replace('\n', ' ').strip() if len(row) > 14 else '',
                )

checks = [
    (8,  "PA0",  "VBUS_SENSE", ["ADC1", "COMP3"]),
    (9,  "PA1",  "ISENSE_A",   ["ADC1", "COMP1"]),
    (10, "PA2",  "NTC_A",      ["ADC1"]),
    (11, "PA3",  "NTC_B",      ["ADC1"]),
    (12, "PA4",  "ENC2_B",     ["TIM3_CH2", "DAC1_OUT1"]),
    (13, "PA5",  "ENC2_Z",     ["DAC1_OUT2"]),
    (14, "PA6",  "ENC2_A",     ["TIM3_CH1"]),
    (15, "PA7",  "ISENSE_B",   ["ADC2", "COMP2"]),
    (16, "PB0",  "ISENSE_C",   ["ADC1", "COMP4"]),
    (25, "PB11", "NTC_SENSE",  ["ADC12"]),
    (26, "PB12", "DRV_NFAULT", ["TIM1_BKIN"]),
    (27, "PB13", "PWM_AL",     ["TIM1_CH1N"]),
    (28, "PB14", "PWM_BL",     ["TIM1_CH2N"]),
    (29, "PB15", "PWM_CL",     ["TIM1_CH3N"]),
    (30, "PA8",  "PWM_AH",     ["TIM1_CH1"]),
    (31, "PA9",  "PWM_BH",     ["TIM1_CH2"]),
    (32, "PA10", "PWM_CH",     ["TIM1_CH3"]),
    (33, "PA11", "FDCAN1_RX",  ["FDCAN1_RX"]),
    (34, "PA12", "FDCAN1_TX",  ["FDCAN1_TX"]),
    (37, "PA13", "SWDIO",      ["SWDIO"]),
    (38, "PA14", "SWCLK",      ["SWCLK"]),
    (40, "PB3",  "ENC1_B/CLK", ["SPI3_SCK"]),
    (41, "PB4",  "ENC1_A/DO",  ["SPI3_MISO"]),
    (43, "PB6",  "ENC1_A/DO",  ["TIM4_CH1"]),
    (44, "PB7",  "ENC1_B/CLK", ["TIM4_CH2"]),
]
print("\n=== STM32 Pin Function Verification ===")
for pnum, pname, net, reqs in checks:
    name, io, af, add = pins[pnum]
    combined = (af + " " + add).replace(" _", "_").replace("_ ", "_").replace(" ", "_")
    missing = [r for r in reqs if r not in combined and r.replace("_", " ") not in (af + " " + add)]
    status = "OK" if not missing else f"CHECK! missing={missing}"
    print(f"  Pin {pnum:2d} {pname:4s} ({io:5s}) [{net:10s}]: {status}")
    if missing:
        print(f"     AF={af}")
        print(f"     ADD={add}")
