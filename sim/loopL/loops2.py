"""L2_<相>_<格子>.json から代表的な経路のループインダクタンス（I^T·L·I、銅と部品の胴だけ。FETの中とパッケージは含まない）を出す。
使い方: python sim/loopL/loops2.py sim/loopL/L2_A_0.5.json"""
import json, sys
import numpy as np
sys.path.insert(0, "sim/loopL")
from extract2 import PH

f = sys.argv[1]
d = json.load(open(f, encoding="utf-8"))
P = PH[d["phase"]]
names, L = d["names"], np.array(d["L_nH"])


def Lp(path, w=None):
    # path: [(入る端子, 出る端子)]。端子の電流の向きは「端子からネットへ入り基準へ出る」。基準の端子は None と書く
    I = np.zeros(len(names))
    for a, b in path:
        if a is not None: I[names.index(a)] += 1
        if b is not None: I[names.index(b)] -= 1
    return float(I @ L @ I)


hs, ls, sh, ntp = P["hs"], P["ls"], P["sh"], P["ntp"]
c45, c60 = P["c45"]; cin = P["cin"][0]
I45 = lambda c: [(c + ".a", None), (hs + ".S", None), (ls + ".S", c + ".b")]
v = lambda p: np.array([sum((1 if a == k else 0) - (1 if b == k else 0) for a, b in p) for k in names], float)
Ihf = 0.5 * v(I45(c45)) + 0.5 * v(I45(c60))
print("%s相（格子 %smm）" % (d["phase"], d["pitch"]))
print("  高周波ループ（%s・%s → 高側 → 低側 → 戻る、2個に半分ずつ） %.2f nH" % (c45, c60, Ihf @ L @ Ihf))
print("  %s 経由のループ（シャントを通る）                    %.2f nH" % (cin, Lp([(cin + ".a", None), (hs + ".S", None), (ls + ".S", sh + ".a"), (sh + ".b", cin + ".b")])))
print("  高側ゲート（GHx → %s.G … %s.S → SHx）               %.1f nH" % (hs, hs, Lp([(None, hs + ".G"), (hs + ".S", "U2.SH")])))
print("  低側ゲート（GLx → %s.G … %s.S → シャント → DRVのGND）%.1f nH" % (ls, ls, Lp([(None, ls + ".G"), (ls + ".S", sh + ".a"), (sh + ".b", "U2.GND")])))
print("  低側ゲートのクランプ（GLx → %s → DRVのGND）           %.1f nH" % (P["dcl"], Lp([(None, P["dcl"] + ".K"), (P["dcl"] + ".A", "U2.GND")])))
