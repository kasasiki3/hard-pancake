"""JLCPCB発注用の製造データを kicad/production/ に出す（ガーバー・ドリル・BOM・CPL）。

実行: python tools/export_jlc.py   （KiCad 10 の kicad-cli を使う）
- ガーバー・ドリルは zip にまとめる（JLCのPCB注文にそのまま上げる）
- BOM は LCSC番号でまとめる。DNP・BOM除外（テストポイント・取付穴・モーターパッド・ネットタイ）は入れない。
  手はんだの部品（HAND、コネクタ）はJLCのBOM・CPLから外し、pancake_bom_hand.csv に出す
- CPL の回転は KiCad の値に、JLCとKiCadで基準が違うパッケージの補正を足したもの。補正表は
  kicad-jlcpcb-tools の既定表に倣った推定なので、発注画面の部品配置プレビューで極性・向きを必ず目で確かめる
"""
import csv
import math
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
SCH = os.path.join(ROOT, "kicad", "pancake.kicad_sch")
OUT = os.path.join(ROOT, "kicad", "production")
GBR = os.path.join(OUT, "gerber")

# LCSC番号ごとに足す角度。tools/jlc_rotation.py で JLC(EasyEDA)のフットプリントのパッド番号の配置と KiCad のものを
# 突き合わせ、EasyEDA = KiCad を d°回したもの、となる d から 補正 = -d とした（2026-11-26）。JLCの回転は反時計回りを正とみなす。
# 同じSOT-23-5でも部品ごとにEasyEDAの向きが違う（RT9013は270°、SN74LVC1G17は180°）ので、フットプリント名でなくLCSC番号で持つ。
# LQFP-48が270°になるのは kicad-jlcpcb-tools の既定表と一致。XT60(C98732)はパッド番号の振り方が違い照合できないので要目視。
# 2026-11-29 jlc_rotation.py の戻しの回転が逆向きだったので、基板で90°・270°に置いた部品の補正が180°ずれていた。直して出し直し、
# 電解（C46528099 180→0）・TVS（C113998 180→0）・FET（C145537 90→270）・ESD（C85364 0→180）・水晶（C5308003 180→0、対称なので実害なし）を直した。
# EasyEDAの図形でも確かめた: 電解は1番（＋、シルクの面取り側）が左、SMBJ30Aは1番＝カソードが左でKiCadと同じ向き（補正0）、
# FETはEasyEDAでピンが下・KiCadでピンが左（反時計回りに90°＝LQFPと同じ関係なので補正270）
ROT = {"C46528099": 0, "C113998": 0, "C37704": 180, "C2481": 0, "C2286": 180, "C246766": 180, "C225449": 180,
       "C157991": 180, "C157993": 180, "C385834": 180, "C83454": 0, "C145537": 270, "C318884": 0, "C47773": 270,
       "C543035": 0, "C730123": 270, "C558419": 90, "C85364": 180, "C22438481": 0, "C2862344": 270, "C5308003": 0, "C98732": 0, "C13564": 0,
       # 逆接保護のゲートのツェナー BZT52C12（2026-11-29、補正0°・誤差0.01mm。1番＝K が左でKiCadと同じ）
       "C19077410": 0,
       # エンコーダ2のバッファ UMW SN74LVC1G17DBVR（2026-11-29 TIのDBVT C2862344から変更。補正180°、誤差0.04mm。EasyEDAはピンの列が縦）
       "C7394021": 180,
       # 絶縁CAN（2026-11-29）: ISO1044BDR（EasyEDAはピンが下、KiCadはピンが左＝LQFPと同じ関係、補正270°・誤差0.12mm）、
       # L78M05ABDT-TR（DPAK、ピン1・3が左でKiCadと同じ向き、補正0°。タブのパッド番号がEasyEDAは4・KiCadは2で照合の誤差は大きく出る）
       "C2878225": 270, "C58069": 0,
       # 2026-12-03 U6をISO1044BDR（C2878225、JLCの棚に2個）→同じチップのチューブ品ISO1044BD（C2878198）。EasyEDAのパッドの並び・向きは同じで補正270°（jlc_rotation.py、ランドの幅の違いで誤差0.30mm・中心のずれ0）
       "C2878198": 270,
       # 2026-12-04 U6 を TPT71044-SOAR（C37730598、WSOP-8 幅広）へ。EasyEDA の SOIC-8_L7.5-W5.9-P1.27-LS11.5 と KiCad の向きが同じで補正0°（jlc_rotation.py、誤差0.03mm）
       "C37730598": 0,
       # 2026-11-29 取付費を減らす置き換え。EasyEDAのパッドの並び・番号（SMBJ30A・SS16は1番＝K が左、水晶は1・3番が対角）が前の品と同じなので補正も同じ0°
       "C19077584": 0, "C18199176": 0, "C13738": 0,
       # シャント RLM25FEGMR50M（2026-11-28 専用ランド。jlc_rotation.py で補正0°・JLCのパッドの重心と本体の中心のずれ0）
       "C710260": 0,
       # 2026-12-03 シャントを1mΩ RLP25FEGR001（C459678）へ。同じ専用ランドで補正0°（jlc_rotation.py、中心のずれ0、EasyEDAのパッドの形の違いで誤差0.87mm）
       "C459678": 0,
       # GLxのショットキー RB160M-30（2026-11-29 jlc_rotation.py で補正0°・誤差0.02mm。EasyEDAはSOD-123FLの形）
       "C7502715": 0,
       # 入力ハイブリッド電解 HHXF630ARA820MJA0G（2026-12-01、C46528099から変更。EasyEDA未登録のため暫定0°、JLCプレビューで＋が下＝VBUS側を必ず目視）
       "C20233763": 0}
