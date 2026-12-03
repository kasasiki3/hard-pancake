# 追加シナリオ（735 の D=0.5、PWM 40kHz、スイッチング損失の感度）を既存の応答ファイルで解く。モデルは sim/thermal_fast.py（読むだけ、変更なし）
import os, sys, math
os.environ["CU_I"] = "18e-6"
ROOT = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ"
sys.argv = [sys.argv[0]]
sys.path.insert(0, ROOT + "/sim")
import numpy as np
import thermal_fast as TF
TC, T5 = TF.TC, TF.T5
FETS = TF.FETS
M = TF.Model("plate", tend=1800.0)

def scen735(i, D):
    VB, FSW, RDS = T5.VB, T5.FSW, T5.RDS25
    ibat = i * D
    fet = {"Q5": (i**2 * D, T5.psw(i) if D < 1 else 0.0), "Q6": (i**2 * (1 - D), T5.VSD * i * 2 * T5.TDT * FSW if D < 1 else 0.0),
           "Q4": (i**2, 0.0), "Q7": (ibat**2, 0.0)}
    cu = [("Net-(J3-Pin_1)", [("Q4", "5", 1.0)], [("J3", "1")], i**2),
          ("Net-(C46-Pad2)", [("Q4", "1", 1/3), ("Q4", "2", 1/3), ("Q4", "3", 1/3)], [("R13", "1")], i**2),
          ("Net-(J4-Pin_1)", [("Q5", "1", 1/3), ("Q5", "2", 1/3), ("Q5", "3", 1/3)], [("J4", "1")], i**2 * D)]
    if D < 1:
        cu += [("Net-(J4-Pin_1)", [("Q6", "5", 1.0)], [("J4", "1")], i**2 * (1 - D)),
               ("Net-(C47-Pad2)", [("Q6", "1", 1/3), ("Q6", "2", 1/3), ("Q6", "3", 1/3)], [("R15", "1")], i**2 * (1 - D))]
    shunt = {"R13": T5.RSH * i**2}
    if D < 1: shunt["R15"] = T5.RSH * i**2 * (1 - D)
    split = [("R13", "2", 1.0)]; hs = [("Q5", "5", 1.0)]
    cu += [("Net-(J1-Pin_2)", [("J1", "2", 1.0)], [("Q7", "5")], ibat**2),
           ("GND", split, [("Q7", "1"), ("Q7", "2"), ("Q7", "3")], ibat**2),
           ("VBUS", hs, [("J1", "1")], ibat**2)]
    return dict(name="735 D=%.2f" % D, fet=fet, cu=cu, shunt=shunt, ibat=ibat)

orig = TC.scen
def patched(key):
    if key.startswith("d735_"):
        i, D = key[5:].split("_"); return scen735(float(i), float(D))
    return orig(key)
TC.scen = patched

def run(key, I, tend=1800, label=""):
    t, T, sc = M.sim(key, I)
    y = T[:, :7].max(axis=1)
    k = int(np.argmax(y >= 150))
    t150 = t[k] if y[k] >= 150 else float("inf")
    hot = FETS[int(np.argmax(T[min(len(t)-1, int(np.searchsorted(t, min(tend, t150 if t150 < 1e9 else tend)))), :7]))]
    return t, T, y, t150, hot

def temp_at(t, y, x): return float(np.interp(x, t, y))

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
