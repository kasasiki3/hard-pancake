"""2026-12-02 grid02.npz の各FET（Q1〜Q7）のドレインパッド（5番）の中に、穴径0.25mmのビアを nx×ny 本足した格子を作る（パッド内ビアの熱の比較）。
使い方: python add_vip.py 2 3 grid_vip6.npz"""
import json, sys
import numpy as np
nx, ny, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
d = np.load("grid02.npz"); m = json.loads(str(d["meta"]))
v = list(d["vias"])
for q in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"):
    p = [p for p in m["parts"][q]["pads"] if p["num"] == "5"][0]
    x0, y0, x1, y1 = p["box"]; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for i in range(nx):
        for j in range(ny):
            v.append([cx + (i - (nx - 1) / 2) * 1.0, cy + (j - (ny - 1) / 2) * 1.0, 0.25, p["code"]])
np.savez_compressed(out, net=d["net"], vias=np.array(v), meta=d["meta"])
print(out, len(v) - len(d["vias"]), "vias added")
