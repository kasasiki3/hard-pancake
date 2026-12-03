import re
import pcbnew

# 2. List all symbols and their pins in kicad/pancake.kicad_sym
print("\n=== Symbols in kicad/pancake.kicad_sym ===")
with open("kicad/pancake.kicad_sym", "r", encoding="utf-8") as f:
    sym_txt = f.read()
syms = re.findall(r'^\t\(symbol "([^"]+)"', sym_txt, re.M)
print("Top-level symbols:", syms)

# 3. Check cathode/polarity markings on F.SilkS / F.Fab in pancake.kicad_pcb for polarized parts
board = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
fp_by_ref = {fp.GetReference(): fp for fp in board.GetFootprints()}

print("\n=== Polarized footprints F.SilkS / F.Fab cathode or '+' mark side ===")
for ref in ["D1", "D3", "D4", "D5", "D7", "D8", "D9", "D10", "C1", "C2", "C3"]:
    fp = fp_by_ref[ref]
    p1 = [p for p in fp.Pads() if p.GetNumber() == "1"][0]
    p2 = [p for p in fp.Pads() if p.GetNumber() == "2"][0]
    p1_xy = (round(pcbnew.ToMM(p1.GetPosition().x), 2), round(pcbnew.ToMM(p1.GetPosition().y), 2))
    p2_xy = (round(pcbnew.ToMM(p2.GetPosition().x), 2), round(pcbnew.ToMM(p2.GetPosition().y), 2))
    # Find centroid of F.SilkS lines/polys to see which pad has the cathode U-bracket / bar
    xs, ys = [], []
    texts = []
    for item in fp.GraphicalItems():
        lyr = board.GetLayerName(item.GetLayer())
        if lyr == "F.SilkS":
            if isinstance(item, pcbnew.PCB_TEXT):
                texts.append((item.GetText(), round(pcbnew.ToMM(item.GetPosition().x), 2), round(pcbnew.ToMM(item.GetPosition().y), 2)))
            else:
                bb = item.GetBoundingBox()
                xs.append(pcbnew.ToMM(bb.GetCenter().x))
                ys.append(pcbnew.ToMM(bb.GetCenter().y))
    cx = round(sum(xs)/len(xs), 2) if xs else None
    cy = round(sum(ys)/len(ys), 2) if ys else None
    # Distance from silk centroid to pad 1 vs pad 2
    d1 = ((cx - p1_xy[0])**2 + (cy - p1_xy[1])**2)**0.5 if cx is not None else -1
    d2 = ((cx - p2_xy[0])**2 + (cy - p2_xy[1])**2)**0.5 if cx is not None else -1
    closer = "PAD1(K/+)" if d1 < d2 else "PAD2(A/-)"
    print(f"  {ref:4s} ({fp.GetValue():10s}) rot={fp.GetOrientationDegrees():5.1f} | pad1={p1_xy}({p1.GetNetname()}) pad2={p2_xy}({p2.GetNetname()}) | silk_center=({cx},{cy}) closer={closer} texts={texts}")

# 4. Check J1 (XT60) pin 1 / pin 2 vs silk '+' / '-' and beveled side
fp = fp_by_ref["J1"]
print("\n=== J1 (XT60PW-M) silkscreen '+' / '-' vs pads ===")
for p in fp.Pads():
    print(f"  pad '{p.GetNumber()}': board=({pcbnew.ToMM(p.GetPosition().x):.2f}, {pcbnew.ToMM(p.GetPosition().y):.2f}) net={p.GetNetname()}")
for item in fp.GraphicalItems():
    if isinstance(item, pcbnew.PCB_TEXT):
        print(f"  text '{item.GetText()}' ({board.GetLayerName(item.GetLayer())}): board=({pcbnew.ToMM(item.GetPosition().x):.2f}, {pcbnew.ToMM(item.GetPosition().y):.2f})")
