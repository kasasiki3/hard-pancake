import pcbnew
import math

board = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
def mm(v): return v / 1e6

# 1. Check U3.7 (NRST) vs C37, SW1, J7.4
u3 = board.FindFootprintByReference("U3")
u3_pads = {p.GetNumber(): (mm(p.GetPosition().x), mm(p.GetPosition().y), p.GetNetname()) for p in u3.Pads()}
print("=== U3 Key Pins ===")
for pin in ["5", "6", "7", "20", "21", "37", "38", "45"]:
    print(f"U3.{pin}: {u3_pads[pin]}")

c37 = board.FindFootprintByReference("C37")
c37_p1 = [p for p in c37.Pads() if p.GetNumber() == "1"][0]
d_nrst = math.hypot(u3_pads["7"][0] - mm(c37_p1.GetPosition().x), u3_pads["7"][1] - mm(c37_p1.GetPosition().y))
print(f"C37.1 @ ({mm(c37_p1.GetPosition().x):.2f}, {mm(c37_p1.GetPosition().y):.2f}), dist to U3.7 = {d_nrst:.2f} mm")

# 2. Check tracks under Y1 (crystal) on all copper layers
y1 = board.FindFootprintByReference("Y1")
yx, yy = mm(y1.GetPosition().x), mm(y1.GetPosition().y)
print(f"\n=== Tracks near Y1 ({yx:.2f}, {yy:.2f}, box +/-2.0mm) ===")
for t in board.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        vx, vy = mm(t.GetPosition().x), mm(t.GetPosition().y)
        if abs(vx - yx) < 2.2 and abs(vy - yy) < 2.2:
            print(f"  VIA ({vx:.2f}, {vy:.2f}) net={t.GetNetname()}")
    else:
        sx, sy = mm(t.GetStart().x), mm(t.GetStart().y)
        ex, ey = mm(t.GetEnd().x), mm(t.GetEnd().y)
        # simple bbox check
        if max(sx, ex) >= yx - 1.8 and min(sx, ex) <= yx + 1.8 and max(sy, ey) >= yy - 1.8 and min(sy, ey) <= yy + 1.8:
            if t.GetNetname() not in ["Net-(U3-PF0)", "Net-(U3-PF1)", "GND"]:
                print(f"  TRACK {board.GetLayerName(t.GetLayer())} net={t.GetNetname()} ({sx:.2f},{sy:.2f})->({ex:.2f},{ey:.2f})")

# 3. Check Silkscreen texts near J5, J6, J7, D4, D5, SW1, JP1-JP4, TP1-TP20
print("\n=== Board Silkscreen Texts (F.SilkS / B.SilkS) ===")
for d in board.GetDrawings():
    if isinstance(d, pcbnew.PCB_TEXT):
        lname = board.GetLayerName(d.GetLayer())
        if "Silk" in lname:
            pos = d.GetPosition()
            print(f"  [{lname}] ({mm(pos.x):.2f}, {mm(pos.y):.2f}): '{d.GetText()}'")

# 4. Check Test Points TP1..TP20 positions, layers, nets, pad sizes
print("\n=== Test Points TP1..TP20 ===")
for i in range(1, 21):
    ref = f"TP{i}"
    fp = board.FindFootprintByReference(ref)
    if fp:
        p = list(fp.Pads())[0]
        pos = p.GetPosition()
        sz = p.GetSize()
        print(f"  {ref} (val='{fp.GetValue()}') @ ({mm(pos.x):.2f}, {mm(pos.y):.2f}) layer={board.GetLayerName(fp.GetLayer())} pad={mm(sz.x):.2f}x{mm(sz.y):.2f} net={p.GetNetname()}")
