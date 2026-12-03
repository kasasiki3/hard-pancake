"""TP4（Q3-G のテストパッド、B.Cu）を B.Cu のゲート線 x=44.95 へつなぎ、全ゾーンを塗り直して保存する。"""
import pcbnew, sys
path = sys.argv[1] if len(sys.argv) > 1 else "kicad/pancake.kicad_pcb"
b = pcbnew.LoadBoard(path)
net = b.FindNet("Net-(Q3-G)")
t = pcbnew.PCB_TRACK(b)
t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(44.95), pcbnew.FromMM(58.5)))
t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(45.85), pcbnew.FromMM(58.5)))
t.SetWidth(pcbnew.FromMM(0.25)); t.SetLayer(pcbnew.B_Cu); t.SetNet(net)
b.Add(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(path)
