"""シャントの抵抗を変えて thermal_fast.py の定格表を出し直す（2026-12-03、0.5mΩ→1mΩ）。
熱回路の応答（sim/run/rating/resp_*_i18.npz、11/30の基板の格子 grid02）はそのまま使い、シャントの発熱 RSH·I² だけ変える。
12/03に足したシャントのSP側の放熱ビア・裏のベタは格子に入っていない（その分は安全側）。
使い方: CU_I=18e-6 python sim/rating_rsh.py 1e-3 [none plate]"""
import os, sys
sys.stdout.reconfigure(encoding="utf-8")
rsh = float(sys.argv[1]); hs = sys.argv[2:] or ["none", "plate"]
sys.argv = [sys.argv[0]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import thermal_fast as TF   # noqa: E402
TF.T5.RSH = rsh
print("RSH = %g mΩ" % (rsh * 1e3))
for h in hs:
    TF.rating(h)
