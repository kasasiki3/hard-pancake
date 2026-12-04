"""固いパンケーキ: 基板ジェネレータ（KiCad 10付属のpythonで実行）。

実行順（Gitルートで）:
  kicad-cli sch export netlist kicad/pancake.kicad_sch -o tools/build/n.net
  <KiCad>/bin/python tools/gen_pcb.py place     配置・銅箔・ビア → build/placed.kicad_pcb, build/geo.json
  python tools/route_pcb.py                     自動配線 → build/routes<乱数の種>.json。採用したものを tools/routes.json に置く（81mm版まで）
  <KiCad>/bin/python tools/gen_pcb.py finish    配線を入れてゾーン充填 → kicad/pancake.kicad_pcb（81mm版まで）
  92mm版（2026-11-26〜）は finish の代わりに:
  <KiCad>/bin/python tools/fr_route.py base     81mm版の配線(tools/routes_81.json)を固定で入れる（J5・J6・C49・C50のネットは除く）
  <KiCad>/bin/python tools/route_enc.py         エンコーダ端子の8本を引く → build/routes_enc.json
  <KiCad>/bin/python tools/fr_route.py final    足してゾーン充填 → kicad/pancake.kicad_pcb
  エンコーダ周りの配置換え（2026-11-26 夜〜）は fr_route.py の代わりに:
  <KiCad>/bin/python tools/route_ctrl.py        92mm版の配線(tools/routes_92.json)を固定で入れ、動かした部品のネットだけ引き直す → kicad/pancake.kicad_pcb
"""
import json
import math
import os
import sys

import pcbnew
from pcbnew import B_Cu, F_Cu, In1_Cu, In2_Cu
from shapely.geometry import Point, Polygon

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import find, first, parse  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "tools", "build")
OUT = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
FPLIB = "C:/Program Files/KiCad/10.0/share/kicad/footprints/"
W, H = 92.0, 73.0    # 2026-11-26 81→92mm、2026-11-29 68→73mm（U2下にD7〜D9直置きの空き+5mm）
DY = 5.0    # パワー段（C1〜C3・XT60・VBUSバー・FET・モーターパッド）を下へずらす量
CR = 4.5    # 角の丸み。moteusと同じく取付穴の中心と同心にする
# 相の中心。2026-11-26 高側・低側を横に並べる配置に変え、A–Bの間に2つのシャントのGND端が来るのでAを2mm左へ
COLS = {"A": 20.8, "B": 40.2, "C": 57.6}
# DRVからの束（ゲート・検出線）が下りてくる位置の基準（81mm版の相の中心、y=39で前の配線とつながる）
LANE = {"A": 22.8, "B": 40.2, "C": 57.6}
# Bは束の並びがA・Cと左右逆なので、配置も左右反転する（低側が左、シャントが左）
MIRROR = {"A": 1, "B": -1, "C": 1}
# シャント（RLM25、専用ランド 3.1×4.0mm・中心間4.4mm）の中心の、相の中心からの距離（2026-11-28 5.8→5.7。
# A相とB相のGND側のパッドが向き合うので、外形（余白0.15mm）が重ならないよう各相のFET側へ0.1mm寄せた）。
# パッド1（SP、低側のソースの上）の内側の縁は SX-0.65、パッド2（GND）の内側の縁は SX+0.65
SX = 5.7
RP_Q = (11.9, 66.1)    # 逆接保護のFET（Q7）の中心（2026-11-29）。ドレインのパッドは x 9.62〜14.18、y 63.33〜67.38、ピンは y=68.85
RP_DRAIN = (9.62, 63.33, 14.18, 67.38)
# ドレインのパッドの実際の形（耳つき）。上の2つの耳 x 9.62〜10.37・13.43〜14.18 が y=62.85 まで、左右の耳 y 66.05〜66.96 が x 9.125〜14.675 まで出る。
# 矩形 RP_DRAIN だけで離すと耳にかかるビアが4本できていた（査読r1130の#4、2026-12-01）
DRAIN_POLY = [(9.62, 66.052), (9.62, 62.852), (10.37, 62.852), (10.37, 63.327), (13.43, 63.327), (13.43, 62.852), (14.18, 62.852),
              (14.18, 66.052), (14.675, 66.052), (14.675, 66.957), (14.18, 66.957), (14.18, 67.382), (9.62, 67.382), (9.62, 66.957),
              (9.125, 66.957), (9.125, 66.052)]
CAPX = (31.5, 48.9, 66.3)    # 電解は相の間
OFF = [0, 0]
MM = pcbnew.FromMM


def V(x, y):
    return pcbnew.VECTOR2I(MM(x), MM(y))


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


# 絶縁の島（GND_ISO側）と、それ以外の銅箔の範囲。間は3mm以上あける
# 右上のねじ穴の周りは、ねじ経由で島とつながらないように銅を置かない
# 2026-12-02 RJ45を7810-8P8C（幅16.70mm）へ変更したのに合わせ、ISO下端38→41・MAIN左端41.4→46.2（VBUSバー46.7の直上）へ広げ絶縁距離を確保
ISO = [(10.5, .5), (29.5, .5), (29.5, 27), (16, 27), (16, 41), (.5, 41), (.5, 10.5), (10.5, 10.5)]
# 外形の丸みに沿った角（中心は取付穴、半径はCR-端からの距離）
def arc(cx, cy, r, a0):
    return [(cx + r * math.cos(math.radians(a0 + 10 * k)), cy + r * math.sin(math.radians(a0 + 10 * k))) for k in range(10)]


MAIN = [(33.3, .55)] + arc(W - CR, CR, CR - .55, 270) + arc(W - CR, H - CR, CR - .55, 0) + arc(CR, H - CR, CR - .55, 90) + [
    (.55, 46.2), (19.4, 46.2), (19.4, 30.4), (33.3, 30.4)]
P3V3 = [(33.8, 1), (W - 4.8, 1), (W - 1, 5), (W - 1, H - 5), (W - 4.8, H - 1), (64.6, H - 1), (64.6, 50 + DY), (66.2, 50 + DY), (66.2, 45 + DY), (71.2, 45 + DY), (71.2, 27.6), (43, 27.6),
        (43, 16.4), (33.8, 16.4)]
VBUS_IN2 = [(33.6, 17), (42.4, 17), (42.4, 27), (41, 27), (41, 36 + DY), (70.6, 36 + DY), (70.6, 44.2 + DY), (65.4, 44.2 + DY), (65.4, 49.2 + DY), (11, 49.2 + DY), (11, 48.4 + DY), (.8, 48.4 + DY), (.8, 41.8 + DY), (19.8, 41.8 + DY),
            (19.8, 31 + DY), (33.6, 31 + DY)]
GND_IN2 = [(.8, 49 + DY), (10.4, 49 + DY), (10.4, 49.7 + DY), (64, 49.7 + DY), (64, H - .8)] + arc(CR, H - CR, CR - .8, 90)

# テストポイントの名前の位置（パッドの中心からのずれ、mm）。パッドにも他のシルクにも重ならない最も近い所を探した（2026-11-29）。
# ゲート（TP1・2・4・5・7・8）は裏面の部品なので、名前も裏面のシルク
TPOFF = {"TP16": (0, -1.8), "TP13": (0, 1.8), "TP18": (0, -1.8), "TP17": (-1.8, 0), "TP19": (2.4, 0.6),
         "TP1": (0, -1.8), "TP2": (0, -1.8), "TP4": (0, -1.8), "TP5": (0, -1.8), "TP7": (0, -1.8), "TP8": (0, -1.8),
         "TP3": (0, 1.8), "TP6": (0, 1.8), "TP9": (0, 1.8)}
