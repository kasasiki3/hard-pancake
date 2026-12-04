"""2026-12-04 さらに本人の指示で 1/3（外径5mm、tools/motor_icon.py silhouette 5）にし、裏の基板名「PANCAKE ESC V1」の真上 (80.2, 48.1) に置く。
以前の版: 大きい線画（motor_art）は本人がダサいと言ったので、15mm の反転シルエット（tools/motor_icon.py silhouette 15）を
裏の基板名の上・ENC1 のピン列の右 (74.0, 38.0) に置くのを既定にした（この位置は塗りにかかるビアが最少の4個）。
以下は最初の版の説明。
裏のシルクに 5010 モータの線画（tools/motor_art.py → motor_art.json）を置く（2026-12-04）。
線画は裏から見た向きで作ってあるので、x を反転して B.Silkscreen に置く。再実行すると前のものを消して置き直す。
位置 (67.0, 32.5) と型番のずらし -2mmは、型番の文字にビアがかからず塗りにかかるビアが最少（57個）になる組み合わせを探して決めた。"""
import json, sys
import pcbnew
P = sys.argv[1] if len(sys.argv) > 1 else "kicad/pancake.kicad_pcb"
CX, CY = float(sys.argv[2]) if len(sys.argv) > 2 else 80.2, float(sys.argv[3]) if len(sys.argv) > 3 else 48.1
art = json.load(open(sys.argv[4] if len(sys.argv) > 4 else "tools/motor_icon_silhouette.json"))
x0, y0, x1, y1 = art["bounds"]
ax, ay = (x0 + x1) / 2, (y0 + y1) / 2
b = pcbnew.LoadBoard(P)
for g in list(b.Groups()):
    if g.GetName() == "MOTOR_ART":
        for it in list(g.GetItems()):
            b.Remove(it)
        b.Remove(g)
grp = pcbnew.PCB_GROUP(b); grp.SetName("MOTOR_ART"); b.Add(grp)
def V(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(CX - (x - ax)), pcbnew.FromMM(CY + (y - ay)))
n = 0
for p in art["polys"]:
    ps = pcbnew.SHAPE_POLY_SET()
    ps.NewOutline()
    for x, y in p["ext"][:-1]:
        ps.Append(V(x, y))
    for h in p["holes"]:
        ps.NewHole()
        for x, y in h[:-1]:
            ps.Append(V(x, y))
    ps.Fracture()
    for i in range(ps.OutlineCount()):
        s = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_POLY)
        one = pcbnew.SHAPE_POLY_SET(); one.AddOutline(ps.Outline(i))
        s.SetPolyShape(one); s.SetFilled(True); s.SetWidth(0); s.SetLayer(pcbnew.B_SilkS)
        b.Add(s); grp.AddItem(s); n += 1
b.Save(P)
print("placed", n, "polys at", CX, CY)
