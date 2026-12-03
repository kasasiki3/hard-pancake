import json, math, os, sys
import pcbnew

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
pcb = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
MM = 1e-6

out = []
def p(s=""): out.append(s)

p("=== BOARD BOUNDING BOX ===")
bb = pcb.GetBoardEdgesBoundingBox()
p(f"X: {bb.GetLeft()*MM:.2f} .. {bb.GetRight()*MM:.2f} (W={bb.GetWidth()*MM:.2f} mm)")
p(f"Y: {bb.GetTop()*MM:.2f} .. {bb.GetBottom()*MM:.2f} (H={bb.GetHeight()*MM:.2f} mm)")

refs_of_interest = [
    "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7",
    "R11", "R13", "R15",
    "C1", "C2", "C3",
    "J1", "J2", "J3", "J4",
    "U1", "U2", "U3", "U6", "U10", "D1", "D2",
    "TH1", "TH2", "TH3",
    "R44", "R45", "R46", "R47", "R48", "R49",
]

p("\n=== COMPONENT POSITIONS & KEY PADS ===")
for fp in sorted(pcb.GetFootprints(), key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    if ref in refs_of_interest or (ref.startswith("R") and "2.2" in fp.GetValue()):
        pos = fp.GetPosition()
        rot = fp.GetOrientationDegrees()
        val = fp.GetValue()
        fpb = fp.GetBoundingBox(False, False)
        p(f"{ref:5s} ({val:18s}) pos=({pos.x*MM:5.2f}, {pos.y*MM:5.2f}) rot={rot:5.1f} bbox=({fpb.GetLeft()*MM:.1f},{fpb.GetTop()*MM:.1f})-({fpb.GetRight()*MM:.1f},{fpb.GetBottom()*MM:.1f})")
        if ref in ("Q1","Q2","Q3","Q4","Q5","Q6","Q7","J1","R11","R13","R15","C1","C2","C3","U2","U10","U1","D2"):
            for pd in fp.Pads():
                num = pd.GetNumber()
                if num in ("1","2","3","5","49","") or ref in ("J1","R11","R13","R15","C1","C2","C3"):
                    pb = pd.GetBoundingBox()
                    p(f"    pad {num:3s} net={pd.GetNetname():24s} box=({pb.GetLeft()*MM:.2f},{pb.GetTop()*MM:.2f})-({pb.GetRight()*MM:.2f},{pb.GetBottom()*MM:.2f}) drill={pd.GetDrillSize().x*MM:.2f}")

p("\n=== POWER NET VIAS ===")
power_nets = [
    "VBUS", "GND", "Net-(J1-Pin_2)",
    "Net-(J2-Pin_1)", "Net-(J3-Pin_1)", "Net-(J4-Pin_1)",
    "Net-(C45-Pad2)", "Net-(C46-Pad2)", "Net-(C47-Pad2)",
    "+5V_ISO", "+12V_CAN", "GND_ISO", "+5V", "+3V3",
]
via_by_net = {n: [] for n in power_nets}
for tr in pcb.GetTracks():
    if isinstance(tr, pcbnew.PCB_VIA):
        nn = tr.GetNetname()
        if nn in via_by_net:
            pt = tr.GetPosition()
            via_by_net[nn].append((round(pt.x*MM, 2), round(pt.y*MM, 2), round(tr.GetDrillValue()*MM, 2), round(tr.GetWidth(pcbnew.F_Cu)*MM, 2)))

for nn, vs in via_by_net.items():
    if not vs:
        continue
    drills = {}
    for x, y, d, w in vs:
        drills[d] = drills.get(d, 0) + 1
    xs = [v[0] for v in vs]; ys = [v[1] for v in vs]
    p(f"  {nn:20s}: total={len(vs):3d}, drills={drills}, X=[{min(xs):.1f}..{max(xs):.1f}], Y=[{min(ys):.1f}..{max(ys):.1f}]")

p("\n=== THERMAL PAD VIAS AROUND U2, U10, U1, Q7 ===")
for ref, rx, ry in [("U2", 3.5, 3.5), ("U10", 6.0, 6.0), ("U1", 3.0, 3.0), ("Q7", 5.0, 5.0)]:
    fp = pcb.FindFootprintByReference(ref)
    if fp:
        cx, cy = fp.GetPosition().x*MM, fp.GetPosition().y*MM
        near = []
        for tr in pcb.GetTracks():
            if isinstance(tr, pcbnew.PCB_VIA):
                vx, vy = tr.GetPosition().x*MM, tr.GetPosition().y*MM
                if abs(vx - cx) <= rx and abs(vy - cy) <= ry:
                    near.append((tr.GetNetname(), round(vx,2), round(vy,2), round(tr.GetDrillValue()*MM,2)))
        p(f"  {ref} center=({cx:.2f},{cy:.2f}) vias within ±{rx}mm: {len(near)}")
        for v in near:
            p(f"    {v}")

p("\n=== ZONES ON ALL LAYERS (POWER & U10) ===")
for z in pcb.Zones():
    nn = z.GetNetname()
    if nn in power_nets or "U10" in nn or "CAN" in nn:
        ls = [pcb.GetLayerName(l) for l in z.GetLayerSet().CuStack()]
        zb = z.GetBoundingBox()
        area = z.GetFilledArea() * 1e-12
        p(f"  zone {nn:20s} layers={ls} box=({zb.GetLeft()*MM:.1f},{zb.GetTop()*MM:.1f})-({zb.GetRight()*MM:.1f},{zb.GetBottom()*MM:.1f}) filled_mm2={area:.1f}")

open(os.path.join(os.path.dirname(__file__), "pcb_summary.txt"), "w", encoding="utf-8").write("\n".join(out) + "\n")
print("Wrote pcb_summary.txt, lines:", len(out))