# 部品: ref -> (x, y, 回転)
PLACE = {
    "J1": (7.6, 52.8 + DY, 90),
    # 2026-11-29 逆接保護（GND側のNチャネルFET）。XT60の−（BATT-）の下、取付穴H3と相Aのモーターパッドの間。
    # ドレイン（裏のパッド）を上（XT60の−）へ、ピンを下へ。ゲート（4番）は右端で、その右にツェナー（D10）、下に100k（R40、VBUSから）
    "Q7": (RP_Q[0], RP_Q[1], 90),
    "D10": (16.2, 66.9, 90),      # 1番（K＝ゲート）が下、2番（A＝GND）が上
    "R40": (15.3, 70.3, 0),       # 1番（VBUS）が左、2番（ゲート）が右
    "D1": (22.7, 33.8 + DY, 90),
    # 2026-11-28 37→36.7。極性の「+」のシルクの下端（y=43.9）が、専用ランドで上へ広がったR11のパッド2（上端43.8）にかかるため
    "C1": (31.5, 36.7 + DY, 90),
    "C2": (48.9, 37 + DY, 90),
    "C3": (66.3, 37 + DY, 90),
    "H1": (4.5, 4.5, 0),
    "H2": (W - 4.5, 4.5, 0),
    "H3": (4.5, H - 4.5, 0),
    "H4": (W - 4.5, H - 4.5, 0),
    # 2026-12-02 RJ45を秋月7810-8P8Cへ変更（前面8.50mm・幅16.70mm・シールド足あり、中心間隔18.70mm）
    "J8": (8.5, 16.7, -90),
    "J9": (8.5, 35.4, -90),
    "J5": (W - 4.4, 36.0, 270),    # ENC1（下）
    "J6": (W - 4.4, 12.0, 270),    # ENC2（上、バッファU7〜U9の横）
    # 端子VCCの1µF。1番ピン(VCC)と2番(GND)の左横
    "C49": (W - 10.6, 37.25, 270),
    "C50": (W - 10.6, 13.25, 270),
    # 各端子の左に「ESD → 直列抵抗」を信号の行に合わせて並べ、電源ジャンパは1番ピン(VCC)の横（2026-11-26）
    "U4": (80.7, 45.6, 270),
    "R23": (77.5, 43.8, 0),
    "R22": (77.5, 46.0, 0),
    "R21": (77.5, 48.2, 0),
    "U5": (80.7, 21.6, 90),
    "R26": (77.5, 19.3, 0),
    "R24": (77.5, 21.6, 0),
    "R25": (77.5, 23.9, 0),
    # 2026-12-01 バッファの入力のプルアップ10kΩ（査読r1130の#7）。R25の下の空き、上が+5V（1番）
    "R41": (77.0, 27.3, 90),
    "R42": (78.2, 27.3, 90),
    "R43": (79.4, 27.3, 90),
    # バッファは入力を右（端子側）・出力を左（MCU側）に向け、上からJ6の4・5・6番の順
    "U7": (73.4, 23.5, 180),
    "U8": (73.4, 27.1, 180),
    "U9": (73.4, 19.9, 180),
    "C48": (70.75, 22.8, 90),
    "C14": (39.05, 17.4, 90),
    "R10": (38.3, 21.4, 180),
    "R9": (38.3, 20.35, 0),
    # nSHDNのプルアップ（2026-11-28）。C14・D3・U2の間の空き（48番の真上）。下の端子(VBUS)はC14→47番(VIN)のVBUSの帯に乗せ、
    # 帯（降圧の入力ループ）を切らない。nSHDN側は48番まで迷路法で引く（100kΩでVBUSへ引くので線の長さは効かない）
    "R39": (41.32, 18.88, 90),
    "D3": (44.3, 16.05, 180),
    "L1": (47.7, 10.9, 0),
    "C18": (53.5, 10.9, 0),
    "C13": (35.5, 28.75, 180),
    # 2026-12-01 査読r1130の#3: VDRAINの取り出しをVBUSバーの途中(35.5, 45.7)からC2の＋パッドの上端へ。XT60からB・C相へ流れる電流が
    # NT7→高側ドレインの間を通らない所にし、VDS監視に足される銅箔の降下を C 0.98→0.20mΩ・B 0.78→0.13mΩ に（work_opus/vds_tap_alt.py）
    "NT7": (48.9, 38.25 + DY, -90),
    "D2": (49.4, 3.8, 0),
    "C4": (52.7, 3.8, -90),
    "U1": (55.8, 3.8, 0),
    "C5": (59.1, 3.8, -90),
    "J7": (64.8, 4.9, 0),
    # リセットとLEDは上辺（エンコーダのケーブルの陰にしない）
    "SW1": (79.9, 4.4, 0),
    "D4": (81.0, 9.4, 180),
    "R19": (74.2, 10.9, 0),
    "D5": (77.2, 9.4, 180),
    "R20": (74.2, 9.4, 0),
    "TP17": (56.8, 7.4, 0),
    "TP18": (45.8, 3.4, 0),
    "TP19": (57.6, 34, 0),
    "TP16": (17.4, 42.7 + DY, 0),
    # 2026-11-29 DRVの下をGLxのショットキー（D7〜D9）に空けるため、VCPのテストポイントは左（C15の左）へ
    "TP13": (33.6, 25.2, 0),
    # GLx–PGNDのショットキー RB160M-30（SOD-123）。基板を縦+5mm（H=73mm）にしてパワー段を下げ、3相すべてU2のピン直下に置く（2026-11-29）
    "D7": (35.6, 32.7, 0),      # A: U2左下、GLAのピン10直下（カソード左 (33.95, 32.7)、本線直通り）
    "D8": (40.7, 30.4, 180),    # B: U2真下、GLBのピン15直下（カソード右 (42.35, 30.4)）
    "D9": (48.0, 32.4, 0),      # C: U2右下、GLCのピン20直下（カソード左 (46.35, 32.4)）
    "TP10": (54.6, 29.2, 0),
    "TP11": (57.2, 29.2, 0),
    "TP12": (59.8, 29.2, 0),
    "TP15": (62.4, 29.2, 0),
    "TP14": (65.0, 29.2, 0),
    "TP20": (67.6, 29.2, 0),
    "U2": (44.05, 24.05, 0),
    "C10": (50.6, 20.8, -90),
    "C11": (50.8, 27.3, 0),
    "R7": (50.8, 24.2, 0),
    "R8": (50.8, 23, 0),
    "R3": (50.8, 25.4, 180),
    "C16": (36.4, 22.1, 90),
    "C15": (36.3, 24.4, 180),
    "C12": (36.4, 26.25, 180),
    "C17": (43.55, 18.85, 90),
    "U3": (61.05, 19.05, -180),
    "Y1": (68.7, 19.5, 90),
    "C35": (69.3, 23.0, -90),
    "C36": (68.1, 16.4, 90),
    "C28": (67.0, 23.2, -90),
    "C29": (63.7, 25.0, -180),
    "C30": (55.2, 21.5, 90),
    "C32": (58.5, 13.0, 0),
    "C34": (60.5, 13.0, 0),
    "C33": (59.5, 11.0, 0),
    "C31": (59.1, 9.0, 0),
    "C7": (67.0, 14.3, 90),
    "R4": (67.0, 12.2, -90),
    "C6": (68.4, 14.3, 90),
    "R2": (68.4, 12.2, -90),
    # 分圧の上側はVBUSバーの右端の下に置き、VBUSを制御部へ引き回さない（VBUS_SENSEだけを送る）
    "R1": (70.0, 45.8 + DY, -90),
    "C8": (63.5, 12.6, 90),
    "R5": (63.5, 10.4, -90),
    "C9": (62.3, 12.6, 90),
    "R6": (62.3, 10.4, -90),
    "R18": (61.9, 25.4, 90),
    "C37": (67.0, 26.4, -90),
    "R17": (57, 27.4, 0),
    "U6": (31.0, 14.0, -180),    # 2026-12-04 TPT71044（WSOP-8 幅広）にして 31.4→31.0。配線とまわりの部品は tools/swap_u6_tpt71044.py
    # 2026-11-29 U6をCA-IS2062A（LGA）→ISO1044BDR（SOIC-8、同じ中心・180°で1〜4番がマイコン側）。C38は欠番、C39・C40はVCC1(+3V3)
    "C39": (35.6, 15.3, 90),     # VCC1（1番、y=15.9）のすぐ横
    "C40": (37.0, 12.8, 90),
    # CAN側の5V: バスの12V → U10（L78M05、DPAK）→ VCC2（8番）。U10は島の上の空き、タブ（GND_ISO）を島のベタへ全面接続して放熱
    "U10": (16.9, 4.4, 180),     # 1番（IN）が右下 (21.94, 6.68)、3番（OUT）が右上 (21.94, 2.12)、タブは x 12.44〜18.84・y 1.5〜7.3
    "C41": (25.4, 2.1, 0),       # 出力 10µF（1番＝VCC2側が左）
    "C43": (25.1, 6.7, 0),       # 入力 1µF 50V（1番＝12V側が左）
    "C42": (26.8, 15.0, 90),     # VCC2（8番、y=15.9）の100nF
    "D6": (25.9, 18.6, -180),    # 2026-11-29 17.8→18.6（ISO1044のSOIC-8の外形に重なるため）
    # 2026-11-29 はんだジャンパ→2.54mmピンヘッダ（手はんだ）。位置は1番ピン、1番が左で右へ並ぶ。
    # JP3・JP4（CAN1/CAN2、3ピン）は左がCAN1・右がCAN2、JP1・JP2は終端
    "JP1": (19.5, 18.8, 90),
    "JP2": (19.5, 10.6, 90),
    "JP3": (19.5, 22.5, 90),
    "JP4": (19.5, 26.1, 90),
    "R27": (21.4, 16.0, 90),
    "R28": (21.4, 13.6, 90),
    "R29": (20.2, 16.0, 90),
    "R30": (20.2, 13.6, 90),
    "C44": (22.7, 14.6, 90),
}
# 相ごとの配置（2026-11-26 寄生インダクタンスを最小にする配置）。高側と低側のFETを横に並べ、
# 上の真ん中にC45（VBUS–SP）を渡して「C45→高側→SH→低側→SP→C45」のループをFETの外形まで小さくする。
# シャントは低側のソースの上に横向き、GND端は真下のビアで内層へ。スナバはFETの外側に縦、NTCは2つのFETの間の下（SHの上）
NTC_REF = {"A": "TH2", "B": "TH3", "C": "TH1"}
# 検出線の取り出し（2026-11-28 査読r1128の#2）。仕様書p.3の図のとおり、各パッドの内側の縁（隙間の側）の、パッドの高さの真ん中（y=45.8）から取る。
# ネットタイ（0.5mmの丸パッド2つ、中心間1mm）のシャント側（2番）をパッドの縁に0.1mm重ね（中心が縁から0.1mm内側）、
# 検出側（1番）を45°で隙間へ出す。SPとSNの検出側は上下に分け、ビアは隙間の上（y=44.35）と下（47.25）、パッドから0.4mm。
# 上へ出すのは、裏面で束のレーンへ先に曲がる方（A・CはSP、BはSN）
SENSE_Y, VIA_UP, VIA_DN = 45.8, 44.35, 47.25


