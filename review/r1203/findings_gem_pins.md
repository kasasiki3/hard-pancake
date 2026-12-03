# 設計査読 r1203 結果（担当: 回路図・ネットリストとデータシートの機械照合）

担当モデル: Gemini 4 Neon (Medium)

## 重い順の一覧

| 重大度 | 件名 | 場所 | 概要 |
|---|---|---|---|
| 確認要 | 電解コンデンサ C1〜C3（C20233763）の CPL 回転角が暫定 0°（既知） | C1〜C3, `kicad/production/pancake_cpl_jlc.csv`, `tools/export_jlc.py` L51 | EasyEDA 未登録のため JLC プレビューでの極性目視（＋が下＝VBUS 側）が必須 |
| 軽微 | `readme.md` の JLC 実装個数表記が古い（131 個 → 実体 137 個） | `readme.md` L347 | ゲート抵抗 R44〜R49（6 個）追加後、`BOM.md`・`発注メモ.md`・BOM/CPL CSV は 137 個だが `readme.md` のみ 131 個のまま |
| 軽微 | `pancake.xml` と BOM CSV 間の Comment 表記ゆれ 2 件（実害なし） | C17 (`pancake_bom_jlc.csv`), J6 (`pancake_bom_hand.csv`) | 同一 LCSC 番号の統合による表記差（C17: `100nF 50V`→`100nF`、J6: `エンコーダ2`→`エンコーダ1`）。発注部品は一致 |

> **担当観点の総評**: 致命・重大なピン誤接続、極性反転、フットプリント不整合、LCSC 品番パッケージ不一致は **0 件**。全 IC・能動部品のピン番号→ネット対応、フットプリントの物理パッド配置・シルク極性記号、電源・未接続・露出パッド処理、BOM/XML/CPL の整合をスクリプトで機械照合し、問題ないことを確認した。

---

## 詳細指摘

### 1. [確認要] 電解コンデンサ C1〜C3（C20233763）の CPL 回転角（既知事項の再確認）
- **場所**: `C1` (31.50, 41.70 mm), `C2` (48.90, 42.00 mm), `C3` (66.30, 42.00 mm) / F.Cu / `kicad/pancake.kicad_pcb`, `kicad/production/pancake_cpl_jlc.csv`, `tools/export_jlc.py` L51
- **根拠**:
  - 基板上は `CP_Elec_10x10.5`（rot=90°）で pad 1 (`+`, `VBUS`) が +Y 側（y=45.9〜46.2 mm）、pad 2 (`-`, `GND`) が -Y 側（y=37.5〜37.8 mm）、F.Silkscreen の極性マークも pad 1 側にあることを `pcbnew` スクリプト（`review/r1203/work_gem_pins/check_silk_cpl.py`）で確認。
  - 部品本体 `HHXF630ARA820MJA0G`（`C20233763`）は φ10×10.0 mm（H max 10.5 mm、サイズコード JA0、標準端子 `ARA`）であり、`CP_Elec_10x10.5`（パッド 4.4×2.5 mm、内側間隔 4.0 mm）に適合。
  - ただし EasyEDA 未登録のため CPL 回転補正は暫定 `0°`（CPL 出力 `Rotation=90`）であり、実装着向きは未確認（`発注メモ.md` L49 に既記）。
- **直し方**: 発注画面の 3D/部品配置プレビューで C1〜C3 の面取り側（＋）が下（VBUS 側）を向いていることを目視確認し、逆なら `export_jlc.py` の `ROT["C20233763"]` を 180° へ修正して CPL を再出力する。代償なし。

### 2. [軽微] `readme.md` の JLC PCBA 実装個数表記が古い（131 個 → 137 個）
- **場所**: `readme.md` L347
- **根拠**:
  - `readme.md` L347: 「表面実装部品 131 個はすべて JLC 実装」
  - 実測（`review/r1203/work_gem_pins/check_bom_and_xml.py`・`check_bom_md.py`）: `pancake_bom_jlc.csv`（45 行・**137 個**）、`pancake_cpl_jlc.csv`（**137 個**）、`BOM.md` JLC 実装欄（45 行・**137 個**）、`発注メモ.md` L8〜9（45 行・**137 個**）がすべて 137 個で一致。ゲート抵抗 R44〜R49（6 個）追加時の更新漏れ。
- **直し方**: `readme.md` L347 の `131 個` を `137 個` へ修正する。代償なし。

