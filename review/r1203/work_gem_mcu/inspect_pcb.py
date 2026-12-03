import pcbnew
import math
import json

board = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")

def mm(val):
    return val / 1e6

# 1. Inspect U3 pins and nearby decoupling caps / crystal / NRST / BOOT0 / buffers / ESD / SW1 / LEDs / J5-J7
targets = [
    "U3", "Y1", "C35", "C36", "C37", "SW1", "R18",
    "C28", "C29", "C30", "C31", "C32", "C33", "C34", "C48", "C49", "C50", "C5", "C11",
    "J5", "J6", "J7", "U4", "U5", "U7", "U8", "U9",
    "R21", "R22", "R23", "R24", "R25", "R26", "R41", "R42", "R43",
    "D4", "D5", "R19", "R20", "R3", "TP10", "TP11", "TP12", "TP14", "TP15", "TP17", "TP18", "TP19", "TP20",
    "U1", "D2", "U2"
]

fp_info = {}
for ref in targets:
    fp = board.FindFootprintByReference(ref)
    if not fp:
        fp_info[ref] = None
        continue
    pos = fp.GetPosition()
    pads = []
    for p in fp.Pads():
        ppos = p.GetPosition()
        pads.append({
            "num": p.GetNumber(),
            "net": p.GetNetname(),
            "x": round(mm(ppos.x), 3),
            "y": round(mm(ppos.y), 3),
        })
    fp_info[ref] = {
        "val": fp.GetValue(),
        "fp": str(fp.GetFPID().GetLibItemName()),
        "x": round(mm(pos.x), 3),
        "y": round(mm(pos.y), 3),
        "rot": fp.GetOrientationDegrees(),
        "layer": board.GetLayerName(fp.GetLayer()),
        "pads": pads
    }

# U3 power pins vs decoupling caps distance
u3_pwr_pins = ["1", "19", "20", "21", "23", "24", "35", "36", "47", "48"]
caps_3v3 = ["C28", "C29", "C30", "C31", "C32", "C33", "C34", "C48", "C49", "C5", "C11", "C39", "C40"]

print("=== U3 Power Pins & Nearest +3V3 Caps ===")
u3 = fp_info["U3"]
for p in u3["pads"]:
    if p["num"] in u3_pwr_pins:
        dists = []
        for cref in caps_3v3:
            cfp = board.FindFootprintByReference(cref)
            if not cfp: continue
            for cp in cfp.Pads():
                if cp.GetNetname() == "+3V3":
                    dx = p["x"] - mm(cp.GetPosition().x)
                    dy = p["y"] - mm(cp.GetPosition().y)
                    dists.append((round(math.hypot(dx, dy), 2), cref, cfp.GetValue()))
        dists.sort()
        print(f"U3.{p['num']} ({p['net']}) @ ({p['x']},{p['y']}): nearest 3V3 caps = {dists[:3]}")

print("\n=== U7/U8/U9 (SN74LVC1G17) VCC Pin & Nearest +3V3 Caps ===")
for uref in ["U7", "U8", "U9"]:
    ufp = fp_info[uref]
    for p in ufp["pads"]:
        if p["num"] == "5":
            dists = []
            for cref in caps_3v3:
                cfp = board.FindFootprintByReference(cref)
                if not cfp: continue
                for cp in cfp.Pads():
                    if cp.GetNetname() == "+3V3":
                        dx = p["x"] - mm(cp.GetPosition().x)
                        dy = p["y"] - mm(cp.GetPosition().y)
                        dists.append((round(math.hypot(dx, dy), 2), cref, cfp.GetValue()))
            dists.sort()
            print(f"{uref}.5 (+3V3) @ ({p['x']},{p['y']}): nearest 3V3 caps = {dists[:3]}")

print("\n=== Crystal Y1 & C35/C36 vs U3 PF0/PF1 ===")
for ref in ["Y1", "C35", "C36"]:
    print(ref, fp_info[ref]["x"], fp_info[ref]["y"], fp_info[ref]["pads"])
for p in u3["pads"]:
    if p["num"] in ["5", "6"]:
        print(f"U3.{p['num']} ({p['net']}) @ ({p['x']},{p['y']})")

print("\n=== Track lengths for HSE, NRST, SWD, ENC1, ENC2 ===")
watch_nets = [
    "Net-(U3-PF0)", "Net-(U3-PF1)", "Net-(J7-Pin_2)", "Net-(J7-Pin_3)", "Net-(J7-Pin_4)",
    "Net-(U3-PB3)", "Net-(U3-PB4)", "Net-(U3-PB5)",
    "Net-(U3-PA4)", "Net-(U3-PA5)", "Net-(U3-PA6)",
    "Net-(U3-PA11)", "Net-(U3-PA12)",
    "/パワー段/DRV_EN", "/パワー段/DRV_CAL", "/パワー段/DRV_NFAULT"
]
net_tracks = {n: [] for n in watch_nets}
net_vias = {n: 0 for n in watch_nets}
for t in board.GetTracks():
    nname = t.GetNetname()
    if nname in net_tracks:
        if isinstance(t, pcbnew.PCB_VIA):
            net_vias[nname] += 1
        else:
            s = t.GetStart()
            e = t.GetEnd()
            length = math.hypot(mm(e.x - s.x), mm(e.y - s.y))
            net_tracks[nname].append({
                "layer": board.GetLayerName(t.GetLayer()),
                "w": round(mm(t.GetWidth()), 3),
                "len": round(length, 3),
                "s": (round(mm(s.x), 3), round(mm(s.y), 3)),
                "e": (round(mm(e.x), 3), round(mm(e.y), 3)),
            })

for n in watch_nets:
    tot = sum(x["len"] for x in net_tracks[n])
    print(f"{n}: total_len={tot:.2f}mm, segs={len(net_tracks[n])}, vias={net_vias[n]}")

print("\n=== Detailed tracks for Net-(J7-Pin_3) (SWCLK, DRC dangling warning) ===")
for seg in net_tracks["Net-(J7-Pin_3)"]:
    print(" ", seg)

print("\n=== SW1, D4, D5, J5, J6, J7 pads ===")
for ref in ["SW1", "D4", "D5", "J5", "J6", "J7", "U4", "U5"]:
    print(ref, fp_info[ref]["fp"], fp_info[ref]["x"], fp_info[ref]["y"], "rot=", fp_info[ref]["rot"])
    for p in fp_info[ref]["pads"]:
        print("  pad", p)

with open("review/r1203/work_gem_mcu/pcb_info.json", "w", encoding="utf-8") as f:
    json.dump(fp_info, f, ensure_ascii=False, indent=2)
