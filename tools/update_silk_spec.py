"""基板名と裏の仕様のシルクを今の設計に合わせる（2026-12-04）。
- 名前: HARD PANCAKE r1 → PANCAKE ESC V1（表・裏）
- OUT: 50A pk / 6A cont → 40A pk / 13A cont（readme の定格: ピーク 40A、連続は放熱なしで 13〜15A の下限）
- CSA: 0.5mR x40 → 1mR x20（2026-12-03 にシャント 1mΩ・CSA 20 倍へ変更済み）
- EXT 30A FUSE REQ は消す（本人の指示）
PWM: 20-40kHz (6x) は readme の PWM 周波数（20〜40kHz）と同じなのでそのまま。"""
import sys
import pcbnew
P = sys.argv[1] if len(sys.argv) > 1 else "kicad/pancake.kicad_pcb"
b = pcbnew.LoadBoard(P)
REP = {"HARD PANCAKE r1": "PANCAKE ESC V1", "OUT: 50A pk / 6A cont": "OUT: 40A pk / 13A cont",
       "CSA: 0.5mR x40 +-70A": "CSA: 1mR x20 +-70A"}
keep = []
for d in list(b.GetDrawings()):
    if d.GetClass() != "PCB_TEXT":
        continue
    t = d.GetText()
    if t in REP:
        d.SetText(REP[t]); print(t, "->", REP[t])
    elif t == "EXT 30A FUSE REQ":
        keep.append(d); b.Remove(d); print("removed", t)
b.Save(P)