### 3. [軽微] `pancake.xml` と BOM CSV 間の Comment（Value）表記ゆれ 2 件（実害なし）
- **場所**: `C17`（`review/r1203/pancake.xml` vs `kicad/production/pancake_bom_jlc.csv` L5）、`J6`（`review/r1203/pancake.xml` vs `kicad/production/pancake_bom_hand.csv` L3）
- **根拠**:
  - `check_bom_and_xml.py` の全 177 部品照合で検出。`C17` は XML 上 `100nF 50V` だが `export_jlc.py` L100〜104 が同一 LCSC（`C307331`）を 1 行にまとめるため `Comment="100nF"` に統合されている。同様に `J6`（`エンコーダ2`）は `J5`（`エンコーダ1`）と同一 LCSC（`C225449`）のため `Comment="エンコーダ1"` に統合されている。
  - LCSC 品番・フットプリント・数量はいずれも完全一致しており、発注上の実害はない。
- **直し方**: 必須ではないが、紛らわしさをなくすなら `C17` の回路図 Value を他の `C307331` と同じ `100nF` に揃える（または `J5`/`J6` の Hand BOM Comment を `エンコーダ (XA 6P)` 等にする）。代償なし。

---

## 問題なしと確認した項目（1行サマリ）

- **U3（STM32G474CBT6, LQFP-48）全 48 ピン照合**: 問題なし（`STM32G431CBT6.pdf` Table 12 と 48/48 ピン一致、使用 25 ピンの AF/ADC/COMP/DAC/SWD 機能を全確認。G474 差分は `readme.md` 記載の DS12288/RM0440 確認済み内容と整合）。
- **U2（DRV8323RHRGZR, VQFN-48+EP）全 49 ピン・設定抵抗・降圧照合**: 問題なし（`drv8323r.pdf` Table 6-4 / Fig 6-7 と 49/49 ピン一致。MODE=GND→6x PWM、GAIN=DVDD→40V/V、IDRIVE=75k→60/120mA、VDS=75k→0.26V［p.41 Fig 8-23/24］、FB=100k/18k→5.015V、nSHDN=100k→VBUS［p.47］を確認）。
- **U6（ISO1044BDR, SOIC-8）全 8 ピン照合**: 問題なし（`ISO1044.pdf` p.3 と 8/8 ピン一致。PA12→pin2 TXD、PA11←pin3 RXD、GND/GND_ISO 絶縁境界の分離を確認）。
- **U10（L78M05ABDT-TR, TO-252-2 / DPAK）全 3 ピン・物理配置照合**: 問題なし（`L78M05.pdf` p.3 Fig 2 DPAK 上面図と基板上の実パッド座標［左タブ=pad2 GND_ISO、右下=pad1 IN、右上=pad3 OUT］の一致を確認）。
- **U1（RT9013-33GB, SOT-23-5, C47773）全 5 ピン照合**: 問題なし（1=VIN, 2=GND, 3=EN, 4=NC, 5=VOUT。ただし手元 PDF なしのため Web 公開仕様で照合、原本確認は未確認）。
- **U7〜U9（UMW SN74LVC1G17DBVR, SOT-23-5, C7394021）全 15 ピン・5V トレラント照合**: 問題なし（`SN74LVC1G17DBVR_UMW(C7394021).pdf` p.1〜2, 4〜5 で 1=NC, 2=INA, 3=GND, 4=OUTY, 5=VCC、および Abs Max VI=-0.5〜7V・推奨 VIN=0〜5.5V による VCC=3.3V 時 5V 入力許容を確認）。
- **U4・U5（SRV05-4-P-T7, SOT-23-6, C85364）全 12 ピン照合**: 問題なし（1=I/O1, 2=GND, 3=I/O2, 4=I/O3, 5=VBUS［U4=+3V3, U5=+5V］, 6=I/O4 NC。Web 公開仕様で照合）。
- **D2（BAT54C, SOT-23, C37704）・D6（ESDCAN24-2BLY, SOT-23, C246766）照合**: 問題なし（D2: 1=A1=+5V, 2=A2=SWD_5V, 3=共通K=U1 VIN/EN。D6: 1=CANH, 2=CANL, 3=GND_ISO。SOT-23 パッド 1/2/3 の物理配置一致。Web 公開仕様で照合）。
- **ダイオード・LED・TVS・ツェナー極性（D1, D3, D4, D5, D7〜D9, D10）**: 問題なし（全品 pad 1=K, pad 2=A、F.Silkscreen カソード記号が pad 1 側、ネット上の向きもすべて正常）。
- **パワー FET Q1〜Q7（NTMFS5C628NLT1G, SO-8FL, C145537）**: 問題なし（`C145537(MOSFET).pdf` p.6 Case 488AA と 1-3=S, 4=G, 5=D 一致。Q7 逆接保護の向き S=GND, D=BATT-(J1.2), G=R40/D10 も正常）。
- **水晶 Y1（X322516MLB4SI, C13738）・スイッチ SW1（TS-1187A-B-A-B, C318884）**: 問題なし（Y1: 1,3 対角=PF0/PF1, 2,4 対角=GND。SW1: 6.0mm 間隔の横ペア内部導通がフットプリント pad 1/2 と一致）。
- **未接続ピン・電源ピン・露出パッド・BOOT0/NRST/VREF+/VDDA**: 問題なし（未接続 11 ネットはすべて NC または未使用 I/O。U2.49 露出パッド［サーマルビア 25 本］・U10.2 タブ・全 VDD/VSS/VDDA/VSSA/VBAT/PGND/DGND/AGND/BGND 接続済み。BOOT0=R18 10kΩ→GND、NRST=C37 100nF+SW1+J7.4、VREF+・VDDA=+3V3［VREFBUF 無効前提は `readme.md` 明記］。実装部品の裏面配置なし）。
- **自作フットプリント・シンボル（`kicad/pancake.pretty`, `kicad/pancake.kicad_sym`）**: 問題なし（`XT60PW-M_1plus_2minus`［pad 1=+ VBUS, pad 2=- BATT-］、`RJ45_7810-8P8C`、`RLM25_Shunt_Pad3.1x4.0mm`、および自作シンボル 5 種のピン番号とパッド番号の一致を確認）。
- **XML・BOM・CPL・LCSC 品番パッケージ照合**: 問題なし（`r1203/pancake.xml` と `kicad/production/pancake.xml` 差分 0、`r1203/jlc/*` と `kicad/production/*` 完全一致、JLC BOM 45 行 137 個・CPL 137 個・Hand BOM 6 行 10 個・`BOM.md` の数量完全一致。全 50 LCSC 品番の実物パッケージ・定格とフットプリントの適合を確認）。

