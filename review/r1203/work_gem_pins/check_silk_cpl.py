import pcbnew
import csv

board = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
fp_by_ref = {fp.GetReference(): fp for fp in board.GetFootprints()}

print("=== 1. Polarized footprints F.Silkscreen cathode / '+' mark side ===")
for ref in ["D1", "D3", "D4", "D5", "D7", "D8", "D9", "D10", "C1", "C2", "C3"]:
    fp = fp_by_ref[ref]
    p1 = [p for p in fp.Pads() if p.GetNumber() == "1"][0]
    p2 = [p for p in fp.Pads() if p.GetNumber() == "2"][0]
    p1_xy = (round(pcbnew.ToMM(p1.GetPosition().x), 2), round(pcbnew.ToMM(p1.GetPosition().y), 2))
    p2_xy = (round(pcbnew.ToMM(p2.GetPosition().x), 2), round(pcbnew.ToMM(p2.GetPosition().y), 2))
    xs, ys = [], []
    texts = []
    for item in fp.GraphicalItems():
        lyr = board.GetLayerName(item.GetLayer())
        if lyr == "F.Silkscreen":
            if isinstance(item, pcbnew.PCB_TEXT):
                texts.append((item.GetText(), round(pcbnew.ToMM(item.GetPosition().x), 2), round(pcbnew.ToMM(item.GetPosition().y), 2)))
            else:
                bb = item.GetBoundingBox()
                xs.append(pcbnew.ToMM(bb.GetCenter().x))
                ys.append(pcbnew.ToMM(bb.GetCenter().y))
    cx = round(sum(xs)/len(xs), 2) if xs else None
    cy = round(sum(ys)/len(ys), 2) if ys else None
    d1 = ((cx - p1_xy[0])**2 + (cy - p1_xy[1])**2)**0.5 if cx is not None else -1
    d2 = ((cx - p2_xy[0])**2 + (cy - p2_xy[1])**2)**0.5 if cx is not None else -1
    closer = "PAD1(K/+)" if d1 < d2 else "PAD2(A/-)"
    print(f"  {ref:4s} ({fp.GetValue():10s}) rot={fp.GetOrientationDegrees():5.1f} | p1={p1_xy}({p1.GetNetname()}) p2={p2_xy}({p2.GetNetname()}) | silk_c=({cx},{cy}) -> {closer} texts={texts}")

print("\n=== 2. Check CPL vs PCB pos/rot for key ICs/polarized/FETs/connectors ===")
cpl = {}
with open("kicad/production/pancake_cpl_jlc.csv", "r", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        cpl[r["Designator"].strip()] = r

check_cpl = [
    "U1","U2","U3","U4","U5","U6","U7","U8","U9","U10",
    "D1","D2","D3","D4","D5","D6","D7","D8","D9","D10",
    "Q1","Q2","Q3","Q4","Q5","Q6","Q7",
    "C1","C2","C3","Y1","SW1","L1","R11","R13","R15","R44","R49"
]
for ref in check_cpl:
    fp = fp_by_ref[ref]
    c = cpl.get(ref)
    px = round(pcbnew.ToMM(fp.GetPosition().x), 3)
    py = round(pcbnew.ToMM(fp.GetPosition().y), 3)
    prot = round(fp.GetOrientationDegrees() % 360, 1)
    cx = float(c["Mid X"].replace("mm",""))
    cy = float(c["Mid Y"].replace("mm",""))
    crot = float(c["Rotation"]) % 360
    # Note: KiCad Y is down, CPL Y is usually -Y or board-height - Y? Let's print both
    dx = round(cx - px, 3)
    dy = round(cy - (-py), 3)
    drot = round((crot - prot) % 360, 1)
    print(f"  {ref:4s} | PCB=({px:6.2f},{py:6.2f}) rot={prot:5.1f} | CPL=({cx:6.2f},{cy:6.2f}) rot={crot:5.1f} | dXY=({dx:+6.3f},{dy:+6.3f}) dRot={drot:5.1f}")
