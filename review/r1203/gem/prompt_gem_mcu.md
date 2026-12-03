モータドライバ基板「固いパンケーキ」の設計査読の1担当です。

出力・findingsまで全部日本語で書け。冒頭に自分のモデルIDを自己申告せよ。
成果物は必ず `review/r1203/findings_gem_mcu.md` にファイルとして直接書け。計算・スクリプト・ログは `review/r1203/work_gem_mcu/` の中にだけ作ってよい。それ以外のファイル（kicad/・tools/・sim/・readme 等）は一切変更するな。
途中経過も findings へ随時追記し、書き終えたら最終行に `=== CODEX DONE (exit 0) ===` と書け。
日本語ファイルはPowerShellの Get-Content / Set-Content / Out-File を使わず、エディタツールかbash（`bash -lc "cat file"`）で読み書きせよ。
浅く広くより、実際にファイルを読み・計算し・データシートで裏取りした指摘を優先せよ。あなたの担当は下の「担当観点」だけ。他の観点は別の査読者が見ている。

## 対象（作業ディレクトリ = プロジェクトルート `C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ`）

- `readme.md` 仕様・決定事項・経緯・ファームの前提・未確認リスト。**まず担当に関係する部分を読む。決定済み事項は再提案しない。決定が電気的・熱的・製造的に間違っている場合だけ指摘する。** 経緯の段落には既に検討して採らなかった案と理由がある。再提案するなら理由のどこが誤りかを示せ。
- `AGENTS.md`（本人の方針と過去の失敗）、`BOM.md`（決定済み部品）、`設計チェック.md`、`review/r1130/まとめ.md`・`修正報告.md`、`review/r1128/まとめ.md`（前回までの査読と反映。直したものを再指摘しない。直したはずが直っていなければ指摘する）。`bom_lookup.json` は値違いを拾っているので根拠にしない。
- `review/r1203/netlist.txt` 全部品・全ピン→ネット（今回の版。これが正）、`pancake.xml`（同じ内容のXML、Value・Footprint・LCSC等のフィールドあり）
- `review/r1203/pos.csv` 部品座標・回転・面、`drc.rpt`、`erc.rpt`、`base_commit.txt`
- `review/r1203/img/F.Cu.png In1.Cu.png In2.Cu.png B.Cu.png F.Fab.png`（400dpi）、`sch_1..4.png`／`sch.pdf` 回路図
- `kicad/pancake.kicad_pcb` 基板の原本（S式。座標・線幅・ゾーン・ビアは画像でなくここをpythonで読んで確かめる。KiCad 10 同梱のpython `C:/Program Files/KiCad/10.0/bin/python.exe` で `import pcbnew` が使える）、`kicad/*.kicad_sch` 回路図原本、`kicad/pancake.pretty/` 自作フットプリント、`kicad/pancake.kicad_dru` 独自ルール
- `kicad/production/` JLC用 BOM/CPL/ガーバー/`発注メモ.md`
- `tools/` 生成スクリプト（gen_pcb.py, gen_sch.py, export_jlc.py, check_pcb.py 等）
- `sim/` 既存のシミュと結果（`検証_50A_FOC.md`, `検証_25A.md`, `loopL/`）。LTspice `%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe`、numpy/scipy あり
- `datasheet/` DRV8323R、NTMFS5C628NL(C145537)、STM32G431（G474と同ピン）、ISO1044、L78M05、シャント、SN74LVC1G17 ほか。PDFは `python -c "import fitz"`（PyMuPDF）でテキスト抽出できる。手元に無いデータシートはWebで探してよいが、取れなければ「未確認」と書く

制約（本人の方針、守ること）:
- 裏面に実装部品を置かない（JLCは片面実装）。
- パッドの中にビアを打たない（穴埋めは有料）。有料オプションが要る案は費用とオプションなしの代替案を並べる。
- 決定済みの部品は変えない前提。部品を足すならJLCのBasic→Preferred→拡張（取付費$3/種類）の順。
- 部品の差し替え案は、保護の余裕が少しでも悪くなるなら悪化を先に書き、勧めない。
- 内層は0.5oz（決定済み）。ハード上限はピーク40A（決定済み）。

## 書き方

冒頭に「重い順の一覧（1行1件）」を置き、続けて各項目を詳しく。重大度は 致命／重大／軽微／改善案／確認要。各項目に:
- 場所: Ref.ピン、ネット名、座標(mm)、層、ファイル名
- 根拠: データシートのページ・表番号、計算式と数値、スクリプトと結果。推測は「推測」と明記
- 直し方: 具体的に（部品値、接続、配置、線幅、ビア本数）と代償
一般論の羅列は不要。この設計の具体的な問題だけを書け。確認できなかったものは「未確認」とし「問題なし」に読み替えるな。問題が見つからない項目は「問題なし（確認した内容）」と1行。最後に「見た項目の一覧（項目・手段・結果）」を付けよ。

## 担当観点

担当観点: STM32G474CBT6 まわりのデジタル設計とピン割当（readmeのピン割当表と回路図の一致も含む）。
- 全ピンのAF割当の成立（TIM1 CH/CHN、BKIN、FDCAN、SPI/SSI、エンコーダのTIMx CH1/CH2・Z、ADC、COMP、DAC、SWD、USART等）をデータシートのAF表で1つずつ確認。同時に使う機能同士の衝突（同じタイマ、同じDACチャネル）を洗う。
- クロック（16MHz水晶 X322516MLB4SI＋10pF×2）、NRST（リセットボタン・容量）、BOOT0/PB8、SWDコネクタのピン配置（JST PH 5ピン）、電源ピンのデカップリング。
- エンコーダ2ポート：ENC1 3.3V（ABZ/SSI）と ENC2 5V（ABZ、SN74LVC1G17 バッファ）の電圧レベル・プルアップ・ESD（SRV05-4）・コネクタ給電の保護（短絡時）。5Vトレラントでないピンへの5V入力がないか。
- DRV8323RH との接続（INHx/INLx、ENABLE、nFAULT、CAL）の初期状態：MCUリセット中・書き込み中にゲートがオンしないか（プルダウンの有無、DRVの内部プルダウン値）。
- LED、ジャンパ、テストポイント。
