"""検算: 幅W・長さlの平行平板（間隔h）を奥で短絡し、手前の辺の間のインダクタンス。解析解は μ0·h·l/W（端の効果で少し小さい）。"""
import sys, time
import numpy as np
sys.path.insert(0, "sim/loopL")
from peec import Net, solve

for p, W, l, h in ((0.5, 10, 20, 0.245), (0.25, 10, 20, 0.245), (0.5, 5, 10, 0.245)):
    t0 = time.time()
    n = Net(); g = {}
    nx, ny = int(round(l / p)) + 1, int(round(W / p))
    for z in (0, -h):
        for i in range(nx):
            for j in range(ny):
                g[i, j, z] = n.node(i * p, (j + .5) * p, z, "N")
        for i in range(nx):
            for j in range(ny):
                if i + 1 < nx: n.seg(g[i, j, z], g[i + 1, j, z], p, .035)
                if j + 1 < ny: n.seg(g[i, j, z], g[i, j + 1, z], p, .035)
    for j in range(ny):
        n.seg(g[nx - 1, j, 0], g[nx - 1, j, -h], .3, .3, tube=True)
    T = {"T": [g[0, j, 0] for j in range(ny)], "B": [g[0, j, -h] for j in range(ny)]}
    names, L = solve(n, T, {"N": "B"})
    print("pitch %.2f W=%g l=%g: L=%.3f nH  解析 μ0hl/W=%.3f nH  (%.1fs)" % (p, W, l, L[0, 0], 4e-7 * np.pi * h * l / W * 1e6, time.time() - t0))