# JLC（EasyEDA）の部品の原点が、KiCadのフットプリントの原点からずれている部品の補正（KiCadの0°のときの座標、mm、y下向き）。
# L78M05（DPAK）はKiCadのTO-252-2の原点がピンから5.04mm、EasyEDAは3.48mm右なので、JLCの原点はKiCadの(-1.56, 0)
# FET（SO-8FL、C145537）はKiCadの原点が本体の中心でピンの列から2.747mm、EasyEDAの原点はピンの列から1.811mmなので(-0.936, 0)。
# 補正なしだとQ1〜Q7がドレイン側へ0.94mmずれ、ピン1〜4とパッドの重なりが0.06mmになっていた（査読r1130の#1、2026-12-01）
OFS = {"C58069": (-1.56, 0.0), "C145537": (-0.936, 0.0)}
# 手はんだする部品（JLCのBOM・CPLから外し、pancake_bom_hand.csv に出す）。コネクタだけ（2026-11-26 本人方針。表面実装部品は全てJLCで実装）。BOM.md と対応させる
HAND = {"C98732": "XT60", "C385834": "RJ45", "C-00159": "RJ45", "C157993": "JST PH", "C225449": "JST XA",
        # 2026-11-29 CANのジャンパ（JP1〜JP4）を2.54mmピンヘッダに。ジャンパピン（C100114）×4は基板の部品ではないので別に買う
        "C124375": "ピンヘッダ 1x2", "C49257": "ピンヘッダ 1x3",
        # 2026-12-04 SWD（J7）をST-Link V2互換品と同じ並びの2x5ボックスヘッダに
        "C492442": "ボックスヘッダ 2x5"}


