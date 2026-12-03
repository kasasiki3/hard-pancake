import pcbnew
import math
import csv
import glob

board = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
def mm(v): return v / 1e6

# 1. Trace NRST net segments to see distance from U3.7 to C37.1 along tracks
print("=== NRST (Net-(J7-Pin_4)) segments ===")
for t in board.GetTracks():
    if t.GetNetname() == "Net-(J7-Pin_4)":
        if isinstance(t, pcbnew.PCB_VIA):
            print(f"  VIA ({mm(t.GetPosition().x):.2f}, {mm(t.GetPosition().y):.2f})")
        else:
            s, e = t.GetStart(), t.GetEnd()
            l = math.hypot(mm(e.x-s.x), mm(e.y-s.y))
            print(f"  {board.GetLayerName(t.GetLayer())} ({mm(s.x):.2f},{mm(s.y):.2f})->({mm(e.x):.2f},{mm(e.y):.2f}) len={l:.2f}mm")

# 2. Check zones under Y1 (68.7, 19.5) on In1.Cu and In2.Cu
y1_pt = pcbnew.VECTOR2I(int(68.7e6), int(19.5e6))
print("\n=== Zones covering Y1 center (68.7, 19.5) ===")
for z in board.Zones():
    if z.HitTestFilledArea(z.GetLayer(), y1_pt):
        print(f"  Zone layer={board.GetLayerName(z.GetLayer())} net={z.GetNetname()}")

# 3. Check CPL files in kicad/production/ for MCU-related parts
print("\n=== Production CPL check ===")
for path in glob.glob("kicad/production/*cpl*.csv"):
    print("File:", path)
    with open(path, "r", encoding="utf-8-sig") as f:
        r = csv.DictReader(f)
        for row in r:
            des = row.get("Designator", "")
            if des in ["U3", "Y1", "SW1", "D4", "D5", "U4", "U5", "U7", "U8", "U9", "U1", "D2"]:
                print(" ", row)
