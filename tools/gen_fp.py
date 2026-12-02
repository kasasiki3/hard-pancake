"""pancake.pretty の自作フットプリント（XT60PW-M、RJ45）を作る。"""
import os
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRETTY = os.path.join(ROOT, "kicad", "pancake.pretty")

# XT60: KiCad標準は1番が−。回路図のJ1は1番がVBUSなので番号を入れ替える
SRC = "C:/Program Files/KiCad/10.0/share/kicad/footprints/Connector_AMASS.pretty/AMASS_XT60PW-M_1x02_P7.20mm_Horizontal.kicad_mod"
s = open(SRC, encoding="utf-8").read()
s = s.replace('(pad "1" thru', '(pad "@" thru').replace('(pad "2" thru', '(pad "1" thru').replace('(pad "@" thru', '(pad "2" thru')
s = s.replace('"AMASS_XT60PW-M_1x02_P7.20mm_Horizontal"', '"XT60PW-M_1plus_2minus"')
open(os.path.join(PRETTY, "XT60PW-M_1plus_2minus.kicad_mod"), "w", encoding="utf-8", newline="\n").write(s)

# RJ45 R-RJ45R08P-A004: LCSC C385834の図面（1.02×7=7.14、列間1.78、ボス2-φ3.25 間隔12.70、ボスから遠い列4.32）。差込口は+Y
N = "RJ45_R-RJ45R08P-A004"
u = lambda: '(uuid "%s")' % uuid.uuid5(uuid.NAMESPACE_DNS, N + str(u.n)) if not setattr(u, "n", u.n + 1) else ""
u.n = 0
o = ['(footprint "%s" (version 20240108) (generator "gen") (layer "F.Cu")' % N,
     '(descr "Ckmtw R-RJ45R08P-A004 (LCSC C385834)") (attr through_hole)',
     '(property "Reference" "REF**" (at 0 -8.6 0) (layer "F.SilkS") %s (effects (font (size 1 1) (thickness 0.15))))' % u(),
     '(property "Value" "%s" (at 0 9 0) (layer "F.Fab") %s (effects (font (size 1 1) (thickness 0.15))))' % (N, u())]
for layer, x, y0, y1, w in (("F.Fab", 7.95, -7.36, 7.74, .1), ("F.CrtYd", 8.2, -7.6, 8, .05)):
    o.append('(fp_rect (start %s %s) (end %s %s) (stroke (width %s) (type solid)) (fill none) (layer "%s") %s)' % (-x, y0, x, y1, w, layer, u()))
for a, b, c, d in ((-8.05, -7.46, 8.05, -7.46), (-8.05, -7.46, -8.05, 6.8), (8.05, -7.46, 8.05, 6.8)):
    o.append('(fp_line (start %s %s) (end %s %s) (stroke (width 0.12) (type solid)) (layer "F.SilkS") %s)' % (a, b, c, d, u()))
o.append('(fp_text user "1" (at 5.2 0 0) (layer "F.SilkS") %s (effects (font (size 1 1) (thickness 0.15))))' % u())
for n in range(1, 9):
    o.append('(pad "%d" thru_hole %s (at %.2f %s) (size 1.4 1.4) (drill 0.9) (layers "*.Cu" "*.Mask") %s)'
             % (n, "rect" if n == 1 else "circle", 3.57 - 1.02 * (n - 1), 0 if n % 2 else -1.78, u()))
for x in (-6.35, 6.35):
    o.append('(pad "" np_thru_hole circle (at %s 2.54) (size 3.25 3.25) (drill 3.25) (layers "*.Cu" "*.Mask") %s)' % (x, u()))
o.append(")")
open(os.path.join(PRETTY, N + ".kicad_mod"), "w", encoding="utf-8", newline="\n").write("\n".join(o) + "\n")

# RJ45 7810-8P8C: Neltron 7810-XPXC（秋月 C-00159、シールド付き・Tab Up）。差込口は+Y、原点は前列ピン列の中央。
# 2022.4.1秋月修正図: ペグ 2-φ2.5（間隔14.80、前列から+2.30、前面から6.20→前面+8.50・背面-6.10）、
# シールド足 2-φ1.5（間隔16.25、後列と同列 -2.54、機械固定の未接続PTH）、信号 8-φ0.9（ピッチ1.02・列間2.54）。
# ピン番号は桔梗の雛形（MucchoSP_Library:7810-8P8C）と同じ穴に同じ番号: 1番は前列の左端 x=-3.57、奇数1,3,5,7が前列、偶数2,4,6,8が後列。
# 桔梗電子規格のピン図（背面から見た図、1番が左）とも一致。2026-12-02 以前は1番を後列の右端に振っていて、雛形と1↔8が逆（雛形のCAN1がGND_ISOに入る）だった
N = "RJ45_7810-8P8C"
u.n = 0
o = ['(footprint "%s" (version 20240108) (generator "gen") (layer "F.Cu")' % N,
     '(descr "Neltron 7810-8P8C (Akizuki C-00159, shielded, tab up)") (attr through_hole)',
     '(property "Reference" "REF**" (at 0 -7.2 0) (layer "F.SilkS") %s (effects (font (size 1 1) (thickness 0.15))))' % u(),
     '(property "Value" "%s" (at 0 9.6 0) (layer "F.Fab") %s (effects (font (size 1 1) (thickness 0.15))))' % (N, u()),
     '(fp_rect (start -8.35 -6.1) (end 8.35 8.5) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab") %s)' % u()]
