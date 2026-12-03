import re

with open("review/r1203/work_gem_mcu/stm32g431_table12_13.txt", "r", encoding="utf-8") as f:
    text = f.read()

# Print relevant snippets for each pin used in U3
u3_pins = [
    (1, "VBAT"), (2, "PC13"), (3, "PC14"), (4, "PC15"), (5, "PF0"), (6, "PF1"), (7, "PG10"),
    (8, "PA0"), (9, "PA1"), (10, "PA2"), (11, "PA3"), (12, "PA4"), (13, "PA5"), (14, "PA6"), (15, "PA7"),
    (16, "PB0"), (17, "PB1"), (18, "PB2"), (19, "VSSA"), (20, "VREF+"), (21, "VDDA"), (22, "PB10"),
    (23, "VSS"), (24, "VDD"), (25, "PB11"), (26, "PB12"), (27, "PB13"), (28, "PB14"), (29, "PB15"),
    (30, "PA8"), (31, "PA9"), (32, "PA10"), (33, "PA11"), (34, "PA12"), (35, "VSS"), (36, "VDD"),
    (37, "PA13"), (38, "PA14"), (39, "PA15"), (40, "PB3"), (41, "PB4"), (42, "PB5"), (43, "PB6"),
    (44, "PB7"), (45, "PB8"), (46, "PB9"), (47, "VSS"), (48, "VDD")
]

# Split Table 12 (pages 51-60) and Table 13 (pages 61-66)
t12_part, t13_part = text.split("========== PAGE 61 ==========")

print("=== Table 13 (AF) lines for active pins ===")
af_pins = [
    "PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7", "PA8", "PA9", "PA10", "PA11", "PA12", "PA13", "PA14",
    "PB0", "PB1", "PB2", "PB3", "PB4", "PB5", "PB6", "PB7", "PB8", "PB9", "PB10", "PB11", "PB12", "PB13", "PB14", "PB15",
    "PF0", "PF1", "PG10"
]

lines13 = t13_part.splitlines()
for i, line in enumerate(lines13):
    s = line.strip()
    if s in af_pins:
        block = " | ".join(l.strip() for l in lines13[i:i+20] if l.strip())
        print(f"{s}: {block[:220]}")
