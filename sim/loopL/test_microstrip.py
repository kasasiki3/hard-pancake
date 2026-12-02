"""検算: 幅0.25mmの線が平面の上（中心間0.245mm）を長さ20mm走り、先で平面へ短絡。手前の線と平面の間のインダクタンス。
空気のマイクロストリップのZ0（Wheeler）から L' = Z0/c ≈ 0.31 nH/mm → 約6.3nH。線が格子の節点の真上にある場合と、節点の間にある場合。"""
import sys, time
import numpy as np
sys.path.insert(0, "sim/loopL")
from peec import Net, solve

for p in (0.5, 0.25):
    for off in (0.0, 0.5):
        t0 = time.time()
        n = Net(); g = {}
        l, Wp, h = 20.0, 8.0, 0.245
        nx, ny = int(round(l / p)) + 1, int(round(Wp / p))
        yc = (ny // 2 + .5 + off) * p
        for i in range(nx):
            for j in range(ny):
                g[i, j] = n.node(i * p, (j + .5) * p, -h, "N")
        for i in range(nx):
            for j in range(ny):
                if i + 1 < nx: n.seg(g[i, j], g[i + 1, j], p, .035)
                if j + 1 < ny: n.seg(g[i, j], g[i, j + 1], p, .035)
        tr = [n.node(x, yc, 0, "N") for x in np.arange(0, l + 1e-9, .25)]
        for a, b in zip(tr, tr[1:]):
            n.seg(a, b, .25, .035)
        e = n.node(tr and l, yc, -h, "N")
        n.seg(tr[-1], e, .3, .3, tube=True)
        jn = int(round(yc / p - .5))
        T = {"T": [tr[0]], "B": [g[0, jn]]}
        names, L = solve(n, T, {"N": "B"}, merges=[[e, g[nx - 1, jn]]])
        print("格子 %.2f 線の位置 %s: L=%.2f nH（期待 約6.3nH） %.1fs" % (p, "節点の真上" if off == 0 else "節点の間", L[0, 0], time.time() - t0))