cy_pts = [(-8.5, 8.65), (8.5, 8.65), (8.5, -1.4), (9.25, -1.4), (9.25, -3.65), (8.5, -3.65),
          (8.5, -6.25), (-8.5, -6.25), (-8.5, -3.65), (-9.25, -3.65), (-9.25, -1.4), (-8.5, -1.4)]
o.append('(fp_poly (pts %s) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") %s)'
         % (" ".join("(xy %s %s)" % p for p in cy_pts), u()))
for a, b, c, d in ((-8.45, -6.2, 8.45, -6.2), (-8.45, -6.2, -8.45, -3.9), (-8.45, -1.2, -8.45, 0.8), (-8.45, 3.8, -8.45, 7.5),
                   (8.45, -6.2, 8.45, -3.9), (8.45, -1.2, 8.45, 0.8), (8.45, 3.8, 8.45, 7.5)):
    o.append('(fp_line (start %s %s) (end %s %s) (stroke (width 0.12) (type solid)) (layer "F.SilkS") %s)' % (a, b, c, d, u()))
o.append('(fp_text user "1" (at -5.2 0 0) (layer "F.SilkS") %s (effects (font (size 1 1) (thickness 0.15))))' % u())
for n in range(1, 9):
    o.append('(pad "%d" thru_hole %s (at %.2f %s) (size 1.4 1.4) (drill 0.9) (layers "*.Cu" "*.Mask") %s)'
             % (n, "rect" if n == 1 else "circle", -3.57 + 1.02 * (n - 1), 0 if n % 2 else -2.54, u()))
for x in (-7.4, 7.4):
    o.append('(pad "" np_thru_hole circle (at %s 2.3) (size 2.5 2.5) (drill 2.5) (layers "*.Cu" "*.Mask") %s)' % (x, u()))
for x in (-8.125, 8.125):
    o.append('(pad "" thru_hole circle (at %s -2.54) (size 2.1 2.1) (drill 1.5) (layers "*.Cu" "*.Mask") %s)' % (x, u()))
o.append(")")
open(os.path.join(PRETTY, N + ".kicad_mod"), "w", encoding="utf-8", newline="\n").write("\n".join(o) + "\n")

# モーター線パッド: moteus r5 の POWER_M2.5（4.07mm角）を30A・AWG14用に6mm角へ拡大。ビア穴は0.3mm
import math
K = 6 / 4.07


def fp(name, attr, cy, pads):
    global N
    N = name
    u.n = 0
    o = ['(footprint "%s" (version 20240108) (generator "gen") (layer "F.Cu") (attr through_hole %s)' % (N, attr),
         '(property "Reference" "REF**" (at 0 -4 0) (layer "F.SilkS") %s (effects (font (size 1 1) (thickness 0.15))))' % u(),
         '(property "Value" "%s" (at 0 4 0) (layer "F.Fab") %s (effects (font (size 1 1) (thickness 0.15))))' % (N, u()),
         '(fp_rect (start %s %s) (end %s %s) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") %s)' % (-cy, -cy, cy, cy, u())]
    for num, sh, x, y, size, drill in pads:
        o.append('(pad "%s" thru_hole %s (at %.3f %.3f) (size %s %s) (drill %s) (layers "*.Cu" "*.Mask") (zone_connect 2) %s %s)'
                 % (num, sh, x, y, size, size, drill, "(roundrect_rratio 0.07)" if sh == "roundrect" else "", u()))
    o.append(")")
    open(os.path.join(PRETTY, N + ".kicad_mod"), "w", encoding="utf-8", newline=chr(10)).write(chr(10).join(o) + chr(10))


pads = [("1", "roundrect", 0, 0, 6, 2.8)]
pads += [("1", "circle", sx * 1.27 * K, sy * 1.27 * K, 1.8, 1.3) for sx in (-1, 1) for sy in (-1, 1)]
for t, e in ((-.55, 1.75), (0, 1.75), (.55, 1.75), (-.275, 1.323), (.275, 1.323)):
    for g in (-1, 1):
        pads += [("1", "circle", t * K, g * e * K, .5, .3), ("1", "circle", g * e * K, t * K, .5, .3)]