def NT_PINS(X, sx):
    """[(SPの2番, SPの1番), (SNの2番, SNの1番)] の座標"""
    k = .5 ** .5
    u = 1 if sx > 0 else -1    # +1: SPが上
    sp = ((X(SX - .75), SENSE_Y), (X(SX - .75 + k), SENSE_Y - k * u))
    sn = ((X(SX + .75), SENSE_Y), (X(SX + .75 - k), SENSE_Y + k * u))
    return sp, sn


def nt_place(p2, p1):
    """2番が p2、1番が p1 に来る (x, y, 回転)。ネットタイの1番は (-0.5, 0)"""
    cx, cy = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
    return (round(cx, 4), round(cy, 4), round(math.degrees(math.atan2(p1[1] - cy, -(p1[0] - cx))), 3))


for i, (ph, c) in enumerate(COLS.items()):
    n = lambda p, base, step: p + str(base + step * i)
    sx, L = MIRROR[ph], LANE[ph]
    X = lambda d: round(c + sx * d, 3)
    PLACE.update({
        n("Q", 1, 2): (X(-3.15), 52.7 + DY, 90), n("Q", 2, 2): (X(3.15), 52.7 + DY, 270),
        n("R", 11, 2): (X(SX), 45.8 + DY, 0 if sx > 0 else 180),
        n("C", 45, 1): (c, 48.2 + DY, 0 if sx > 0 else 180),
        # 2026-11-28 C45〜C47に並列の1µF（すぐ上。SPの銅をシャントのパッドまで上へ伸ばす）
        n("C", 60, 1): (c, 46.2 + DY, 0 if sx > 0 else 180),
        n("NT", 1, 2): (lambda a: (a[0], a[1] + DY, a[2]))(nt_place(*NT_PINS(X, sx)[0])),
        n("NT", 2, 2): (lambda a: (a[0], a[1] + DY, a[2]))(nt_place(*NT_PINS(X, sx)[1])),
        n("J", 2, 1): (c, 61.5 + DY, 0),
        # 主のセラミック（VBUS–GND）は前の位置のまま（バーの上、GNDは上へ）
        n("C", 19, 3): (L + 2.1, 41 + DY, 90), n("C", 20, 3): (L - 1.2, 40.4 + DY, 90),
        # スナバ: 高側は VBUS–R–C–SH、低側は SP–C–R–SH
        n("R", 31, 2): (X(-7.45), 50.2 + DY, 270), n("C", 51, 2): (X(-7.45), 54.3 + DY, 270),
        n("C", 52, 2): (X(7.45), 50.4 + DY, 90), n("R", 32, 2): (X(7.45), 54.3 + DY, 90),
        NTC_REF[ph]: (c, 57.2 + DY, 0),
        # GH・GLのテストポイントは裏面の束の上、SHは表面のSHの帯
        n("TP", 1, 3): ((c - 1.3, 47.0 + DY) if sx > 0 else (c + 5.65, 53.5 + DY)) + ("up",),
        n("TP", 2, 3): ((c + 2.7, 46.6 + DY) if sx > 0 else (c - 4.2, 49.4 + DY)) + ("up",),
        n("TP", 3, 3): (X(5.4), 58.6 + DY, 0) if sx < 0 else (X(4.9), 57.4 + DY, 0)})
# シャントのGND端のビア（2026-11-28）。A–Bは2つのパッドの下（パッドの縁から0.35mm以上）に、1列目9本（パッドの幅いっぱい）、
# 2・3列目はスナバのC（C52・C54）の間に4本ずつ。Cはパッド2の右の縁から0.6mm（x=67.65）と下
SHUNT_GND_AB = [(round(30.5 + .75 * k, 3), 48.45) for k in range(-4, 5)] + [(round(30.5 + .75 * (k + .5), 3), y) for k in range(-2, 2) for y in (49.3, 50.15)]
SHUNT_GND_C = [(COLS["C"] + SX + 4.35, y) for y in (44.25, 45.1, 45.95, 46.8, 47.65, 48.5)] + [(COLS["C"] + SX + 3.55, y) for y in (48.5, 49.35)]
# 2026-11-28 #5 In2のVBUSを表面のバーへ上げるビア（y=43.15。上はC23のVBUSのパッド、下はR13のパッド1から0.4mm以上）
VBUS_UP_B = [round(35.0 + .6 * k, 2) for k in range(10)]
VBUS_DOWN_C1 = [(29.55, 38.5), (29.55, 41.2), (33.6, 38.5), (33.6, 41.2), (34.4, 42.35)] + [(x, 43.15) for x in (29.6, 33.8, 34.4)]
# NTCの信号側のビア（相の中心 c から）。route_ctrl.py の線の出口の下書きと同じ位置
NTC_VIA = lambda c: (round(c - 1.9, 3), 57.65)
# NTCのプルアップと100nFはマイコンの近く
C57_AT = (54.3, 26.7, 0)    # NTC_SENSEの100nF。既存の線のない所（R17の左）
# プルアップは内層の+3V3がある所（y<27.6）、100nFはGNDがどこでも取れるので線の途中の空き
PLACE.update({"R37": (69.5, 26.0, 0), "R38": (69.5, 27.3, 0), "C58": (59.5, 31.9, 0), "C59": (57.2, 31.8, 0), "C57": C57_AT})


DENSE = set("R41 R42 R43 C4 C5 R17 R21 R22 R23 R24 R25 R26 R1 R2 R4 R5 R6 C6 C7 C8 C9 C28 C29 C30 C31 C32 C33 C34 C35 C36 C39 C40 C41 C42 C43 C44 C48 R18 R27 R28 R29 R30 "
            "R3 R7 R8 R9 R10 C10 C11 C12 C15 C16 C17 C20 C23 C26 TH1 R20 C19 C22 C25 C1 C2 C3 C49 C50 "
            "R31 R32 R33 R34 R35 R36 R37 R38 R39 C51 C52 C53 C54 C55 C56 C57 C58 C59 TH2 TH3".split())


def netlist():
    t = parse(open(os.path.join(BUILD, "n.net"), encoding="utf-8").read())[0]
    comps, pins = {}, {}
    for c in find(first(t, "components"), "comp"):
        sp = first(c, "sheetpath")
        fp = first(c, "footprint")
        tst = first(c, "tstamps")[1]
        comps[first(c, "ref")[1]] = dict(
            value=first(c, "value")[1], fp=fp[1] if fp else None,
            path=first(sp, "tstamps")[1] + tst,
            sheet=first(sp, "names")[1],
            nobom=any(p[1][1] == "exclude_from_bom" for p in find(c, "property")),
            dnp=any(p[1][1] == "dnp" for p in find(c, "property")),
            fields={f[1][1]: f[2] for f in (find(first(c, "fields"), "field") if first(c, "fields") else [])
                    if len(f) > 2})
    for n in find(first(t, "nets"), "net"):
        for nd in find(n, "node"):
            pins[(first(nd, "ref")[1], first(nd, "pin")[1])] = first(n, "name")[1]
    return comps, pins


def load_fp(lid):
    lib, name = lid.split(":")
    base = os.path.join(ROOT, "kicad", "pancake.pretty") if lib == "pancake" else FPLIB + lib + ".pretty"
    f = pcbnew.FootprintLoad(base, name)
    if not f:
        raise SystemExit("no footprint " + lid)
    f.SetFPID(pcbnew.LIB_ID(lib, name))
    return f


