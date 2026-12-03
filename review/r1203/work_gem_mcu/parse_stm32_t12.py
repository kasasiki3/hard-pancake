with open("review/r1203/work_gem_mcu/stm32g431_table12_13.txt", "r", encoding="utf-8") as f:
    text = f.read()

t12_part, _ = text.split("========== PAGE 61 ==========")

# Search for pin names in Table 12
pins = [
    "VBAT", "PC13", "PC14", "PC15", "PF0", "PF1", "PG10",
    "PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7",
    "PB0", "PB1", "PB2", "PB10", "PB11", "PB12", "PB13", "PB14", "PB15",
    "PA8", "PA9", "PA10", "PA11", "PA12", "PA13", "PA14", "PA15",
    "PB3", "PB4", "PB5", "PB6", "PB7", "PB8", "PB9"
]

lines = [l.strip() for l in t12_part.splitlines() if l.strip()]
for pin in pins:
    for i, l in enumerate(lines):
        if l == pin or l.startswith(pin + "-") or l.startswith(pin + " "):
            # print context
            ctx = " | ".join(lines[max(0,i-1):min(len(lines),i+12)])
            if "I/O" in ctx or "S" in ctx or "FT" in ctx or "TT" in ctx or "ADC" in ctx or "UCPD" in ctx:
                print(f"[{pin}]: {ctx[:260]}")
                break