fp("MotorPad_6x6_moteus", "exclude_from_pos_files exclude_from_bom", 3.1, pads)
# 取付穴: moteus r5 の M3_MOUNT_CORNER（どのネットにもつながない）
pads = [("1", "circle", 0, 0, 5.45, 3.2)]
pads += [("1", "circle", 2.2 * math.cos(k * math.pi / 4), 2.2 * math.sin(k * math.pi / 4), .46, .3) for k in range(8)]
fp("M3_Mount_moteus", "exclude_from_pos_files exclude_from_bom", 2.9, pads)

# 取付穴（2026-11-29 本人指定で絶縁に）: メッキなしの穴（NPTH）3.2mm。ねじ・ワッシャ（M3、外径7mm）が銅に触れないよう、
# 中心から半径3.5mmは全層で銅を置かない（線・ビア・ベタの禁止の領域）。moteus形（メッキの穴＋ビア8本、どこにもつながない）から変更
N = "M3_NPTH_Insulated"
u.n = 0
RK = 3.5
o = ['(footprint "%s" (version 20240108) (generator "gen") (layer "F.Cu")' % N,
     '(descr "M3 mounting hole, NPTH 3.2mm, copper keepout r=3.5mm on all layers") (attr exclude_from_pos_files exclude_from_bom)',
     '(property "Reference" "REF**" (at 0 -4.5 0) (layer "F.SilkS") %s (effects (font (size 1 1) (thickness 0.15))))' % u(),
     '(property "Value" "%s" (at 0 4.5 0) (layer "F.Fab") %s (effects (font (size 1 1) (thickness 0.15))))' % (N, u()),
     '(fp_circle (center 0 0) (end %s 0) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") %s)' % (RK, u()),
     '(pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask") %s)' % u()]
pts = " ".join("(xy %.4f %.4f)" % (RK * math.cos(k * math.pi / 18), RK * math.sin(k * math.pi / 18)) for k in range(36))
o.append('(zone (net 0) (net_name "") (layers "F.Cu" "In1.Cu" "In2.Cu" "B.Cu") %s (hatch edge 0.5) (connect_pads (clearance 0)) '
         '(min_thickness 0.25) (filled_areas_thickness no) '
         '(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed) (footprints allowed)) '
         '(fill (thermal_gap 0.5) (thermal_bridge_width 0.5)) (polygon (pts %s)))' % (u(), pts))
o.append(")")
open(os.path.join(PRETTY, N + ".kicad_mod"), "w", encoding="utf-8", newline=chr(10)).write(chr(10).join(o) + chr(10))

# 電流検出のシャント RLM25FEGMR50M（TA-I RLMシリーズ、2026-11-28 査読r1128の#1）。
# 仕様書（datasheet/RLM25FEGMR50M(シャント).pdf）p.3「6. Recommended Solder Pad Dimension」の0.5〜0.75mΩ:
# パッド b=3.1mm（電流の向き）× a=4.0mm、パッドの隙間 L=1.3mm（中心間4.4mm）。本体は p.1 の 6.4×3.2mm、電極 C=2.6mm。
# 原点は本体の中心（JLCのCPLの中心）。汎用の2512（1.225×3.35、隙間4.7mm）では電極2.6mmのうち0.85mmしか乗らなかった
N = "RLM25_Shunt_Pad3.1x4.0mm"
u.n = 0
o = ['(footprint "%s" (version 20240108) (generator "gen") (layer "F.Cu")' % N,
     '(descr "TA-I RLM25 2512 metal shunt 0.5-0.75mOhm, recommended pad a=4.0 b=3.1 L=1.3 (TRLM-256Z001A p.3)") (attr smd)',
     '(property "Reference" "REF**" (at 0 -3 0) (layer "F.SilkS") %s (effects (font (size 1 1) (thickness 0.15))))' % u(),
     '(property "Value" "%s" (at 0 3 0) (layer "F.Fab") %s (effects (font (size 1 1) (thickness 0.15))))' % (N, u()),
     '(fp_rect (start -3.2 -1.6) (end 3.2 1.6) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab") %s)' % u(),
     # 電極（端から2.6mm）の境目
     '(fp_line (start -0.6 -1.6) (end -0.6 1.6) (stroke (width 0.1) (type solid)) (layer "F.Fab") %s)' % u(),
     '(fp_line (start 0.6 -1.6) (end 0.6 1.6) (stroke (width 0.1) (type solid)) (layer "F.Fab") %s)' % u(),
     # 外形の余白は0.15mm（A相とB相のシャントはGND側のパッドどうしが0.5mmで向き合うので、0.25mmだと重なる）
     '(fp_rect (start -3.9 -2.15) (end 3.9 2.15) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") %s)' % u()]
for num, x in (("1", -2.2), ("2", 2.2)):
    o.append('(pad "%s" smd rect (at %s 0) (size 3.1 4.0) (layers "F.Cu" "F.Paste" "F.Mask") %s)' % (num, x, u()))
o.append(")")
open(os.path.join(PRETTY, N + ".kicad_mod"), "w", encoding="utf-8", newline=chr(10)).write(chr(10).join(o) + chr(10))
