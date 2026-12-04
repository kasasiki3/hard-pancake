"""U6 を ISO1044BD（SOIC-8 狭幅）→ 3PEAK TPT71044-SOAR（WSOP-8 幅広、C37730598）へ差し替える（2026-12-04）。

理由: ISO1044BD（C2878198）が JLC・LCSC とも在庫3個で、5枚の実装に2個足りない。日本でも入手しにくい。
TPT71044 は JLC に1804個あり、CAN FD 5Mbps、VCCA 2.25〜5.5V（今の +3V3 でよい）、VCCB 4.5〜5.5V（L78M05 の 5V でよい）。
データシート: datasheet/TPT71044(絶縁CANトランシーバ).pdf（Rev.A.3）

ピン配置は ISO1044 と違う（バス側がずれる）:
  1 VCCA(+3V3) 2 TXD(PA12) 3 RXD(PA11) 4 GNDA(GND) | 5 GNDB(GND_ISO) 6 CANL 7 CANH 8 VCCB(U10の出力)
  ISO1044 は 5 CANL 6 CANH 7 GND2 8 VCC2 だった。
パッケージは本体 7.5×5.85mm・足先 11.5mm（KiCad 標準 SOIC-8_7.5x5.85mm_P1.27mm、パッドの列の中心が ±5.325mm）。

置き方: 中心を (31.4,14.0)→(31.0,14.0) にして、絶縁の隙間（x 29.6〜33.2 のベタ禁止）を本体の下に収め、
MCU 側の 1 番のパッドを C14 から離す。180° のまま（1〜4番が右＝MCU側）。
- CANL（6番）: 外側へ出して JP2 へ。D6.2 へは本体の下（絶縁側）を通して x=28.4 から入る
- CANH（7番）: 外側へ出して x=23.35 を下り、今の D6.1→JP3 の線 (y=21) に合流
- VCCB（8番）: C42 を 8 番の左下 (24.45,16.85) に置き、B.Cu の U10 出力の線はビア (26.0,16.85) で受ける
- GNDB（5番）: GND_ISO のビアを内側の上に
- MCU 側: C40 を 4 番の右 (38.1,12.8)、C39 を 1 番の下 (36.55,17.6)。PA12 は今のビア (34.9,15.2)、
  PA11 は本体の下を x=34.0 で下りて今のビア (36.9,19.1) へ
実行: KiCad の python で python tools/swap_u6_tpt71044.py [pcb]
"""
import sys
import pcbnew

P = sys.argv[1] if len(sys.argv) > 1 else "kicad/pancake.kicad_pcb"
FP_LIB = r"C:\Program Files\KiCad\10.0\share\kicad\footprints\Package_SO.pretty"
FP_NAME = "SOIC-8_7.5x5.85mm_P1.27mm"
b = pcbnew.LoadBoard(P)
mm = pcbnew.FromMM
V = lambda x, y: pcbnew.VECTOR2I(mm(x), mm(y))
N = lambda n: b.FindNet(n)

old = b.FindFootprintByReference("U6")
NET = {p.GetNumber(): p.GetNetname() for p in old.Pads()}
VCC1, TXD, RXD, GND1 = NET["1"], NET["2"], NET["3"], NET["4"]
CANL, CANH, GND2, VCC2 = NET["5"], NET["6"], NET["7"], NET["8"]
assert (GND1, GND2) == ("GND", "GND_ISO"), NET

# --- U6 の配線を消す（U6 のまわりだけ）
def near(t, box):
    x0, y0, x1, y1 = box
    for p in ((t.GetStart(), t.GetEnd()) if t.GetClass() != "PCB_VIA" else (t.GetPosition(),)):
        x, y = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    return False

KILL = {  # ネット: 消す範囲（F.Cu の線とビア。D6.2→ビア(24.5,20.5)・D6.1→JP3 の線は残す）
    CANL: (22.0, 10.0, 30.5, 17.65), CANH: (28.0, 12.5, 30.5, 17.0), GND2: (25.0, 13.5, 29.5, 15.0),
    VCC2: (24.9, 15.2, 29.5, 16.5), RXD: (32.0, 13.0, 36.0, 19.2), TXD: (33.5, 14.5, 35.0, 15.3),
    VCC1: (33.5, 13.0, 37.5, 16.5), GND1: (33.5, 10.9, 37.5, 17.5),
}
ALL = list(b.GetTracks())     # 消しながら取り直すと SWIG が壊れるので最初に一度だけ取る
DEL = []
for t in ALL:
    n = t.GetNetname()
    if t.GetClass() != "PCB_VIA" and t.GetLayer() != pcbnew.F_Cu:
        continue
    if n in KILL and near(t, KILL[n]):
        if t.GetClass() == "PCB_VIA" and n == RXD and abs(pcbnew.ToMM(t.GetPosition().x) - 36.9) < .05:
            continue                    # PA11 の B.Cu へのビアは残す
        if t.GetClass() == "PCB_VIA" and n == TXD:
            continue                    # PA12 のビア (34.9,15.2) は残す
        DEL.append(t)
# U10 出力の B.Cu の最後の曲がり (25.1,15.1)→(26.3,16.3) も消す
for t in ALL:
    if t.GetNetname() == VCC2 and t.GetClass() != "PCB_VIA" and t.GetLayer() == pcbnew.B_Cu:
        ends = {(round(pcbnew.ToMM(q.x), 1), round(pcbnew.ToMM(q.y), 1)) for q in (t.GetStart(), t.GetEnd())}
        if (26.3, 16.3) in ends:
            DEL.append(t)
# GND のつなぎのビア (38.75,14.75) は C40 の +3V3 のビアに近いので消す
for t in ALL:
    if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND":
        x, y = pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)
        if abs(x - 38.75) < .05 and abs(y - 14.75) < .05:
            DEL.append(t)
