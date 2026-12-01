"""1) RLM25FEGMR50M (Ni/Snめっき + 0.6mm MnCu単板 + 1oz Cuパッド) 0.05mm 精密有限差分ソルバ
2) SNA / SPB / SNC の y=44.0 接合部の重なり幅・導通確認
3) F.Cu / B.Cu 画像から Q7周辺・U6周辺・5V降圧周辺のクロップ保存
"""
import math
import os
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")

# ------------------------------------------------------------------------------
# 1. RLM25FEGMR50M 精密2層(Cuパッド + RLM25単板[中央MnCu / 両端MnCu||NiSnめっき]) 0.05mm FDM
# ------------------------------------------------------------------------------
# Datasheet TRLM-256Z001A p.1:
#   L = 6.4 mm (-3.2..+3.2), W = 3.2 mm (-1.6..+1.6), C = 2.6 mm (electrode length on each side), t = 0.6 mm
#   Unplated center element length = L - 2*C = 6.4 - 5.2 = 1.2 mm (-0.6..+0.6)
#   Material: Metal Alloy Plate = Copper-Manganese Alloy (Manganin, rho ~ 44 uOhm*cm, TCR = +-75 ppm/C)
#   Electrode plating: Ni (~4um, rho=7e-8) + Sn (~8um, rho=11.5e-8) on bottom (and top/wraparound)
#     Sheet conductance of plating (1 face): G_pl = 4e-6/7e-8 + 8e-6/11.5e-8 = 57.1 + 69.6 = 126.7 S*sq (Rs_pl = 7.89 mOhm/sq)
#     2 faces (top+bottom wraparound): G_pl2 = 253 S*sq (Rs_pl2 = 3.95 mOhm/sq)
#   Sheet conductance of 0.6mm MnCu plate: G_mn = 0.6e-3 / 4.4e-7 = 1363.6 S*sq (Rs_mn = 0.733 mOhm/sq)
#   => Plated electrode region effective sheet resistance of RLM25 body itself:
#      1/(1363.6 + 253) = 0.618 mOhm/sq (still dominated 84% by MnCu alloy plate!)

h = 0.05  # mm
xs = np.round(np.arange(-3.80, 3.80 + 1e-9, h), 4)
ys = np.round(np.arange(-2.05, 2.05 + 1e-9, h), 4)
NX, NY = len(xs), len(ys)
XX, YY = np.meshgrid(xs, ys)

def run_rlm25(g_pl_sq=253.0, temp_c=25.0, trim_factor=1.0):
    f_cu = 1.0 + 0.00393 * (temp_c - 25.0)
    f_mn = 1.0 + 0.000075 * (temp_c - 25.0)
    f_sn = 1.0 + 0.00420 * (temp_c - 25.0)

    g_cu = (5.8e7 * 35e-6) / f_cu            # ~2030 S (Rs = 0.493 mOhm/sq @25C)
    g_mn = (0.6e-3 / 4.4e-7) / f_mn * trim_factor
    g_el = g_mn + g_pl_sq / f_sn             # MnCu plate + Ni/Sn plating in parallel

    pad1 = (XX >= -3.75) & (XX <= -0.65) & (np.abs(YY) <= 2.00)
    pad2 = (XX >= +0.65) & (XX <= +3.75) & (np.abs(YY) <= 2.00)
    cu_m = pad1 | pad2

    sh_m = (np.abs(XX) <= 3.20) & (np.abs(YY) <= 1.60)
    el_m = (np.abs(XX) >= 0.60) & sh_m
    ce_m = (np.abs(XX) <  0.60) & sh_m

    g_sh = np.zeros((NY, NX))
    g_sh[ce_m] = g_mn
    g_sh[el_m] = g_el

    # Solder vertical conductance per 0.05x0.05mm cell (t_solder=80um, rho=1.4e-7):
    g_sol = ((h * 1e-3) ** 2) / (1.4e-7 * 80e-6) # 0.223 S/cell

    N = 2 * NY * NX
    idx = np.arange(N).reshape(2, NY, NX)
    rows, cols, vals = [], [], []
    def add(a, b, g):
        rows.extend([a, b, a, b]); cols.extend([b, a, a, b]); vals.extend([-g, -g, g, g])

    for ax in (0, 1):
        a0 = idx[0, :-1, :] if ax == 0 else idx[0, :, :-1]
        b0 = idx[0, 1:, :]  if ax == 0 else idx[0, :, 1:]
        m0 = (cu_m[:-1, :] & cu_m[1:, :]) if ax == 0 else (cu_m[:, :-1] & cu_m[:, 1:])
        add(a0[m0], b0[m0], np.full(int(m0.sum()), g_cu))

        a1 = idx[1, :-1, :] if ax == 0 else idx[1, :, :-1]
        b1 = idx[1, 1:, :]  if ax == 0 else idx[1, :, 1:]
        m1 = (sh_m[:-1, :] & sh_m[1:, :]) if ax == 0 else (sh_m[:, :-1] & sh_m[:, 1:])
        ga = g_sh[:-1, :][m1] if ax == 0 else g_sh[:, :-1][m1]
        gb = g_sh[1:, :][m1]  if ax == 0 else g_sh[:, 1:][m1]
        add(a1[m1], b1[m1], 2.0 * ga * gb / (ga + gb))

    ov = cu_m & el_m
    add(idx[0][ov], idx[1][ov], np.full(int(ov.sum()), g_sol))

    G = sp.csc_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(N, N))
    act = np.zeros(N, bool); act[idx[0][cu_m]] = True; act[idx[1][sh_m]] = True

    # Kelvin tap: NT pad2 (radius 0.25mm centered at x=+-0.75, y=0.0)
    sp_tap = idx[0][((XX + 0.75)**2 + YY**2 <= 0.25**2) & pad1]
    sn_tap = idx[0][((XX - 0.75)**2 + YY**2 <= 0.25**2) & pad2]

    def solve_case(in_m, out_m):
        inj = idx[0][in_m & cu_m]
        fx  = idx[0][out_m & cu_m]
        keep = np.setdiff1d(np.where(act)[0], fx)
        q = np.zeros(N); q[inj] = 1.0 / len(inj)
        V = np.zeros(N)
        V[keep] = spl.spsolve(G[keep][:, keep].tocsc(), q[keep])
        return float(np.mean(V[sp_tap]) - np.mean(V[sn_tap])) * 1e3 # mOhm

    # 1) Datasheet p.3 standard inline test: left outer edge -> right outer edge
    r_inline = solve_case(XX <= -3.70, XX >= +3.70)
    # 2) Phase A / B actual geometry: Q2/Q4 source enters bottom of Pad1 (x in -3.4..-0.8, y >= 1.95),
    #    exits via SHUNT_GND_AB below Pad2 (x in +0.65..+3.75, y >= 1.95)
    in_fet = (YY >= 1.95) & (XX >= -3.45) & (XX <= -0.80)
    out_ab = (YY >= 1.95) & (XX >= +0.65) & (XX <= +3.75)
    r_ab = solve_case(in_fet, out_ab)
    # 3) Phase C actual geometry: Q6 source enters bottom of Pad1,
    #    exits 75% right edge (6 vias at x=+4.35 -> right edge XX >= +3.70) and 25% bottom edge (2 vias at y=+2.7)
    #    More accurately, represent actual 8 vias through surrounding GND flange!
    out_c = ((XX >= +3.70) & (np.abs(YY) <= 1.85)) | ((YY >= 1.95) & (XX >= +2.20))
    r_c = solve_case(in_fet, out_c)
    return r_inline, r_ab, r_c

