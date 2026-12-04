"""J7（SWD）を JST PH 5ピン → 2x5 ボックスヘッダ（XFCN BH254V-10P, C492442）に替える基板の書き換え（2026-12-04）。

並びは ST-Link V2 互換品と同じ（1 NRST, 2 SWDIO, 3/4 GND, 6 SWCLK, 9/10 SWD_5V, 5/7/8 未接続）で、
フラットケーブル1本で1対1につなぐ。回路図は tools/swd_boxheader_sch.py。

- J7 は上端に横置き（270°、1番 (76.41, 3.13)、本体 x=61.1〜81.6, y=-0.1〜8.9。R5・R6 とコートヤードを重ねないため 0.1mm はみ出す）
- SW1（RESET）を (75.65, 14.6) へ、LED（D4・D5）と R20 を 0.8mm 下げ、R19 を (72.2, 11.2) へ
- 配線: SWD_5V は F.Cu で 10番へ、SWDIO は B.Cu でピンの2列の間を通して左へ、SWCLK は B.Cu で下へ、
  NRST は B.Cu で右から下りて y=12.1 を西へ（SW1 へはビア (71.6, 12.1)）、MCU 側の既存の線 x=65.05 につなぐ
"""
import sys
import pcbnew

PATH = sys.argv[1] if len(sys.argv) > 1 else "kicad/pancake.kicad_pcb"
b = pcbnew.LoadBoard(PATH)
MM = pcbnew.FromMM
mm = pcbnew.ToMM
V = lambda x, y: pcbnew.VECTOR2I(MM(x), MM(y))

CTRL = "/制御 (MCU・CAN・エンコーダ)/"


def net(name):
    n = b.FindNet(name)
    if n is None:
        n = pcbnew.NETINFO_ITEM(b, name)
        b.Add(n)
    return n


def rename(old, new):
    """old の網にある線・ビア・パッド・ゾーンを new の網へ移す"""
    o = b.FindNet(old)
    assert o is not None, old
    n = net(new)
    for t in TRACKS:
        if t.GetNetCode() == o.GetNetCode():
            t.SetNet(n)
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetCode() == o.GetNetCode():
                p.SetNet(n)
    for z in b.Zones():
        if z.GetNetCode() == o.GetNetCode():
            z.SetNet(n)
    return n


TRACKS = list(b.Tracks())
REMOVED = []  # 消した物の Python 側の参照を最後まで持つ（捨てると以降の GetStart が型を失う、KiCad 10 の SWIG）


def seg_match(t, a, c, tol=0.02):
    s, e = t.GetStart(), t.GetEnd()
    f = lambda p, q: abs(mm(p.x) - q[0]) < tol and abs(mm(p.y) - q[1]) < tol
    return (f(s, a) and f(e, c)) or (f(s, c) and f(e, a))


def del_track(a, c):
    hit = [i for i, t in enumerate(TRACKS) if t.GetClass() == "PCB_TRACK" and seg_match(t, a, c)]
    assert len(hit) == 1, (a, c, len(hit))
    REMOVED.append(TRACKS.pop(hit[0])); b.Remove(REMOVED[-1])


def del_via(x, y):
    hit = [i for i, t in enumerate(TRACKS) if t.GetClass() == "PCB_VIA"
           and abs(mm(t.GetPosition().x) - x) < 0.02 and abs(mm(t.GetPosition().y) - y) < 0.02]
    assert len(hit) == 1, (x, y)
    REMOVED.append(TRACKS.pop(hit[0])); b.Remove(REMOVED[-1])


def track(pts, w, layer, n):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(V(x1, y1)); t.SetEnd(V(x2, y2))
        t.SetWidth(MM(w)); t.SetLayer(layer); t.SetNet(n)
        b.Add(t)


def via(x, y, n):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(V(x, y)); v.SetWidth(MM(0.5)); v.SetDrill(MM(0.3)); v.SetNet(n)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    b.Add(v)


def move(ref, x, y):
    b.FindFootprintByReference(ref).SetPosition(V(x, y))


F, B = pcbnew.F_Cu, pcbnew.B_Cu