for t in DEL:
    b.Remove(t)
print("removed", len(DEL))

# --- フットプリントを差し替える
new = pcbnew.FootprintLoad(FP_LIB, FP_NAME)
new.SetFPIDAsString("Package_SO:" + FP_NAME)
new.SetReference("U6")
new.SetValue("TPT71044-SOAR")
for f in old.GetFields():
    nm = f.GetName()
    if nm in ("Reference", "Value", "Footprint") or not nm:
        continue
    new.SetField(nm, "C37730598" if nm == "LCSC" else f.GetText())
    nf = new.GetField(nm)
    if nf is not None:
        nf.SetVisible(False)
new.SetPath(old.GetPath())
new.SetAttributes(old.GetAttributes())
b.Add(new)
new.SetPosition(V(31.0, 14.0))
new.SetOrientationDegrees(180)
new.Reference().SetPosition(V(31.6, 17.85))
new.Reference().SetTextSize(old.Reference().GetTextSize())
new.Reference().SetTextThickness(old.Reference().GetTextThickness())
new.Reference().SetLayer(old.Reference().GetLayer())
new.Reference().SetVisible(old.Reference().IsVisible())
new.Value().SetVisible(False)
PIN = {"1": VCC1, "2": TXD, "3": RXD, "4": GND1, "5": GND2, "6": CANL, "7": CANH, "8": VCC2}
for p in new.Pads():
    p.SetNet(N(PIN[p.GetNumber()]))
b.Remove(old)

# --- コンデンサを移す
def move(ref, x, y, rot):
    f = b.FindFootprintByReference(ref)
    f.SetPosition(V(x, y)); f.SetOrientationDegrees(rot)
move("C40", 38.1, 12.8, 90)    # 2 番(GND)が上、1 番(+3V3)が下
move("C39", 36.55, 17.6, 0)    # 1 番(+3V3)が左。U6 の 1 番の印のシルクから離す
move("C42", 24.45, 16.85, 180)  # 1 番(VCCB)が右。U6 の本体・D6 の本体（x≥25.25, y≥17.15）に当たらない位置

# --- 配線
def trk(net, pts, w=.2, layer=pcbnew.F_Cu):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b); t.SetStart(V(x0, y0)); t.SetEnd(V(x1, y1))
        t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(N(net)); b.Add(t)
def via(net, x, y, d=.6):
    v = pcbnew.PCB_VIA(b); v.SetPosition(V(x, y)); v.SetWidth(mm(d)); v.SetDrill(mm(.3))
    v.SetNet(N(net)); b.Add(v)

X_IN, X_OUT = 26.575, 24.775          # バス側のパッドの内端・外端
Y5, Y6, Y7, Y8 = 12.095, 13.365, 14.635, 15.905
# CANL: 6 番 → 外: JP2.2 (22.0,10.6) へ、内: D6.2 へ
trk(CANL, [(25.675, Y6), (23.3, Y6), (23.3, 12.0), (22.0, 10.7)])
trk(CANL, [(25.675, Y6), (28.4, Y6), (28.4, 17.65), (27.0, 17.65)])
# CANH: 7 番 → 外を下りて D6.1 の左へ
trk(CANH, [(25.675, Y7), (23.35, Y7), (23.35, 21.0)])    # 今の D6.1→JP3 の線 (23.4,21)-(25.4,21) に合流
# VCCB: 8 番 → C42 の 1 番 → U10 出力のビア
trk(VCC2, [(24.93, Y8), (24.93, 16.85)], w=.3)
trk(VCC2, [(24.93, 16.85), (26.0, 16.85)], w=.3)
via(VCC2, 26.0, 16.85)
trk(VCC2, [(25.1, 15.1), (25.1, 16.6), (25.35, 16.85), (26.0, 16.85)], layer=pcbnew.B_Cu)
# C42 の 2 番 → GND_ISO のビア、GNDB（5 番）→ GND_ISO のビア
trk(GND2, [(23.97, 16.85), (23.97, 17.6)], w=.3)
via(GND2, 23.97, 17.6)
trk(GND2, [(25.675, Y5), (27.3, Y5), (27.3, 11.6)], w=.3)
via(GND2, 27.3, 11.6)
# MCU 側
Y4, Y3, Y2, Y1 = 12.095, 13.365, 14.635, 15.905
XL = 36.325                            # MCU 側のパッドの中心
trk(GND1, [(XL, Y4), (38.1, 12.025)], w=.3)
trk(GND1, [(38.1, 12.025), (38.1, 11.1)], w=.3)
via(GND1, 38.1, 11.1)
trk(VCC1, [(38.1, 13.575), (38.1, 14.5), (37.4, 15.2), (37.0, Y1), (XL, Y1)], w=.3)
via(VCC1, 38.1, 14.5)
trk(VCC1, [(XL, Y1), (36.07, 16.2), (36.07, 17.6)], w=.3)
trk(GND1, [(37.03, 17.6), (37.9, 16.25)], w=.3)
trk(TXD, [(XL, Y2), (35.3, Y2), (34.9, 15.035), (34.9, 15.2)])
trk(RXD, [(XL, Y3), (34.0, Y3), (34.0, 17.6), (35.5, 19.1), (36.9, 19.1)])

# C14 の部品番号が C39 に重なるので、C14 の上 (40.3,14.0) へ横向きで移す
c14 = b.FindFootprintByReference("C14").Reference()
c14.SetPosition(V(40.3, 14.0)); c14.SetTextAngleDegrees(0)
# ベタを塗り直す
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(P)
print("U6 -> TPT71044-SOAR done")