def place():
    comps, pins = netlist()
    b = pcbnew.NewBoard(os.path.join(BUILD, "placed.kicad_pcb"))
    b.SetCopperLayerCount(4)
    nets = {}
    for nm in sorted(set(pins.values())):
        nets[nm] = pcbnew.NETINFO_ITEM(b, nm)
        b.Add(nets[nm])
    for ref in ("H1", "H2", "H3", "H4"):
        comps[ref] = dict(value="M3", fp="pancake:M3_NPTH_Insulated", path=None, dnp=False)
    for ref, c in comps.items():
        f = load_fp(c["fp"])
        f.SetReference(ref)
        f.SetValue(c["value"])
        x, y, r = PLACE[ref]
        b.Add(f)
        f.SetPosition(V(x, y))
        if isinstance(r, str):
            f.Flip(V(x, y), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            for d in (0, 90, 180, 270):
                f.SetOrientationDegrees(d)
                q = f.FindPadByNumber("1").GetPosition() - V(x, y)
                if (q.y < -MM(.3) if r == "up" else q.x < -MM(.3)):
                    break
        else:
            f.SetOrientationDegrees(r)
        if c["path"]:
            f.SetPath(pcbnew.KIID_PATH(c["path"]))
            f.SetSheetname(c["sheet"])
        else:
            f.SetBoardOnly(True)
        f.SetDNP(c["dnp"])
        if c["path"]:
            f.SetExcludedFromBOM(c["nobom"])
            for k, v in c["fields"].items():
                if k not in ("Footprint", "Datasheet", "Description"):
                    f.SetField(k, v)
                    f.GetField(k).SetVisible(False)
        # 部品が密な所の番号は実装図(F.Fab)側だけにし、シルクには出さない
        if ref[0] in "HRCT" and (ref[0] == "H" or ref in DENSE) or ref in ("J2", "J3", "J4", "J1", "R21", "R22", "R23", "R24", "R25", "R26", "TP10", "TP11", "TP12", "TP14", "TP15", "TP20", "U4", "U5", "D1", "R17", "C38", "J8", "J9", "D6", "R11", "R13", "R15", "J5", "J6", "J7", "SW1", "D4", "D5", "C17", "D3", "U2", "R19",
                                                                                    # 文字が他の部品やパッドに重なるもの（2026-11-26）
                                                                                    "C37", "C45", "C46", "C47", "C60", "C61", "C62", "Q1", "Q3", "Q5", "U3", "U7", "U8", "U9", "JP1", "JP2", "JP3", "JP4", "D7", "D8", "D9", "Q7", "D10", "R40", "U10", "Y1", "Q2", "Q4", "Q6", "TP19", "TP1", "TP2", "TP3", "TP4", "TP5", "TP6", "TP7", "TP8", "TP9"):
            f.Reference().SetVisible(False)
        if ref in ("TP2", "TP5", "TP8"):    # 上はTP3等の丸に重なるので右へ
            f.Reference().SetPosition(V(x + 1.8, y))
        # JLCの目安（高さ1.0mm・線幅0.153mm未満は読めない）に合わせる（査読r1130の#6、2026-12-01。前は0.8mm・0.12mm）
        f.Reference().SetTextSize(V(1.0, 1.0))
        f.Reference().SetTextThickness(MM(.16))
        for t in f.GraphicalItems():
            if isinstance(t, pcbnew.PCB_TEXT) and t.GetTextThickness() < MM(.16):
                t.SetTextThickness(MM(.16))
        for p in f.Pads():
            nm = pins.get((ref, p.GetNumber()))
            if nm:
                p.SetNet(nets[nm])
    # 外形
    def edge(kind):
        e = pcbnew.PCB_SHAPE(b, kind)
        e.SetLayer(pcbnew.Edge_Cuts)
        e.SetWidth(MM(.1))
        b.Add(e)
        return e
    for p, q in (((CR, 0), (W - CR, 0)), ((W, CR), (W, H - CR)), ((W - CR, H), (CR, H)), ((0, H - CR), (0, CR))):
        e = edge(pcbnew.SHAPE_T_SEGMENT)
        e.SetStart(V(*p))
        e.SetEnd(V(*q))
    k = CR * (1 - .5 ** .5)
    for p, m, q in (((0, CR), (k, k), (CR, 0)), ((W - CR, 0), (W - k, k), (W, CR)),
                    ((W, H - CR), (W - k, H - k), (W - CR, H)), ((CR, H), (k, H - k), (0, H - CR))):
        e = edge(pcbnew.SHAPE_T_ARC)
        e.SetArcGeometry(V(*p), V(*m), V(*q))

    def net_of(ref, pin):
        return pins[(ref, pin)]
    zones, vias, tracks = [], [], []    # router用にも残す
    BARE = ("GND", "GND_ISO", "+3V3")

    def zone(net, layers, poly, prio, thermal=False):
        poly = [(x + OFF[0], y + OFF[1]) for x, y in poly]
        for l in layers:
            z = pcbnew.ZONE(b)
            z.SetLayer(l)
            z.SetNet(nets[net])
            ol = z.Outline()
            ol.NewOutline()
            for x, y in poly:
                ol.Append(MM(x), MM(y))
            z.SetAssignedPriority(prio)
            z.SetLocalClearance(MM(.25 if prio else .2))
            z.SetMinThickness(MM(.2))
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL if thermal else pcbnew.ZONE_CONNECTION_FULL)
            z.SetThermalReliefGap(MM(.25))
            z.SetThermalReliefSpokeWidth(MM(.4))
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
            b.Add(z)
            zones.append(dict(net=net, layer=b.GetLayerName(l), poly=poly, prio=prio))

    def via(net, x, y, d=.6):
        x, y = x + OFF[0], y + OFF[1]
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(V(x, y))
        v.SetWidth(MM(d))
        v.SetDrill(MM(.3))
        v.SetNet(nets[net])
        b.Add(v)
        vias.append((net, x, y, d))

    def trk(net, layer, w, *pts):
        for p, q in zip(pts, pts[1:]):
            if p == q:
                continue
            p, q = [(x + OFF[0], y + OFF[1]) for x, y in (p, q)]
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(V(*p))
            t.SetEnd(V(*q))
            t.SetWidth(MM(w))
            t.SetLayer(layer)
            t.SetNet(nets[net])
            b.Add(t)
            tracks.append((net, b.GetLayerName(layer), w, p, q))

    # 面
    zone("GND", [F_Cu, B_Cu], MAIN, 0, True)
    zone("GND", [In1_Cu], MAIN, 0, True)
    zone("GND_ISO", [F_Cu, In1_Cu, In2_Cu, B_Cu], ISO, 0, True)
    # U10（L78M05）のタブ（GND_ISO）の上下に、島の内層・裏面へ熱を逃がすビア（パッドの縁から0.35mm以上）。2026-11-29
    for x in (13.0, 14.2, 15.4, 16.6, 17.8):
        via("GND_ISO", x, 7.95)
    zone("+3V3", [In2_Cu], P3V3, 1, True)
    # ゲート・検出線の束（L4）の参照面をGNDにする
    zone("GND", [In2_Cu], rect(41.4, 28, 70.8, 35.6 + DY), 1)
    zone("VBUS", [In2_Cu], VBUS_IN2, 1)
    zone("GND", [In2_Cu], GND_IN2, 1)
    # ここからパワー段の銅箔・ビア・固定配線はすべて +DY だけ下へずらす（2026-11-29 H=68→73mm）
    OFF[:] = [0, DY]
    # VBUS: XT60の真横がバー（y 41〜43.6 + DY）。L2はGNDのまま。各相の高側のドレインへはバーから下へ伸ばす
    cA, cB, cC = COLS["A"], COLS["B"], COLS["C"]
    zone("VBUS", [F_Cu], [(.8, 41.7), (19.6, 41.7), (19.6, 41), (70.6, 41), (70.6, 43.6), (cA - 8.5, 43.6), (cA - 8.5, 48.7),
                          (11, 48.7), (11, 48.2), (.8, 48.2)], 3)
    zone("VBUS", [F_Cu], rect(cA - 8.5, 43.6, cA - .25, 49.6), 5)          # A（高側が左）
    zone("VBUS", [F_Cu], rect(cB + .25, 43.6, cC - .25, 49.6), 5)          # B（高側が右）とC（高側が左）をまとめて
    zone("VBUS", [F_Cu], rect(69.45, 43.4, 70.55, 45.45), 5)               # R1の1番ピンへの舌
    # 裏面: バーの下と相の間。束（裏面）の通り道は空ける
    LA = LANE["A"]
    zone("VBUS", [B_Cu], [(.8, 41.7), (LA - 5.2, 41.7), (LA - 5.2, 39), (LA - .2, 39), (LA - .2, 43.4), (cA - 2.05, 43.4), (cA - 2.05, 48.7),
                          (11, 48.7), (11, 48.2), (.8, 48.2)], 3)
    zone("VBUS", [B_Cu], rect(cA + 9, 37.2, cB - 8, 47.2), 3)
    zone("VBUS", [B_Cu], rect(cB + 5.8, 37.2, cC - 2.05, 48.7), 3)
    zone("VBUS", [F_Cu], rect(20.6, 34.7, 24.8, 37.2), 4)
    for x in CAPX:
        zone("VBUS", [F_Cu], rect(x - 3.4, 38.7, x + 3.4, 41.3), 4)

    # ビアの千鳥配列（moteus風）
    def hexa(net, x0, y0, x1, y1, px=1.2, py=1.04, d=.6):
        y, k = y0, 0
        while y <= y1 + 1e-6:
            x = x0 + (px / 2 if k % 2 else 0)
            while x <= x1 + 1e-6:
                via(net, round(x, 3), round(y, 3), d)
                x += px
            y, k = y + py, k + 1
    hexa("VBUS", 10.9, 42.4, 15.6, 45, 2.2, 1.8)
    # TVS: VBUSバーを削らず、C20の上に置く（VBUSはL3から上げる）
    for x in (20.9, 24.5):
        for y in (35.1, 36, 36.9):
            via("VBUS", x, y, .5)
        for y in (30.95, 31.9, 32.85):
            via("GND", x, y)
            trk("GND", F_Cu, .5, (x, y), (22.7, y))
    # XT60の−の下の千鳥のビア。2026-11-29 逆接保護でXT60の−は基板のGNDでなくBATT-（Q7のドレイン）になった。
    # Q7のドレインのパッドの縁から0.35mm以内（ビアの中心で0.65mm）のものは打たない（パッドの中・近くは穴埋めが要る）
    def near_drain(x, y, m=.65):
        return Polygon(DRAIN_POLY).distance(Point(x, y + DY)) < m
    y, k = 57.4, 0
    while y <= 59.5 + 1e-6:
        x = 3 + (1.2 / 2 if k % 2 else 0)
        while x <= 9.8 + 1e-6:
            if not near_drain(x, y):
                via(net_of("J1", "2"), round(x, 3), round(y, 3))
            x += 1.2
        y, k = y + 1.04, k + 1
    for x in CAPX:
        for dx in (-1.95, 2.1):
            for y in (39.3, 40.4, 42):
                via("VBUS", x + dx, y)
            for y in (30.8, 31.9, 33, 34.1):
                via("GND", x + dx, y)
    for i, (ph, c) in enumerate(COLS.items()):
        sx, L = MIRROR[ph], LANE[ph]
        X = lambda d: round(c + sx * d, 3)

        def mrect(a, y0, b_, y1):
            xa, xb = X(a), X(b_)
            return rect(min(xa, xb), y0, max(xa, xb), y1)
        hs, ls = "Q%d" % (1 + 2 * i), "Q%d" % (2 + 2 * i)
        sh, sp = net_of(hs, "1"), net_of(ls, "1")
        gh, gl = net_of(hs, "4"), net_of(ls, "4")
        spk, snk = net_of("NT%d" % (1 + 2 * i), "1"), net_of("NT%d" % (2 + 2 * i), "1")
        ntc = net_of(NTC_REF[ph], "1")
        # SH: 2つのFETの下の帯とモーターパッド。低側のドレインとスナバのパッドまで
        # 同じネットのゾーンが重なるときは優先度を変える（KiCadの規則）。モーターパッドにはフットプリント側にビアがある
        for k, rr in enumerate((rect(c - 6.3, 54.5, c + 6.3, 58.6), mrect(.4, 51.2, 6.3, 54.5), mrect(-8.6, 54.5, -6.1, 55.9),
                                mrect(6.1, 54.9, 8.6, 56.7), rect(c - 3.4, 58.4, c + 3.4, 64.7)) + ((rect(c - 6.3, 58.0, c - 4.4, 59.5),) if sx < 0 else ())):
            zone(sh, [F_Cu], rr, 4 + k)
        zone(sh, [In1_Cu, In2_Cu], rect(c - 3.4, 58.4, c + 3.4, 64.7), 4)
        zone(sh, [B_Cu], mrect(.4, 51.0, 6.3, 56.95), 4)
        # 2026-11-29 ntc_hv 0.25mm化に伴い、低側FET裏面のSH銅箔を全3相でモーターパッド（y=58.4）まで直結
        zone(sh, [B_Cu], mrect(2.0, 56.95, 6.3, 58.6), 6)
        if sx < 0:
            zone(sh, [B_Cu], rect(c - 1.35, 56.9, c + 1.35, 58.6), 7)
        zone(sh, [B_Cu], rect(c - 3.4, 58.4, c + 3.4, 64.7), 5)
        # SP: 低側のソースの上。C45・シャント・低側スナバのCまで
        # 2026-11-28 シャントを専用ランドにしたので、SPの銅はパッド1の内側の縁（SX-0.65）までにし、パッドの隙間（検出線の通り道）に入れない。
        # 隙間の下（y>=48）だけ低側のソースの3番ピンとスナバのCまで広げる
        zone(sp, [F_Cu], mrect(.6, 46.6, SX - .65, 50.6), 4)
        zone(sp, [F_Cu], mrect(SX - .8, 48.0, 6.2, 50.6), 6)
        zone(sp, [F_Cu], mrect(.6, 44.6, 3.0, 46.7), 5)    # C60〜C62のSP側（2026-11-28。シャントのパッド1に太く重ねる。上と重なるので優先度を変える）
        zone(sp, [F_Cu], mrect(6.1, 49.0, 8.0, 50.3), 5)
        # 裏面: 高側のドレインの下はVBUS（放熱）。Bは束が右を通るので狭い
        if sx > 0:    # Bは高側の下に放熱ビアが無いので裏面のVBUSは置かない（どこにもつながらない島になる）
            zone("VBUS", [B_Cu], mrect(-6.3, 47.3, -2.05, 54.4), 4)
        # ドレインパッドの放熱ビアはパッドの外、縁から0.35mm以上離す（2026-11-27）。パッドの中だと有料の穴埋めが要り、
        # 0.35mmより近いとJLCでインクで塞げない。高側（VBUS）はパッドの上、低側（SH）はパッドの下に並べる
        if sx > 0:
            hv_th = [(X(dx), y) for dx in (-5.6, -4.6, -3.6, -2.6) for y in (47.8, 48.8)]
            lv_th = [(X(dx), 56.6) for dx in (2.5, 3.5, 4.5, 5.5)] + [(X(dx), 57.6) for dx in (2.5, 3.5)]
        else:
            # Bは高側の上を裏面の束が通る。2026-11-28 査読r1128の#4: 束の隙間の x=c+3.375 の3本は、束の下のIn2をGNDにしたとき
            # 表面と小島にしかつながらなくなっていたのでやめた。#2で検出線（SPB・SNB）が y=45.6 より上で曲がるようになり、
            # パッドの上（y 47〜49）の裏面とIn2が空いたので、そこ（In2のVBUSにつながる）とパッドの右に打つ。どれもはんだのパッドから0.4mm以上
            hv_th = [(c + x, y) for x in (2.1, 2.9) for y in (47.55, 48.4)]       # パッドの上。左はC46のVBUSのパッドから0.4mm
            hv_th += [(c + 5.9, y) for y in (46.4, 47.5, 48.4)]                   # GHの線とスナバの間（右端。46.4は下りのビア(46.6, 46.7)から穴0.28mm）
            hv_th += [(c + x, 47.5) for x in (6.7, 7.5)]                          # スナバの抵抗R33の上
            hv_th += [(c + 6.53, y) for y in (49.93, 50.48)]                      # パッドの右の縁の外（R33の2つのパッドの間）
            # C46の上の空き。2026-11-28 C61（C46の並列）のVBUSのパッドがかぶるので、パッドから0.35mm以上離した所へ
            hv_th += [(c + x, 44.3) for x in (.8, 1.6)]
            # パッドの右の縁の外のビアへ表面のVBUSを伸ばし、裏面はその下からCの高側の下のVBUSまでつなぐ
            zone("VBUS", [F_Cu], rect(c + 5.8, 49.3, c + 6.95, 51.0), 6)
            zone("VBUS", [B_Cu], rect(c + 5.8, 48.6, c + 11.2, 54.4), 5)
            # 2026-11-29 Q4の放熱強化: ntc_hv 0.25mm化＋TP6を少し下へずらし、1列目5本＋2列目2本の計7本（Q2・Q6と同等）
            lv_th = [(X(dx), 56.6) for dx in (1.7, 2.5, 3.5, 4.5, 5.5)] + [(X(dx), 57.55) for dx in (4.65, 5.5)]
        for x, y in hv_th:
            via("VBUS", x, y, .5)
        for x, y in lv_th:
            via(sh, x, y, .5)
        # シャントのGND端: パッドの中にビア
        # シャントのGND端のビアはパッドの外（A–Bの間とCの右のGNDの島）に打つ。パッドの中だと穴埋めが要る（2026-11-27）
        # スナバの中間点
        # 2026-11-28 0.4→0.9mm（Cのパッド幅）。線の誘導分を約1nH→約0.5nHに
        trk(net_of("R%d" % (31 + 2 * i), "2"), F_Cu, .9, (X(-7.45), 51.66), (X(-7.45), 53.525))
        trk(net_of("R%d" % (32 + 2 * i), "2"), F_Cu, .9, (X(7.45), 51.175), (X(7.45), 52.84))
        # NTC: 両方のパッドの中にビア（GNDは内層へ、信号は裏面から外へ）
        # NTCのビアもパッドの外に出す
        # 2026-11-28 査読r1128の#7: (c-1.7, 57.35)→(c-1.9, 57.65)。高側のゲート（GH）のビア(c-2.0, 56.6)・裏面の線とモーターパッドから0.5mm以上、
        # 自分のパッドから0.43mm（kicad/pancake.kicad_dru の ntc_hv）。NTC本体の位置は変えない
        via(ntc, *NTC_VIA(c), .5)
        trk(ntc, F_Cu, .2, (c - .825, 57.2), NTC_VIA(c))
        via("GND", c + 1.75, 57.2, .5)
        trk("GND", F_Cu, .25, (c + .825, 57.2), (c + 1.75, 57.2))
        # NTCの線の出口（裏面でFETの列の下を左へ、モーターパッドの左を下りる）は route_ctrl.py が下書きとして入れる
        # ゲート・検出線（裏面）。DRVからの束の下端 (L+x, 39) から、交差しない順に各ピンへ
        lane = dict(gh=2.7, sh=3.4, gl=4.1, sp=5.5, sn=5.95) if sx > 0 else dict(sn=2.2, sp=2.65, gl=4.1, sh=4.7, gh=5.3)
        lx = {k: L + v for k, v in lane.items()}
        hg = (X(-3.15) + 1.9, 55.45)      # 高側のゲート（rot 90 で +1.9）
        lg = (X(3.15) - 1.9, 49.95)       # 低側のゲート（rot 270 で -1.9）
        # ゲートのビアはパッドの外（パッドの中だと穴埋めが要る）。高側はパッドの下、低側はA・C相は左下の溝へ逃がしC45/C47–ソース間を広くする
        hv = (c - 2.0, 56.6) if sx > 0 else (c + 5.3, 56.6)
        lv = (c + .25, 50.8) if sx > 0 else (c - 5.05, 48.85)
        via(gh, *hv, .5)
        trk(gh, F_Cu, .25, hg, (hg[0], 55.95), hv)
        via(gl, *lv, .5)
        if sx > 0:
            trk(gl, F_Cu, .25, lg, (c + .5, 49.95), (c + .25, 50.2), lv)
        else:
            trk(gl, F_Cu, .25, lg, (lg[0], 49.45), lv)
        # 検出線（2026-11-28 #2）: ネットタイの検出側→隙間の中のビア（表面は隙間の中だけ）→裏面で並べて束のレーンへ
        (sp2, sp1), (sn2, sn1) = NT_PINS(X, sx)
        gx = X(SX)
        up, dn = ((spk, sp1), (snk, sn1)) if sx > 0 else ((snk, sn1), (spk, sp1))
        via(up[0], gx, VIA_UP, .5)
        via(dn[0], gx, VIA_DN, .5)
        trk(up[0], F_Cu, .2, up[1], (gx, VIA_UP))
        trk(dn[0], F_Cu, .2, dn[1], (gx, VIA_DN))
        lu = lx["sp"] if sx > 0 else lx["sn"]    # 上のビアへ行くレーン（左）
        ld = lx["sn"] if sx > 0 else lx["sp"]
        if lu > gx + 1:
            # A・B: レーンが隙間の右。上は y=44.95、下は y=45.55 で左へ並べて曲がり、下のビアへは隙間の右の縁の下（gx+0.55）を下りる
            trk(up[0], B_Cu, .2, (lu, 39), (lu, 44.95), (gx, 44.95), (gx, VIA_UP))
            trk(dn[0], B_Cu, .2, (ld, 39), (ld, 45.55), (gx + .55, 45.55), (gx + .55, VIA_DN), (gx, VIA_DN))
        else:
            # C: レーンが隙間の真上を通る。上はそのまま下りてビアへ、下は上のビアを右へよけてから下のビアへ
            trk(up[0], B_Cu, .2, (lu, 39), (lu, VIA_UP), (gx, VIA_UP))
            trk(dn[0], B_Cu, .2, (ld, 39), (ld, 43.3), (gx + .75, 43.8), (gx + .75, VIA_DN), (gx, VIA_DN))
        # Aはゲート線（GH・SH・GL）のレーンが隙間の真下を通るので、束の下端（y=39+DY）のすぐ下で1.6mm左へ寄せ、隙間の下（検出線のビア）を空ける
        jog = 1.6 if ph == "A" else 0
        if sx > 0:
            trk(gh, B_Cu, .25, (lx["gh"], 39), (lx["gh"] - jog, 39 + jog), (lx["gh"] - jog, 44.0), (c - 1.15, 44.0), (c - 1.15, 56.6), hv)
            # 2026-11-28 #7: SHのビア (c, 56.3)→(c, 55.9)。GLビアを左下(c+0.25, 50.8)へ逃がしたため上半分を x=c-0.4 へ寄せる
            trk(sh, B_Cu, .25, (lx["sh"], 39), (lx["sh"] - jog, 39 + jog), (lx["sh"] - jog, 44.6), (c - .4, 44.6), (c - .4, 54.5), (c, 54.9), (c, 55.9))
            via(sh, c, 55.9, .5)
            trk(gl, B_Cu, .25, (lx["gl"], 39), (lx["gl"] - jog, 39 + jog), (lx["gl"] - jog, 46.6), (lv[0], 46.6), lv)
        else:
            trk(gl, B_Cu, .25, (lx["gl"], 39), (lx["gl"], 49.3), (c - 4.6, 49.3), lv)
            # SHの線は高側のゲート（ビア）の手前で止め、ドレインとピンの間のビアから表面でソースのピンへ
            trk(sh, B_Cu, .25, (lx["sh"], 39), (lx["sh"], 54.45))
            via(sh, lx["sh"], 54.45, .5)
            trk(sh, F_Cu, .25, (lx["sh"], 54.45), (X(-3.15) + .63, 54.45), (X(-3.15) + .63, 55.0))
            trk(gh, B_Cu, .25, (lx["gh"], 39), hv)
        # 主のセラミックのGND（バーの上）。D9をU2下へ移したのでC相の2列目ビアも全6本戻す（2026-11-29）
        for x in (-4.8, -3.6, -2.4, -1.2, 0, 1.2):
            if L + x > 20.2:
                if ph == "A":
                    via("GND", L + x, 37.78, .5)
                else:
                    via("GND", L + x, 37.5)
                    via("GND", L + x, 36.4)
    # シャントのGND端どうし（A–B）と、Cの右のGNDの島。
    # 2026-11-28 専用ランド（パッド2は SX+0.65〜SX+3.75）にしたので、A–Bの2つのGNDパッドの間は0.5mmしかなくビアが入らない。
    # ビアはパッドの縁から0.35mm以上離して（ビアの中心で0.6mm）パッドの下に並べる。銅はパッドの内側の縁（隙間）には入れない
    zone("GND", [F_Cu], rect(cA + SX + .65, 43.9, cB - SX - .65, 48.0), 4)
    zone("GND", [F_Cu], rect(cA + SX + .65, 47.9, cB - SX - .65, 51.0), 3)
    for x, y in SHUNT_GND_AB:
        via("GND", x, y, .5)
    # Cはパッド2の右（パッドの縁から0.6mm）に5本、下に3本。右のNTCの線は route_ctrl.py でこの島の外へ出す
    zone("GND", [F_Cu], rect(cC + SX + .65, 43.9, cC + 10.75, 48.0), 4)
    zone("GND", [F_Cu], rect(cC + 8.15, 47.9, cC + 10.75, 50.0), 5)
    for x, y in SHUNT_GND_C:
        via("GND", x, y, .5)
    # 2026-11-28 査読r1128の#5: In2のVBUS（A・Bの束の間の片）は、Bの束（束の下のIn2はGND）で行き止まりになり、
    # B・C相へは表面のバーだけで渡る。行き止まりの手前（C22・C23の左下、シャントR13のパッド1の上）で表面のバーへ上げる
    for x in VBUS_UP_B:
        via("VBUS", x, 43.15, .5)
    # 片の左端（Aの束を表面のバーだけで渡ってきた電流がIn2へ下りる所）。C1の左右の列を3→5本にし、バーの下端にも足す
    for x, y in VBUS_DOWN_C1:
        via("VBUS", x, y, .5)    # 0.6mmだと(29.55, 38.5)が上の束の線（SNA）に0.14mm
    # VBUSの下り（表面）を裏面・内層へ
    for x0, x1 in ((16.4, cA - 2.4), (cB + 6.4, cC - 2.4)):    # XT60の横の千鳥（x<15.6）と、GHのテストポイント（裏面）に重ねない
        x = x0
        while x <= x1 + 1e-6:
            for y in (44.3, 45.5, 46.7):
                via("VBUS", round(x, 2), y)
            x += 1.2
    # NT7（VDRAIN）の引き出し: ネットタイ内部の銅の図形がパッド1に重なるので、上へ1.5mmだけ固定で出す（2026-11-29、12-01 C2の上へ移した）
    trk(net_of("NT7", "1"), F_Cu, .2, (48.9, 37.75), (48.9, 36.25))
    # マイコンの右のピン8〜12の出口（2026-11-26）。PA2・PA3（NTC_A・NTC_B）を足したら、隣のISENSE_A・VBUS_SENSE・PA4と
    # 水晶の間で出口を取り合い、迷路法では同時に引けなかったので、ビアを縦にずらして固定で出す（余白は規則の0.15mm以上）
    OFF[:] = [0, 0]
    pa4, ntb, nta, isa, vbs = (net_of("U3", k) for k in ("12", "11", "10", "9", "8"))
    trk(pa4, F_Cu, .2, (65.95, 16.3), (66.45, 15.85))
    via(pa4, 66.45, 15.85, .5)
    trk(ntb, F_Cu, .2, (65.95, 16.8), (66.2, 16.8), (66.45, 16.55))
    via(ntb, 66.45, 16.55, .5)
    trk(nta, F_Cu, .2, (65.95, 17.3), (66.45, 17.25))
    via(nta, 66.45, 17.25, .5)
    trk(isa, F_Cu, .2, (65.95, 17.8), (67.0, 17.8), (67.0, 14.78))     # 水晶の3番パッド(x>=67.25)の左を通す
    trk(vbs, F_Cu, .2, (65.95, 18.3), (66.35, 18.3), (66.5, 18.45))
    via(vbs, 66.5, 18.45, .5)
    # 下端のGND（1列だけにして、裏面にNTCの線が通れるようにする）とモーターパッドの間
    OFF[:] = [0, DY]
    x = 13.4
    while x <= 70.2:
        via("GND", round(x, 2), 67.1)
        x += 1.2
    for xg in ((cA + cB) / 2, (cB + cC) / 2, cC + 7.6):    # cA-7.6 の列は 2026-11-29 逆接保護のQ7の下になったのでやめた
        for y in (59.4, 60.6, 61.8, 63.0, 64.2):
            via("GND", xg, y)
    # 逆接保護（2026-11-29）。XT60の−（BATT-）を4層とも基板のGNDから切り離した島にし、Q7のドレインへ。ソース（1〜3番）は下のGNDへ。
    # 島の縁: 上はVBUSのバー（表裏 y<=53.7、In2 y<=54.2）、右は相Aの高側スナバ（R31・C51、x>=12.18）とVBUSの線（x=15.3、裏面）、
    # 左下は取付穴H3の銅の禁止（半径3.5mm、ゾーンはキープアウトで自動で削れる）
    OFF[:] = [0, 0]
    bat = net_of("J1", "2")
    a_, b_, c_, d_ = RP_DRAIN
    zone(bat, [F_Cu], [(.8, 53.9), (11.6, 53.9), (11.6, 62.1), (14.45, 62.1), (14.45, 67.75), (8.0, 67.75), (8.0, 65.0), (.8, 65.0)], 7)
    zone(bat, [In1_Cu, B_Cu], [(.8, 54.0), (14.0, 54.0), (14.0, 67.75), (8.0, 67.75), (8.0, 65.0), (.8, 65.0)], 7)
    zone(bat, [In2_Cu], [(.8, 54.0), (10.6, 54.0), (10.6, 54.8), (14.0, 54.8), (14.0, 67.75), (8.0, 67.75), (8.0, 65.0), (.8, 65.0)], 7)
    # 内層・裏面からドレインのパッドへのビア（パッドの縁から0.35mm以上、上と左）
    # 2026-12-01 査読r1130の#4: 前は (10.0・13.6, 62.68) が上の耳に、(8.97, 66・67) が左の耳に0.16mmで、穴がパッドの縁に出ていた。
    # 耳の角から中心0.65mm以上へ。上は耳の間の3本と左の耳の上の1本（右の耳の上はSHAのベタ）、左の耳の横の2本は x=8.45（H3の銅の禁止円の外）
    for x, y in ((10.0, 62.2), (11.05, 62.67), (11.9, 62.67), (12.75, 62.67), (8.96, 64.0), (8.96, 65.0), (8.45, 66.0), (8.45, 67.0)):
        assert not near_drain(x, y - DY), (x, y)
        via(bat, x, y)
    # ソース（1〜3番、y=68.85）の下のGND。表面のGNDのベタ（全面接続）から2列のビアで内層・裏面へ
    zone("GND", [F_Cu], rect(8.6, 68.25, 13.35, 72.6), 7)
    for x in (9.0, 9.9, 10.8, 11.7, 12.6):
        for y in (70.25, 71.25):
            via("GND", x, y)
    # ゲート: 4番 (13.81, 68.85) → ツェナーのK (16.2, 68.55) → R40の2番 (15.81, 70.3)。R40の1番（VBUS）はビアから裏面で上の高側AのVBUSへ
    gate = net_of("Q7", "4")
    via("GND", 16.2, 64.15, .5)    # ツェナーのA（GND）の上。ゲートの線とSH・BATT-に囲まれた表面のGNDの小島を内層のGNDへ
    trk(gate, F_Cu, .25, (13.81, 68.85), (16.2, 68.85), (16.2, 68.55))
    trk(gate, F_Cu, .25, (16.2, 68.85), (16.2, 69.6), (15.81, 70.0), (15.81, 70.3))
    trk("VBUS", F_Cu, .25, (14.79, 70.3), (14.79, 70.85), (15.3, 71.35))
    via("VBUS", 15.3, 71.35, .5)
    trk("VBUS", B_Cu, .25, (15.3, 71.35), (15.3, 58.6))
    # 5V降圧
    OFF[:] = [0, 0]
    # SW: pin45 → C17 → D3 → L1。入力ループ(C14-VIN-SW-D3-GND)を表面だけで閉じる
    zone(net_of("U2", "45"), [F_Cu], [(42.4, 20), (42.68, 20.3), (42.68, 20.9), (42.92, 20.9), (42.92, 18.9), (44.1, 18.7), (44.3, 17.8),
                                      (47.6, 17.8), (47.6, 15.2), (46.4, 15.2), (46.4, 8.2), (44.7, 8.2), (44.7, 17.4), (42.4, 17.5)], 6)
    zone("+5V", [F_Cu], rect(49.2, 8.2, 52.8, 13.8), 6)
    zone("VBUS", [F_Cu], [(37.7, 18.2), (40.4, 18.2), (41.4, 19.4), (42, 20.1), (42, 20.9), (41.6, 20.9), (41.4, 20.2), (40.2, 19.7), (37.7, 19.7)], 6)
    zone("GND", [F_Cu], rect(37.7, 14.3, 43.6, 17.1), 5)
    for x in (38.75, 39.5, 40.3, 41.5, 42.5, 43.3):    # 38.3 だとC38のGNDパッドに食い込んでいた（パッド内ビアは穴埋めが要る）
        via("GND", x, 14.75)
    for x, y, x1, y1 in ((55.9, 10, 55, 10.4), (55.9, 10.9, 55, 10.9), (55.9, 11.8, 55, 11.4)):
        via("GND", x, y)
        trk("GND", F_Cu, .5, (x, y), (x1, y1))
    trk(net_of("U2", "45"), F_Cu, .25, (42.8, 20.65), (42.8, 19.2))
    # CA-IS2062A: GNDP1(5)–GND1(8)、GND2(9)–GNDP2(12) を直結する（データシート表6-1）。各ピンのビアどうしを裏面でつなぐ
    # （2026-11-29 ISO1044に変えたので、CA-IS2062AのGNDP1–GND1・GND2–GNDP2の直結線はやめた）
    # ISO1044: VCC1（1番）→C39の+3V3、GND2（7番）←C42のGND_ISO＋島へのビア（C42の左。CANの線に囲まれてベタがつながらないため）
    trk("+3V3", F_Cu, .3, (33.875, 15.905), (35.6, 15.905), (35.6, 15.81))
    trk("+3V3", F_Cu, .3, (37.0, 13.575), (37.0, 15.905), (35.6, 15.905))    # C40（1µF）も同じ線へ
    via("+3V3", 37.0, 14.8, .5)    # 内層（In2）の+3V3へ
    trk("GND_ISO", F_Cu, .3, (26.8, 14.49), (27.5, 14.635), (28.925, 14.635))
    via("GND_ISO", 25.95, 14.49, .5)
    trk("GND_ISO", F_Cu, .3, (25.95, 14.49), (26.8, 14.49))
    # VMピンからC12へ太い線で直結
    trk("VBUS", F_Cu, .28, (40.3, 23.8), (38.9, 23.8), (38.2, 24.9), (38.2, 25.6), (37.4, 26.2))
    # GNDピンはサーマルパッドへ直結
    u2 = b.FindFootprintByReference("U2")
    for p in u2.Pads():
        n = p.GetNumber()
        x, y = p.GetPosition().x / 1e6, p.GetPosition().y / 1e6
        if n in ("2",):
            trk("GND", F_Cu, .2, (x, y), (42, y))
        if n in ("27", "29", "35"):
            trk("GND", F_Cu, .2, (x, y), (46.1, y))
        if n == "43":
            trk("GND", F_Cu, .2, (x, y), (x, 22.2))
        # 放熱ビアは0.2mm穴だと割増になるので0.3mmにする
        if n == "49" and p.GetDrillSizeX():
            p.SetDrillSize(V(.3, .3))
            p.SetSize(V(.5, .5))
            # 裏面はソルダマスクで塞ぐ（はんだの吸い上がり対策。データシート13章 Note: vias under paste be filled, plugged or tented）
            ls = p.GetLayerSet()
            ls.RemoveLayer(pcbnew.B_Mask)
            p.SetLayerSet(ls)
    for f in b.Footprints():
        for p in f.Pads():
            if f.GetReference()[0] in "QCRD" and p.GetNetname() not in ("GND", "GND_ISO"):
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
            if f.GetReference() in ("U10", "Q7", "R11", "R13", "R15", "J1", "D1", "C1", "C2", "C3", "C19", "C20", "C22", "C23", "C25", "C26", "C7", "C8", "C39", "U2", "C12", "C13") or f.GetReference() == "J1":
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
    # 表示
    def text(t, x, y, size=1.0, side=F_Cu, angle=0):
        s = pcbnew.PCB_TEXT(b)
        s.SetText(t)
        s.SetTextAngleDegrees(angle)
        s.SetPosition(V(x, y))
        s.SetLayer(pcbnew.F_SilkS if side == F_Cu else pcbnew.B_SilkS)
        s.SetMirrored(side == B_Cu)
        # 高さ1.0mm・線幅0.16mm以上（JLCの目安は1.0mm・0.153mm。査読r1130の#6、2026-12-01）
        size = max(size, 1.0)
        s.SetTextSize(V(size, size))
        s.SetTextThickness(MM(max(.16, size * .15)))
        b.Add(s)
    for side in (F_Cu, B_Cu):
        for t, c in COLS.items():
            text(t, c, 66.0 + DY, 1.4, side)
    text("+++", 3.4, 45.6 + DY, .9, B_Cu)
    text("---", 3.4, 52.8 + DY, .9, B_Cu)
    # 1番ピンから順に並べた信号名 (JST XA 6ピン、縦置き、1番ピンが上)。パッドの位置から左に書く。ENC1だけSSIにも使える
    for ref, nm in (("J5", "ENC1 3V3"), ("J6", "ENC2 5V")):    # 2026-12-04 電源電圧が違うので表にも書く
        f = b.FindFootprintByReference(ref)
        ps = sorted(f.Pads(), key=lambda p: int(p.GetNumber()))
        for p, t in zip(ps, ("V", "G", "G", "A", "B", "Z")):
            text(t, p.GetPosition().x / 1e6 - 4.3, p.GetPosition().y / 1e6, .8)    # 2026-12-01 文字を1.0mmにしたのでU4の1番の印から離す
        x1, y1 = ps[0].GetPosition().x / 1e6, ps[0].GetPosition().y / 1e6
        text(nm, x1 - .3, y1 - 4.0, .8)
    x6, y6 = PLACE["J5"][0], PLACE["J5"][1] + 12.5
    for i, t in enumerate(("ENC1 SSI", "A=DO", "B=CLK", "Z=CSN")):
        text(t, x6 - .6, y6 + 4.4 + 1.35 * i, .8)
    # CANのジャンパ（ピンヘッダ）: 終端（JP1・JP2）と、CAN1/CAN2の切替（JP3・JP4、左がCAN1・右がCAN2）
    text("TERM", 17.3, 18.8, .8, angle=90)
    text("TERM", 17.3, 10.6, .8, angle=90)
    text("CAN1", 17.3, 24.3, .8, angle=90)
    text("CAN2", 28.2, 24.3, .8, angle=90)
    # 2026-11-29 使い方: 行ごとのH・L、終端は端の基板だけ、H・Lは同じ側へ
    text("H", 26.8, 22.5, .8)
    text("L", 26.8, 26.1, .8)
    # 2026-11-29 島の上をU10（L78M05）に使うので、使い方の2行はHARD PANCAKEの下へ
    text("TERM ON = bus end", 24.0, 30.4, .8)
    text("H, L: same side", 24.0, 31.9, .8)
    # テストポイントは番号でなく名前を書く（SOA〜GNDの6個は上で書いた）
    TPN = {"TP16": "VBUS", "TP13": "VCP", "TP18": "3V3", "TP17": "5V", "TP19": "GND",
           "TP1": "GHA", "TP2": "GLA", "TP3": "SHA", "TP4": "GHB", "TP5": "GLB", "TP6": "SHB",
           "TP7": "GHC", "TP8": "GLC", "TP9": "SHC"}
    for ref, nm in TPN.items():
        f = b.FindFootprintByReference(ref)
        f.Reference().SetVisible(False)
        dx, dy = TPOFF[ref]
        text(nm, f.GetPosition().x / 1e6 + dx, f.GetPosition().y / 1e6 + dy, .8, B_Cu if f.GetLayer() == B_Cu else F_Cu)
    for i, t in enumerate(("5", "D", "C", "R", "G")):
        text(t, PLACE["J7"][0] + 2 * i, 1.4, .8)
    text("SWD", PLACE["J7"][0] - 2.9, 1.4, .8)
    text("RESET", 79.9, 7.9, .8)
    text("1", 77.2, 10.9, .8)
    text("2", 81.0, 10.9, .8)
    text("PANCAKE ESC V1", 25.3, 28.9, .9)
    text("CAN", 17.7, 33.6, .9)
    text("ISOLATED", 27.0, 9.6, .8)
    # SOA〜SOC（電流のアンプ出力）は2.6mm間隔なので1.0mmの文字では3文字が重なる。IA〜ICにする（2026-12-01）
    for i, t in enumerate(("IA", "IB", "IC", "FLT", "DVD", "GND")):
        text(t, 54.6 + 2.6 * i, 27.7 if i == 4 else 30.75, .8)    # IA〜FLT・GNDはTPの下（上はR17と重なる）、DVDは上（GNDを上に書くとDVDとC37・R38にかかる）
    # 裏面シルク: 性能・IN/OUT・ピン配置（FETの放熱シート領域 x=14..65, y=50..66 を避けた空きに配置。2026-11-29）
    text("PANCAKE ESC V1", 80.2, 51.8, .95, B_Cu)
    for i, ln in enumerate(("3PH BLDC / DC DRV", "IN: 10-25.2V (3-6S)", "OUT: 40A pk / 13A cont",
                            "PWM: 20-40kHz (6x)", "CSA: 1mR x20 +-70A", "MCU: STM32G474 170MHz")):
        text(ln, 80.2, 53.7 + 1.55 * i, .8, B_Cu)
    for i, ln in enumerate(("DRV8323RH 60/120mA", "VDS OCP: 0.26V 4us", "PROTECT: I2t + NTC", "CAN ISO: TPT71044")):    # 2026-12-04 U6 を TPT71044 へ（tools/swap_u6_tpt71044.py）
        text(ln, 39.0, 2.5 + 1.6 * i, .8, B_Cu)
    for i, ln in enumerate(("CAN-FD IN/OUT (ISO)", "MAX 5Mbps", "1-2:CAN1 3-6:CAN2", "4-5:12V  7-8:GND")):
        text(ln, 19.5, 2.5 + 1.6 * i, .8, B_Cu)
    # J9下側の空きへ移動（2026-12-02 7810-8P8Cの下側ペグ・シールド足を避ける）
    text("PWR IN (XT60)", 19.2, 42.8, .85, B_Cu)
    text("10-25.2V 3-6S", 19.2, 44.4, .8, B_Cu)
    text("MOTOR OUT", 30.5, 70.6, .85, B_Cu)
    for i, t in enumerate(("5", "D", "C", "R", "G")):
        text(t, PLACE["J7"][0] + 2 * i, 2.0, .8, B_Cu)
    text("SWD", PLACE["J7"][0] - 3.3, 2.0, .8, B_Cu)
    for nm, y0 in (("ENC2 5V", 12.0), ("ENC1 3V3", 36.0)):
        text(nm, 85.8, y0 - 2.8, .8, B_Cu)
        for i, t in enumerate(("V", "G", "G", "A", "B", "Z")):
            text(t, 84.5, y0 + 2.5 * i, .8, B_Cu)
    ds = b.GetDesignSettings()
    ds.m_MinClearance = MM(.13)
    ds.m_TrackMinWidth = MM(.15)
    ds.m_ViasMinSize = MM(.5)
    ds.m_MinThroughDrill = MM(.3)
    ds.m_CopperEdgeClearance = MM(.3)
    b.Save(os.path.join(BUILD, "placed.kicad_pcb"))

    geo = dict(pads=[], zones=zones, vias=vias, tracks=tracks, MAIN=MAIN, ISO=ISO, P3V3=P3V3, TOP=39, KEEP=[(44.2, 7.6, 51.2, 14.2), (41, 14.4, 47.7, 18.4)], VBUS_IN2=VBUS_IN2, NOGND=[rect(c - 10.6, 49.2 + DY, c - 4.3, 64.3 + DY) for c in COLS.values()])
    for f in b.Footprints():
        for p in f.Pads():
            ps = pcbnew.SHAPE_POLY_SET()
            layers = [l for l in (F_Cu, B_Cu) if p.IsOnLayer(l)]
            hole = p.GetDrillSizeX() > 0
            p.TransformShapeToPolygon(ps, layers[0] if layers else F_Cu, 0, MM(.005), pcbnew.ERROR_OUTSIDE)
            polys = [[(ps.Outline(k).CPoint(j).x / 1e6, ps.Outline(k).CPoint(j).y / 1e6)
                      for j in range(ps.Outline(k).PointCount())] for k in range(ps.OutlineCount())]
            geo["pads"].append(dict(ref=f.GetReference(), num=p.GetNumber(), net=p.GetNetname(), polys=polys,
                                    layers=[b.GetLayerName(l) for l in layers], th=hole,
                                    x=p.GetPosition().x / 1e6, y=p.GetPosition().y / 1e6))
    json.dump(geo, open(os.path.join(BUILD, "geo.json"), "w"))
    # 外形の重なり
    cy = [(f.GetReference(), f.GetCourtyard(F_Cu if False else pcbnew.F_CrtYd)) for f in b.Footprints()]
    for i in range(len(cy)):
        for j in range(i):
            if cy[i][1].OutlineCount() and cy[j][1].OutlineCount():
                q = pcbnew.SHAPE_POLY_SET(cy[i][1])
                q.BooleanIntersection(cy[j][1])
                if q.OutlineCount() and q.Area() > 1e9:
                    print("overlap", cy[i][0], cy[j][0], round(q.Area() / 1e12, 3))


def finish():
    b = pcbnew.LoadBoard(os.path.join(BUILD, "placed.kicad_pcb"))
    r = json.load(open(os.path.join(ROOT, "tools", "routes.json")))
    L = {"F.Cu": F_Cu, "B.Cu": B_Cu}
    for net, layer, w, p, q in r["tracks"]:
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(V(*p))
        t.SetEnd(V(*q))
        t.SetWidth(MM(w))
        t.SetLayer(L[layer])
        t.SetNet(b.FindNet(net))
        b.Add(t)
    for net, x, y, d in r["vias"]:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(V(x, y))
        v.SetWidth(MM(d))
        v.SetDrill(MM(.3))
        v.SetNet(b.FindNet(net))
        b.Add(v)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(OUT)


os.makedirs(BUILD, exist_ok=True)
{"place": place, "finish": finish}[sys.argv[1]]()