# ---- 古い配線を消す ----
for a, c in [((71.2, 4.9), (70.9, 4.9)), ((73.58, 2.52), (71.2, 4.9)), ((77.0, 2.5), (82.8, 2.5)),
             ((76.9, 2.52), (73.58, 2.52)),                                   # NRST（旧J7→SW1）
             ((65.05, 10.65), (70.8, 4.9)), ((65.05, 17.76), (65.05, 10.65)),  # NRST（B.Cu）
             ((66.8, 5.0), (63.4, 8.4)),                                       # SWDIO
             ((64.6, 10.61), (68.8, 6.41)), ((68.8, 6.41), (68.8, 5.0)),        # SWCLK
             ((64.7, 4.9), (64.0, 5.6)),                                       # SWD_5V
             ((76.9, 6.2), (76.9, 5.3)), ((82.9, 6.2), (82.9, 5.3)),            # SW1 の GND
             ((78.0, 9.3), (78.0, 8.3)), ((81.8, 9.3), (81.8, 8.3)),            # D5・D4 の GND
             ((76.3, 9.4), (74.8, 9.4)),                                       # D5-A
             ((77.3, 10.5), (75.2, 10.5)), ((79.8, 9.4), (78.8, 10.4)), ((80.1, 9.4), (79.8, 9.4)),
             ((77.4, 10.4), (77.3, 10.5)), ((78.8, 10.4), (77.4, 10.4)), ((75.2, 10.5), (74.8, 10.9)),  # D4-A
             ((70.8, 13.9), (73.7, 11.0)),                                     # PB9
             ((72.4, 8.2), (73.6, 9.4))]:                                      # PB10
    del_track(a, c)
for x, y in [(76.9, 5.3), (82.9, 5.3), (78.0, 8.3)]:
    del_via(x, y)

# ---- 網の名前を回路図に合わせる ----
n_nrst = rename("Net-(J7-Pin_4)", CTRL + "NRST")
n_clk = rename("Net-(J7-Pin_3)", "Net-(J7-Pin_6)")
n_dio = b.FindNet("Net-(J7-Pin_2)")
n_5v = b.FindNet(CTRL + "SWD_5V")
n_gnd = b.FindNet("GND")

# ---- 古いシルク（J7 のピン名）を消す ----
for d in list(b.GetDrawings()):
    if d.GetClass() == "PCB_TEXT":
        x, y = mm(d.GetPosition().x), mm(d.GetPosition().y)
        if 61 < x < 73.5 and y < 2.5 and d.GetText() in ("SWD", "5", "D", "C", "R", "G"):
            REMOVED.append(d); b.Remove(d)
        elif d.GetText() in ("1", "2") and abs(y - 10.9) < 0.05 and min(abs(x - 77.2), abs(x - 81.0)) < 0.05:
            # LED の番号: 1 は D5 の左（R20 との間）、2 は D4 の右（D5・D4 の間は 1.4mm で入らない）
            d.SetPosition(V(75.65 if d.GetText() == "1" else 83.05, 10.2)); d.SetTextSize(V(0.8, 0.8))
        elif d.GetText() == "RESET" and abs(x - 79.9) < 0.05:
            d.SetPosition(V(71.0, 14.6)); d.SetTextAngleDegrees(90)

# ---- J7 を差し替える ----
old = b.FindFootprintByReference("J7")
new = pcbnew.FootprintLoad("C:/Program Files/KiCad/10.0/share/kicad/footprints/Connector_IDC.pretty",
                           "IDC-Header_2x05_P2.54mm_Vertical")
new.SetFPIDAsString("Connector_IDC:IDC-Header_2x05_P2.54mm_Vertical")
new.SetPath(old.GetPath())
new.SetReference("J7"); new.SetValue("SWD")
new.Reference().SetVisible(False)
new.SetField("MPN", "BH254V-10P"); new.SetField("LCSC", "C492442")
for k in ("MPN", "LCSC"):
    new.GetField(k).SetVisible(False)
REMOVED.append(old); b.Remove(old)
b.Add(new)
new.SetOrientationDegrees(270)
new.SetPosition(V(76.41, 3.13))
# ライブラリのシルクは上の辺と1番の三角が基板の外（y<0）に出るので、上の辺と三角を消し、縦の線は y=0.3 から始める
for g in list(new.GraphicalItems()):
    if g.GetLayer() != pcbnew.F_SilkS or g.GetClass() == "PCB_TEXT":
        continue
    s_, e_ = g.GetStart(), g.GetEnd()
    if mm(max(s_.y, e_.y)) < 0.0:
        REMOVED.append(g); new.Remove(g)
    elif mm(min(s_.y, e_.y)) < 0.0:
        if s_.y < e_.y: g.SetStart(V(mm(s_.x), 0.3))
        else: g.SetEnd(V(mm(e_.x), 0.3))
pad_net = {"1": n_nrst, "2": n_dio, "3": n_gnd, "4": n_gnd, "6": n_clk, "9": n_5v, "10": n_5v}
for p in new.Pads():
    k = p.GetNumber()
    p.SetNet(pad_net[k] if k in pad_net else net(f"unconnected-(J7-Pin_{k}-Pad{k})"))

