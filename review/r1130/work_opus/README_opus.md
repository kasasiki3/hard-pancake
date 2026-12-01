# work_opus（査読r1130・Opus）のファイル

- `raster.py` → `grid01.npz`（0.1mm）・`grid02.npz`（0.2mm）: 基板の銅を層・ネットごとに格子へ焼いたもの（KiCadのpythonで実行、11-30 00:18の基板）
- `dcgrid.py`: 直流の格子ソルバ。`vds_sense.py`・`vds_tap_alt.py`（VDS監視の銅箔の分）、`gnd_q7.py`・`q7_vias.py`（電池の戻り・BATT-）、`gnd_offset.py`（制御側のGND差）
- `thermal_q7.py`: Q7込みの過渡熱（sim/thermal_50A.py を import）。結果は `thq7_*_m*.log`。
  `thq7_rot50_初回_VBUSの発熱が過小.*` は最初の1本で、VBUSの発熱をXT60→3相の吸い込みを等電位にして計算したため過小（Q7の結果はほぼ同じ、findingsでは使っていない）
- `regen_ov.py`: 回生中の電池外れの計算
- `sense_route.py`: センス線の引き回し
- `spice/`: LTspice（`q7_plug.py` 逆接・挿抜、`glc_rerun.py` H73の再実行）
- `dfm/`: 製造規則・ビアとパッド・エッジ・シルク・絶縁の間隔
- `cpl_check.py`・`cpl_detail.py`: CPLとEasyEDAの図形の照合
- `ds/`: データシートのテキスト（照合用）、`img/`: 図の切り出し