---

## 見た項目の一覧

| 項目 | 手段 | 結果 |
|---|---|---|
| U3（STM32G474CBT6）全 48 ピン・AF 照合 | `verify_all_pins.py`・`check_umw_and_af.py`（`STM32G431CBT6.pdf` Table 12 抽出＋`netlist.txt` 突き合わせ） | 問題なし（48/48 一致、使用 25 ピン機能一致） |
| U2（DRV8323RHRGZR）全 49 ピン・設定値照合 | `verify_all_pins.py`・`check_drv_vals.py`（`drv8323r.pdf` Table 6-4, Fig 8-23/24, p.47） | 問題なし（49/49 一致、設定値・降圧計算一致） |
| U6（ISO1044BDR）全 8 ピン照合 | `extract_datasheets.py`・`verify_all_pins.py`（`ISO1044.pdf` p.3） | 問題なし（8/8 一致） |
| U10（L78M05ABDT-TR）ピン・DPAK 物理配置照合 | `l78m05_p3.png` 目視＋`verify_footprint_geometry.py`（`pcbnew`） | 問題なし（3/3・タブ位置一致） |
| U7〜U9（UMW SN74LVC1G17DBVR）ピン・5V 許容照合 | `extract_datasheets.py`・`check_umw_and_af.py`（`SN74LVC1G17DBVR_UMW(C7394021).pdf` p.1〜5） | 問題なし（15/15 一致、VI max 7V 確認） |
| Q1〜Q7（NTMFS5C628NLT1G）ピン・物理配置照合 | `extract_tables.py`・`verify_footprint_geometry.py`（`C145537(MOSFET).pdf` p.6） | 問題なし（7 個×5 ピン一致、Q7 向き正常） |
| U1, U4, U5, D2, D6, Y1, SW1 ピン・物理配置照合 | Web 公開データシート情報＋`verify_all_pins.py`・`verify_footprint_geometry.py` | 問題なし（手元 PDF なし品は Web 照合、原本は未確認） |
| ダイオード・LED・電解（D1, D3〜D5, D7〜D10, C1〜C3）極性・シルク照合 | `check_silk_cpl.py`（`pcbnew` で pad 1/2 ネットと F.Silkscreen 記号側を照合） | 問題なし（全品 pad 1=K/+ で一致。C1〜C3 の CPL 0° は確認要） |
| 自作フットプリント・シンボル照合 | `kicad/pancake.pretty/*`・`kicad/pancake.kicad_sym` 読込＋`dump_pcb_pads.py` | 問題なし |
| 未接続ピン・電源・露出パッド・裏面実装チェック | `netlist.txt`・`dump_pcb_pads.py`（`pcbnew`） | 問題なし（裏面は TP6 点のみ、実装部品 0） |
| XML / BOM.md / JLC BOM / Hand BOM / CPL 整合 | `check_bom_and_xml.py`・`check_bom_md.py`・`check_silk_cpl.py` | 軽微 2 件（`readme.md` 個数表記 131→137、Comment 統合差 2 件） |
| 全 LCSC 品番（JLC 45 種＋手はんだ 5 種）実物パッケージ・定格照合 | Web 検索（LCSC/メーカー仕様）＋`pancake_bom_jlc.csv`・`pancake_bom_hand.csv` 突き合わせ | 問題なし（全 50 種パッケージ・定格適合） |

=== CODEX DONE (exit 0) ===
