"""査読r1203 #1: VBUS の F.Cu が x=25〜28.1（R11 と C19 の間）で 2.6mm に細る所を広げる（2026-12-03）。
C19 を左へ 0.6mm 寄せ（GND の線・ビアも一緒）、x=25.3〜28.15・y=44.2〜46.2 に VBUS の F.Cu ゾーン（優先度5）を足す。
Net-(Q2-G) のビア (26.9,44.0) はゾーンの充填が避ける。充填は kicad-cli の DRC（--refill-zones --save-board）で行う。
"""
import pcbnew
P = "kicad/pancake.kicad_pcb"
MM = pcbnew.FromMM; T = pcbnew.ToMM
b = pcbnew.LoadBoard(P)
DX = -0.6
c19 = b.FindFootprintByReference("C19")
c19.Move(pcbnew.VECTOR2I(MM(DX), 0))
moved = 0
for t in b.GetTracks():
    if t.GetNetname() != "GND":
        continue
    pts = [t.GetStart(), t.GetEnd()]
    if t.Type() == pcbnew.PCB_VIA_T:
        q = t.GetPosition()
        if abs(T(q.x) - 24.7) < 1e-3 and abs(T(q.y) - 43.9) < 1e-3:
            t.Move(pcbnew.VECTOR2I(MM(DX), 0)); moved += 1
        continue
    key = {(round(T(p.x), 3), round(T(p.y), 3)) for p in pts}
    if key in ({(24.8, 45.0), (24.8, 44.0)}, {(24.8, 44.0), (24.7, 43.9)}):
        t.Move(pcbnew.VECTOR2I(MM(DX), 0)); moved += 1
assert moved == 3, moved
src = [z for z in b.Zones() if z.GetNetname() == "VBUS" and z.IsOnLayer(pcbnew.F_Cu) and z.GetAssignedPriority() == 4][0]
z = pcbnew.Cast_to_ZONE(src.Duplicate(False)) if hasattr(pcbnew, "Cast_to_ZONE") else src.Duplicate(False).Cast()
o = z.Outline(); o.RemoveAllContours(); o.NewOutline()
for x, y in [(25.3, 44.2), (28.15, 44.2), (28.15, 46.2), (25.3, 46.2)]:
    o.Append(MM(x), MM(y))
z.SetAssignedPriority(5)
b.Add(z)
b.Save(P)
print("ok")