# ---- 部品を動かす ----
move("SW1", 75.65, 14.6)
move("D5", 77.2, 10.2); move("D4", 81.0, 10.2); move("R20", 74.2, 10.2); move("R19", 72.2, 11.2)

# ---- 新しい配線 ----
# SWD_5V（F.Cu 0.4）: 既存の線の先 (64.0, 5.6) → 10番、9番と10番をつなぐ
track([(64.0, 5.6), (66.25, 5.67)], 0.4, F, n_5v)
track([(66.25, 5.67), (66.25, 3.13)], 0.4, F, n_5v)
# SWDIO（B.Cu）: 2番 → 2列の間（y=4.4）を左へ → (63.4, 8.4) の既存の線
track([(76.41, 5.67), (75.14, 4.4), (64.9, 4.4), (63.4, 5.9), (63.4, 8.4)], 0.2, B, n_dio)
# SWCLK（B.Cu）: 6番 → 下へ → (64.6, 10.61) の既存の線
track([(71.33, 5.67), (70.0, 7.0), (67.6, 7.0), (64.6, 10.0), (64.6, 10.61)], 0.2, B, n_clk)
# NRST（B.Cu）: 1番 → 右 → 下 → y=12.1 を西へ → MCU 側の x=65.05
track([(76.41, 3.13), (77.6, 3.13), (77.6, 11.6), (77.1, 12.1), (65.05, 12.1), (65.05, 17.76)], 0.2, B, n_nrst)
via(71.6, 12.1, n_nrst)
track([(71.6, 12.1), (72.22, 12.72), (72.65, 12.72)], 0.2, F, n_nrst)   # ビア → SW1 の左上
track([(72.65, 12.72), (78.65, 12.72)], 0.2, F, n_nrst)                 # SW1 の 1番どうし
track([(72.65, 16.48), (78.65, 16.48)], 0.25, F, n_gnd)                 # SW1 の 2番（GND）どうし
track([(78.65, 16.48), (78.65, 17.5)], 0.25, F, n_gnd)
via(78.65, 17.5, n_gnd)
# LED
n_pb10 = b.FindNet("Net-(U3-PB10)"); n_pb9 = b.FindNet("Net-(U3-PB9)")
n_d5a = b.FindNet("Net-(D5-A)"); n_d4a = b.FindNet("Net-(D4-A)")
track([(72.4, 8.2), (73.69, 9.49), (73.69, 10.2)], 0.2, F, n_pb10)
track([(74.71, 10.2), (76.41, 10.2)], 0.2, F, n_d5a)
track([(70.8, 13.9), (70.8, 12.09), (71.69, 11.2)], 0.2, F, n_pb9)
track([(72.71, 11.2), (79.2, 11.2), (80.21, 10.19)], 0.2, F, n_d4a)
track([(77.99, 10.2), (78.7, 9.49), (78.7, 8.7)], 0.25, F, n_gnd)       # D5 の GND
via(78.7, 8.7, n_gnd)
track([(81.79, 10.2), (81.8, 8.3)], 0.25, F, n_gnd)                     # D4 の GND（ビア (81.8, 8.3) はそのまま）

# ---- 裏のシルク: J7 のピン名（表は本体で隠れる）----
def btext(s, x, y):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(s); t.SetLayer(pcbnew.B_SilkS); t.SetPosition(V(x, y))
    t.SetTextSize(V(1.0, 1.0)); t.SetTextThickness(MM(0.15)); t.SetMirrored(True)
    b.Add(t)
for s, x in (("R", 76.41), ("G", 73.87), ("5", 66.25)):
    btext(s, x, 1.3)
for s, x in (("D", 76.41), ("G", 73.87), ("C", 71.33), ("5", 66.25)):
    btext(s, x, 7.5)
btext("SWD", 63.2, 1.3)
t1 = pcbnew.PCB_TEXT(b)   # 表の 1 番の印（本体の右、ライブラリの三角は基板の外なので消した）
t1.SetText("1"); t1.SetLayer(pcbnew.F_SilkS); t1.SetPosition(V(82.6, 3.13))
t1.SetTextSize(V(0.8, 0.8)); t1.SetTextThickness(MM(0.15)); b.Add(t1)

pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PATH)
for p in new.Pads():
    print(p.GetNumber(), p.GetNetname(), round(mm(p.GetPosition().x), 2), round(mm(p.GetPosition().y), 2))
bb = new.GetCourtyard(pcbnew.F_CrtYd).BBox()
print("J7 courtyard", mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom()))