# Calibrate trim_factor so r_inline at 25C = 0.5000 mOhm!
r0, _, _ = run_rlm25(253.0, 25.0, 1.0)
tf = r0 / 0.5000
ri25, rab25, rc25 = run_rlm25(253.0, 25.0, tf)
ri100, rab100, rc100 = run_rlm25(253.0, 100.0, tf)

lines = []
lines.append("=== RLM25FEGMR50M (0.6mm MnCu単板 + Ni/Snめっき + 1oz Cuパッド) 0.05mm精密解析 ===")
lines.append(f"  25C 基準(左右直線通電, トリミング校正後) : {ri25:.4f} mOhm")
lines.append(f"  25C A/B相 (下入->下出 コの字通電)       : {rab25:.4f} mOhm ({(rab25/ri25-1)*100:+.2f}%)")
lines.append(f"  25C C相   (下入->右6+下2ビア クランク)  : {rc25:.4f} mOhm ({(rc25/ri25-1)*100:+.2f}%)")
lines.append(f"  => A/B相 vs C相 の系統的ゲイン差        : {(rab25/rc25-1)*100:+.2f}% (C相が {abs(rc25/rab25-1)*100:.2f}% 低感度)")
lines.append(f"  100C 変化率: 基準={(ri100/ri25-1)*100:+.2f}%, A/B相={(rab100/rab25-1)*100:+.2f}%, C相={(rc100/rc25-1)*100:+.2f}%")

# Save crops from F.Cu.png and B.Cu.png
from PIL import Image
im_f = Image.open(os.path.join(ROOT, "review", "r1130", "img", "F.Cu.png"))
im_b = Image.open(os.path.join(ROOT, "review", "r1130", "img", "B.Cu.png"))
# A4 landscape: 297 x 210 mm at 400 dpi -> 4677 x 3307 px -> 1mm = 4677.165 / 297 = 15.748 px!
px_per_mm = im_f.size[0] / 297.0
def crop_mm(im, x0, y0, x1, y1, outname):
    box = (int(x0*px_per_mm), int(y0*px_per_mm), int(x1*px_per_mm), int(y1*px_per_mm))
    im.crop(box).save(os.path.join(WORK, outname))

# Find where the board origin (0,0) is on the A4 sheet!
# Let's detect non-white bounding box of F.Cu.png or check board offset in kicad_pcb.
arr = np.array(im_f.convert("L"))
ys_nz, xs_nz = np.where(arr < 250)
lines.append(f"  Image non-white px bounds: x={xs_nz.min()}..{xs_nz.max()}, y={ys_nz.min()}..{ys_nz.max()} (px/mm={px_per_mm:.3f})")

with open(os.path.join(WORK, "rlm25_exact_out.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
