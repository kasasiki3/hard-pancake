"""SWD（J7）まわりの配線を整える（2026-12-04、swd_boxheader_pcb.py の後に1回だけ実行）。

- 直角の角をなくす（45°で曲げる。T字の分岐も Y 字にする）
- B.Cu の SWDIO・SWCLK・NRST を交差なしで束ね、NRST が y=12.1 を横断して B.Cu のベタを割っていたのをやめる
    SWDIO: 2番 → 1・3番の間を北へ → J7 の上の辺 (y=1.6) を西へ → x=63.4 を南へ
    SWCLK: 6番 → 2列の間 (y=4.4) を西へ → x=64.6 を南へ
    NRST : 1番 → 右を下りて y=6.6 で Y 字に分かれ、西は J7 の下の辺 (y=7.0) → x=65.05 を南へ（MCU）、
           東は x=78.0 を南へ → ビア (78.0, 11.75) → SW1 の右上
- J7 まわりに今日置いた DEAD_CU（浮いたベタの削除）を外して塗り直す。あとで remove_dead_copper.py を回し直す
"""
import json
import sys

import pcbnew

PATH = sys.argv[1]
DEAD_NEW = sys.argv[2]   # 今日追加した DEAD_CU の (層, x, y) の一覧（JSON）
b = pcbnew.LoadBoard(PATH)
MM, mm = pcbnew.FromMM, pcbnew.ToMM
V = lambda x, y: pcbnew.VECTOR2I(MM(x), MM(y))
F, B = pcbnew.F_Cu, pcbnew.B_Cu
TRACKS = list(b.Tracks())
REMOVED = []   # 消した物の参照を持つ（捨てると以降の GetStart が型を失う、KiCad 10 の SWIG）


def near(p, q, tol=0.02):
    return abs(mm(p.x) - q[0]) < tol and abs(mm(p.y) - q[1]) < tol


def del_track(a, c):
    hit = [i for i, t in enumerate(TRACKS) if t.GetClass() == "PCB_TRACK"
           and ((near(t.GetStart(), a) and near(t.GetEnd(), c)) or (near(t.GetStart(), c) and near(t.GetEnd(), a)))]
    assert len(hit) == 1, (a, c, len(hit))
    REMOVED.append(TRACKS.pop(hit[0])); b.Remove(REMOVED[-1])


def del_via(x, y):
    hit = [i for i, t in enumerate(TRACKS) if t.GetClass() == "PCB_VIA" and near(t.GetPosition(), (x, y))]
    assert len(hit) == 1, (x, y)
    REMOVED.append(TRACKS.pop(hit[0])); b.Remove(REMOVED[-1])


def path(pts, w, layer, n):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(V(x1, y1)); t.SetEnd(V(x2, y2)); t.SetWidth(MM(w)); t.SetLayer(layer); t.SetNet(n)
        b.Add(t)


def via(x, y, n):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(V(x, y)); v.SetWidth(MM(0.5)); v.SetDrill(MM(0.3)); v.SetNet(n)
    v.SetLayerPair(F, B)
    b.Add(v)


def chain(pts):
    for a, c in zip(pts, pts[1:]):
        del_track(a, c)


# ---- 前回引いた線を消す ----
chain([(76.41, 5.67), (75.14, 4.4), (64.9, 4.4), (63.4, 5.9), (63.4, 8.4)])                      # SWDIO
chain([(71.33, 5.67), (70.0, 7.0), (67.6, 7.0), (64.6, 10.0), (64.6, 10.61)])                    # SWCLK
chain([(76.41, 3.13), (77.6, 3.13), (77.6, 11.6), (77.1, 12.1), (65.05, 12.1), (65.05, 17.76)])  # NRST
chain([(63.8, 19.0), (64.0, 18.8)])                    # NRST の U3 側のビアの行き止まりの切れ端（前からあった）
chain([(63.8, 19.0), (63.807, 19.0), (65.05, 17.757)])  # 同じビアから幹への線（0.007mm の継ぎ目つき）は引き直す
chain([(71.6, 12.1), (72.22, 12.72), (72.65, 12.72)])
del_via(71.6, 12.1)
chain([(78.65, 16.48), (78.65, 17.5)])                                                          # SW1 の GND
del_via(78.65, 17.5)

n_dio = b.FindNet("Net-(J7-Pin_2)")
n_clk = b.FindNet("Net-(J7-Pin_6)")
n_rst = b.FindNet("/制御 (MCU・CAN・エンコーダ)/NRST")
n_gnd = b.FindNet("GND")

# ---- 引き直す ----
path([(76.41, 5.67), (75.14, 4.4), (75.14, 2.0), (74.74, 1.6), (65.0, 1.6), (63.4, 3.2), (63.4, 8.4)], 0.2, B, n_dio)
path([(71.33, 5.67), (70.06, 4.4), (65.2, 4.4), (64.6, 5.0), (64.6, 10.61)], 0.2, B, n_clk)
path([(76.41, 3.13), (77.6, 4.32), (77.6, 6.6)], 0.2, B, n_rst)
path([(77.6, 6.6), (77.2, 7.0), (66.6, 7.0), (65.05, 8.55), (65.05, 17.75), (63.8, 19.0)], 0.2, B, n_rst)  # 西へ（MCU のビア (63.8, 19.0)）
path([(77.6, 6.6), (78.0, 7.0), (78.0, 11.75)], 0.2, B, n_rst)                                 # 東へ（SW1）
via(78.0, 11.75, n_rst)
path([(78.0, 11.75), (78.65, 12.4), (78.65, 12.72)], 0.2, F, n_rst)
path([(78.65, 16.48), (78.9, 16.73), (78.9, 17.6)], 0.25, F, n_gnd)
via(78.9, 17.6, n_gnd)


# ---- J7 まわりに今日置いた DEAD_CU を外す（線が変わったので判定し直す）----
new = {(l, x, y) for l, x, y in json.load(open(DEAD_NEW, encoding="utf-8"))}
cnt = 0
for z in list(b.Zones()):
    if z.GetIsRuleArea() and z.GetZoneName().startswith("DEAD_CU"):
        c = z.GetBoundingBox().GetCenter()
        key = (b.GetLayerName(z.GetFirstLayer()), round(mm(c.x), 1), round(mm(c.y), 1))
        if key in new and 55 < key[1] < 85 and key[2] < 14:
            REMOVED.append(z); b.Remove(z); cnt += 1
print("DEAD_CU removed", cnt)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PATH)
