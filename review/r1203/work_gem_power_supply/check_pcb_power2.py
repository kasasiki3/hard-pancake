import pcbnew, math

b = pcbnew.LoadBoard(r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/kicad/pancake.kicad_pcb")
mm = pcbnew.ToMM
fps = {f.GetReference(): f for f in b.GetFootprints()}

print("=== 1. U10 (L78M05) Pads ===")
for p in fps["U10"].Pads():
    pt = p.GetPosition(); sz = p.GetSize()
    print(f"  pad {p.GetNumber()} net={p.GetNetname()} pos=({mm(pt.x):.2f},{mm(pt.y):.2f}) size=({mm(sz.x):.2f}x{mm(sz.y):.2f}) conn={p.GetLocalZoneConnection()}")

print("\n=== 2. U2 Thermal Pad & Vias ===")
u2_pads = list(fps["U2"].Pads())
print(f"  U2 total pads: {len(u2_pads)}")
ep_pads = [p for p in u2_pads if p.GetNumber() == "49"]
print(f"  U2 pad 49 count: {len(ep_pads)}")
for p in ep_pads[:10]:
    pt = p.GetPosition(); sz = p.GetSize()
    print(f"    pos=({mm(pt.x):.2f},{mm(pt.y):.2f}) size=({mm(sz.x):.2f}x{mm(sz.y):.2f}) drill={mm(p.GetDrillSize().x):.2f} attr={p.GetAttribute()}")

print("\n=== 3. +5V Tracks breakdown by width ===")
t5 = [t for t in b.GetTracks() if t.GetNetname() == "+5V" and t.GetClass() != "PCB_VIA"]
for w_target in [0.2, 0.4]:
    segs = [t for t in t5 if abs(mm(t.GetWidth()) - w_target) < 0.05]
    tot = sum(mm(t.GetLength()) for t in segs)
    print(f"  +5V width={w_target}mm: {len(segs)} segs, total={tot:.1f}mm")
    for t in segs[:8]:
        s, e = t.GetStart(), t.GetEnd()
        print(f"    ({mm(s.x):.1f},{mm(s.y):.1f})->({mm(e.x):.1f},{mm(e.y):.1f}) L={mm(t.GetLength()):.1f} {t.GetLayerName()}")

print("\n=== 4. Net-(U10-IN) (12V bus) Tracks ===")
t12 = [t for t in b.GetTracks() if t.GetNetname() == "Net-(U10-IN)" and t.GetClass() != "PCB_VIA"]
for t in t12:
    s, e = t.GetStart(), t.GetEnd()
    if mm(t.GetLength()) > 1.5:
        print(f"  ({mm(s.x):.1f},{mm(s.y):.1f})->({mm(e.x):.1f},{mm(e.y):.1f}) L={mm(t.GetLength()):.1f} w={mm(t.GetWidth()):.2f} {t.GetLayerName()}")

print("\n=== 5. FB track & SW zone/track ===")
for t in b.GetTracks():
    if t.GetNetname() in ("Net-(U2-FB)", "Net-(D3-K)") and t.GetClass() != "PCB_VIA":
        s, e = t.GetStart(), t.GetEnd()
        print(f"  {t.GetNetname():12s} ({t.GetLayerName()}): ({mm(s.x):.2f},{mm(s.y):.2f})->({mm(e.x):.2f},{mm(e.y):.2f}) w={mm(t.GetWidth()):.2f}")

print("\n=== 6. Decap GND via distances for U3, U2, U6, U1, U7-U9 ===")
all_vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
for cref in ["C28","C29","C30","C31","C32","C33","C34","C10","C11","C12","C13","C14","C15","C18","C4","C5","C39","C40","C41","C42","C43","C48","C49","C50"]:
    fp = fps[cref]
    for p in fp.Pads():
        if p.GetNetname() in ("GND", "GND_ISO"):
            pt = (mm(p.GetPosition().x), mm(p.GetPosition().y))
            dmin = 999
            for v in all_vias:
                if v.GetNetname() == p.GetNetname():
                    vp = (mm(v.GetPosition().x), mm(v.GetPosition().y))
                    d = math.hypot(pt[0]-vp[0], pt[1]-vp[1])
                    if d < dmin: dmin = d
            print(f"  {cref:4s} ({fp.GetValue():10s}) {p.GetNetname():7s} pad@({pt[0]:5.1f},{pt[1]:5.1f}) nearest via = {dmin:.2f} mm")