def run(*a):
    r = subprocess.run([K, *a], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit("kicad-cli 失敗: %s\n%s%s" % (" ".join(a), r.stdout, r.stderr))
    return r.stdout


def main():
    os.makedirs(GBR, exist_ok=True)
    for f in os.listdir(GBR):
        os.remove(os.path.join(GBR, f))
    layers = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
    run("pcb", "export", "gerbers", "--check-zones", "--subtract-soldermask", "-l", layers, "-o", GBR, PCB)
    run("pcb", "export", "drill", "--format", "excellon", "--drill-origin", "absolute", "--excellon-units", "mm",
        "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2", "-o", GBR + os.sep, PCB)
    zp = os.path.join(OUT, "pancake_gerber.zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(GBR)):
            z.write(os.path.join(GBR, f), f)

    # BOM（回路図のネットリストから。LCSC番号でまとめる）
    xml = os.path.join(OUT, "pancake.xml")
    run("sch", "export", "netlist", "--format", "kicadxml", "-o", xml, SCH)
    groups, missing = {}, []
    for c in ET.parse(xml).getroot().find("components"):
        p = {x.get("name"): x.get("value") for x in c.findall("property")}
        if "dnp" in p or "exclude_from_bom" in p:
            continue
        ref, val = c.get("ref"), c.findtext("value")
        fp = (c.findtext("footprint") or "").split(":")[-1]
        lcsc = p.get("LCSC", "")
        if not lcsc:
            missing.append(ref)
        g = groups.setdefault((lcsc, val, fp), [])
        g.append(ref)
    key = lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0))
    order = lambda t: key(sorted(t[1], key=key)[0])
    # 同じLCSC番号が値の書き方違いで複数行になるとJLCが重複として数量0にするので、LCSC番号とフットプリントで1行にまとめる
    merged = {}
    for (lcsc, val, fp), refs in sorted(groups.items(), key=lambda t: -len(t[1])):
        k = next((m for m in merged if lcsc and m[0] == lcsc and m[2] == fp), (lcsc, val, fp))
        merged.setdefault(k, []).extend(refs)
    groups = merged
    hand = {k: v for k, v in groups.items() if k[0] in HAND}
    groups = {k: v for k, v in groups.items() if k[0] not in HAND}
    with open(os.path.join(OUT, "pancake_bom_jlc.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (lcsc, val, fp), refs in sorted(groups.items(), key=order):
            w.writerow([val, ",".join(sorted(refs, key=key)), fp, lcsc])
    with open(os.path.join(OUT, "pancake_bom_hand.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Qty", "Footprint", "LCSC Part #"])
        for (lcsc, val, fp), refs in sorted(hand.items(), key=order):
            w.writerow([val, ",".join(sorted(refs, key=key)), len(refs), fp, lcsc])
    bom_refs = {r for refs in groups.values() for r in refs}
    ref_lcsc = {r: k[0] for k, refs in groups.items() for r in refs}

    # CPL
    pos = os.path.join(OUT, "pos.csv")
    run("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both", "--exclude-dnp", "-o", pos, PCB)
    rows, unknown = [], set()
    with open(pos, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ref = r["Ref"]
            if ref not in bom_refs:
                continue
            rot = float(r["Rot"])
            lc = ref_lcsc.get(ref, "")
            px, py = float(r["PosX"]), float(r["PosY"])
            if lc in OFS:    # 基板上の回転（反時計回り、y下向きの座標）でずらす。pos.csv のYは上向き
                a = math.radians(rot)
                dx, dy = OFS[lc]
                bx, by = dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)
                px, py = px + bx, py - by
            if lc in ROT:
                rot += ROT[lc]
            elif not re.match(r"^[RC]\d", ref):
                unknown.add(ref)
            rows.append([ref, "%.4fmm" % px, "%.4fmm" % py,
                         "Top" if r["Side"] == "top" else "Bottom", "%g" % (rot % 360)])
    os.remove(pos)
    with open(os.path.join(OUT, "pancake_cpl_jlc.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(sorted(rows, key=lambda t: key(t[0])))
    no_pos = sorted(bom_refs - {r[0] for r in rows}, key=key)
    print("gerber:", zp)
    print("JLC: BOM %d行 / 部品%d個、CPL %d個。手はんだ: %d行 / %d個" % (
        len(groups), len(bom_refs), len(rows), len(hand), sum(len(v) for v in hand.values())))
    if missing:
        print("LCSC番号なし:", ",".join(sorted(missing, key=key)))
    if unknown:
        print("回転の補正が未照合（JLCのプレビューで要確認）:", ",".join(sorted(unknown, key=key)))
    if no_pos:
        print("CPLに無い（基板に無い）:", ",".join(no_pos))


if __name__ == "__main__":
    main()
