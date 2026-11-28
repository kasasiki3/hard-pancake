"""2026-11-28 FOCの電流検出の誤差（1A・20A）と、配線インダクタンス・GNDの電位差・雑音の見積もり。python sim/foc_sense.py
数値の出どころ:
  DRV8323R（datasheet/ja/drv8323r.md 7.5）: ゲイン40（38.8〜41.2）、整定1.2µs(1%)、オフセット±4mV、ドリフト10µV/℃(typ)、UGB 10MHz、VCOM±0.15V、VDIFF±0.3V
  STM32G4 ADC（DS12589 表64、G474も同じ系列）: SNR 66.9dB typ / 65dB min（シングルエンド）、ゲイン誤差±6.6LSB、オフセット±4LSB
  モーター（5010 360KV）は手元の実測が無いので推定: 相抵抗0.08Ω、相インダクタンス20µH、極対数7
  シャントのESL（2512金属板）は品番の値が未確認なので 0.3〜1nH の幅で振る
"""
import json
import math
import os

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RSH, G = 0.5e-3, 40.0
K = RSH * G                  # 20 mV/A
VREF = 3.3
LSB = VREF / 4096
A_PER_LSB = LSB / K

# ---------- 1) GNDの直流の電位差（DRVのAGND・パッド vs マイコンのVSSA・ISENSEのフィルタC） ----------
SIG_CU = 5.8e7
T_CU = [35e-6] * 4
TDI = [0.21e-3, 1.065e-3, 0.21e-3]
T_PLATE = 20e-6


def gnd_solve(inject):
    """inject: [(部品, パッド番号, 電流A(GNDへ入る向き+))]。GNDネットの4層＋ビアの直流を解き、電位(V)の関数を返す"""
    d = np.load(os.path.join(ROOT, "tools", "build", "thermal_grid.npz"))
    m = json.loads(str(d["meta"]))
    net = d["net"]
    S, X0, Y0 = m["S"], m["X0"], m["Y0"]
    code = [int(k) for k, v in m["names"].items() if v == "GND"][0]
    L, NY, NX = net.shape
    g = net == code
    idx = -np.ones(net.shape, np.int64)
    idx[g] = np.arange(g.sum())
    n = int(g.sum())
    r, c, v = [], [], []
    for l in range(L):
        gs = SIG_CU * T_CU[l]
        for ax in (1, 2):
            a = idx[l].take(range(0, net.shape[ax] - 1), axis=ax - 1)
            b = idx[l].take(range(1, net.shape[ax]), axis=ax - 1)
            mk = (a >= 0) & (b >= 0)
            a, b = a[mk], b[mk]
            r += [a, b, a, b]; c += [b, a, a, b]; v += [-np.full(a.size, gs)] * 2 + [np.full(a.size, gs)] * 2
    for x, y, dr, vc in d["vias"]:
        if int(vc) != code:
            continue
        i, j = int((x - X0) / S), int((y - Y0) / S)
        ls = [l for l in range(L) if idx[l, j, i] >= 0]
        for la, lb in zip(ls[:-1], ls[1:]):
            gv = SIG_CU * math.pi * dr * T_PLATE / sum(TDI[la:lb])
            a, b = idx[la, j, i], idx[lb, j, i]
            r += [np.array([a, b, a, b])]; c += [np.array([b, a, a, b])]; v += [np.array([-gv, -gv, gv, gv])]
    Gm = sp.csc_matrix((np.concatenate(v), (np.concatenate(r), np.concatenate(c))), shape=(n, n))
    P = m["parts"]

    def pad_nodes(ref, num, layer=0):
        out = []
        for p in P[ref]["pads"]:
            if p["num"] == num and p["net"] == "GND":
                x0, y0, x1, y1 = p["box"]
                for l in ([layer] if layer is not None else range(L)):
                    sl = idx[l, int((y0 - Y0) / S):int((y1 - Y0) / S) + 1, int((x0 - X0) / S):int((x1 - X0) / S) + 1]
                    out += list(sl[sl >= 0].ravel())
        return np.unique(out)
    q = np.zeros(n)
    for ref, num, cur in inject:
        nd = pad_nodes(ref, num, None if ref == "J1" else 0)
        q[nd] += cur / len(nd)
    # 基準: XT60のGND（全層）を0Vに固定
    ref_nodes = pad_nodes("J1", "2", None)
    # 基準につながる島だけを解く（孤立した銅片は除く）
    from scipy.sparse.csgraph import connected_components
    _, lab = connected_components(Gm, directed=False)
    main = lab == lab[ref_nodes[0]]
    lost = q[~main]
    if np.abs(lost).sum() > 1e-9:
        print("  注意: 基準とつながらない島へ入れた電流 %.3fA" % np.abs(lost).sum())
    keep = np.setdiff1d(np.where(main)[0], ref_nodes)
    V = np.full(n, np.nan)
    V[ref_nodes] = 0.0
    V[keep] = spl.spsolve(Gm[keep][:, keep].tocsc(), q[keep])

    def vat(ref, num, layer=0):
        nd = pad_nodes(ref, num, layer)
        return float(np.nanmean(V[nd]))
    return vat


def gnd_offsets():
    out = {}
    # V000（全低側オン、ここでADCを取る）: 相電流 A=+I（モーターへ）、B=C=-I/2。GNDはR11のGND端から出てR13・R15へ戻る（局所の循環）
    # 同時に電池の直流が電解（C1〜C3）を充電: 電解のGND端→XT60のGND
    for I, ibat in ((1.0, 0.5), (20.0, 14.0), (50.0, 30.0)):
        inj = [("R11", "2", -I), ("R13", "2", I / 2), ("R15", "2", I / 2)]
        inj += [(cx, "2", ibat / 3) for cx in ("C1", "C2", "C3")] + [("J1", "2", -ibat)]
        vat = gnd_solve(inj)
        drv = np.mean([vat("U2", k) for k in ("2", "27", "29", "35", "43")])
        drv_ep = vat("U2", "49")
        vssa = vat("U3", "19")
        cf = np.mean([vat(cx, "2") for cx in ("C7", "C8", "C9")])
        out[I] = dict(drv=drv, drv_ep=drv_ep, vssa=vssa, cfilt=cf, r11=vat("R11", "2"), r15=vat("R15", "2"))
    return out


# ---------- 2) シャントのESL（とKelvinの拾い）による時間ずれ ----------
def esl_error(L_esl, speed_frac, Lph=20e-6, epk_max=25.2 / math.sqrt(3), tau_amp=(0.26e-6, 0.64e-6)):
    """V000中の電流の傾き di/dt=-(e)/Lph。測れる電流 = i + (τL-τamp)·di/dt
    τamp: 40倍の応答の遅れ（1%整定1.2µsから0.26µs、UGB 10MHz/41から0.64µs）"""
    tl = L_esl / RSH
    didt = epk_max * speed_frac / Lph
    return [(tl - ta) * didt for ta in tau_amp]


# ---------- 3) 全オフ（VDS監視・ENABLE断）の瞬間のVBUSの跳ね上がり ----------
def bus_overshoot(I0, Lm, ibat, Lcab=1e-6, Rbat=25e-3, Rcab=5e-3, C=300e-6, esr=10e-3, V0=25.2, battery=True, vd=0.8, t_end=3e-3):
    """t=0で6個のFETを全部切る。モーター電流I0はボディダイオード2個を通ってバスのコンデンサへ戻る（停動、逆起電力0）。
    電池側は電線のLcabに電流ibatが流れていた状態から。TVS（SMBJ30A）は33.3Vから導通、12.4Aで48.4Vの直線で近似"""
    dt = 2e-8
    im, ib, vc = I0, (ibat if battery else 0.0), V0 - ibat * Rbat * 0      # vcはコンデンサの内部電圧
    vmax, imax_tvs = vc, 0.0
    t = 0.0
    while t < t_end:
        # バス電圧 = vc + esr*(流れ込む電流)
        itvs = 0.0
        iin = (im if im > 0 else 0.0) + ib
        vbus = vc + esr * iin
        if vbus > 33.3:
            # TVSの電流を入れてつり合わせる（v = 33.3 + (48.4-33.3)/12.4 * itvs）
            k = (48.4 - 33.3) / 12.4
            itvs = max(0.0, (vc + esr * iin - 33.3) / (k + esr))
            vbus = 33.3 + k * itvs
        vmax = max(vmax, vbus)
        imax_tvs = max(imax_tvs, itvs)
        if im > 0:
            im += dt * (-(vbus + 2 * vd)) / Lm
        if battery:
            ib += dt * (V0 - ib * (Rbat + Rcab) - vbus) / Lcab
        vc += dt * (iin - itvs) / C
        t += dt
    return vmax, imax_tvs


# ---------- 4) 雑音・オフセット・ゲインの予算 ----------
def budget():
    adc_noise = [(VREF / 2 / math.sqrt(2)) / 10 ** (snr / 20) for snr in (66.9, 65.0)]   # V rms
    rows = dict(
        adc_noise_A=[x / K for x in adc_noise],
        lsb_A=A_PER_LSB,
        csa_gain_err=(38.8 / 40 - 1, 41.2 / 40 - 1),
        offset_raw_A=4e-3 / RSH,
        drift_A_per_C=10e-6 / RSH,
    )
    return rows


if __name__ == "__main__":
    b = budget()
    print("1LSB = %.1f mA、ADCの雑音 %.0f〜%.0f mA rms（1回のサンプル）" % (b["lsb_A"] * 1e3, b["adc_noise_A"][0] * 1e3, b["adc_noise_A"][1] * 1e3))
    print("CSAのゲイン誤差 %+.1f〜%+.1f%%（＋シャント±1%%）、オフセット（較正前）±%.0fA、ドリフト %.0f mA/℃" % (
        b["csa_gain_err"][0] * 100, b["csa_gain_err"][1] * 100, b["offset_raw_A"], b["drift_A_per_C"] * 1e3))
    print("\nシャントのESLによる誤差（V000でサンプル、相L=20µH、最高速の逆起電力14.5Vで di/dt=%.2f A/µs）" % (25.2 / math.sqrt(3) / 20e-6 / 1e6))
    for L in (0.3e-9, 0.5e-9, 1e-9):
        for sf in (0.25, 1.0):
            e = esl_error(L, sf)
            print("  ESL %.1fnH 速度%3d%%: τL=%.1fµs 誤差 %+.2f〜%+.2f A" % (L * 1e9, sf * 100, L / RSH * 1e6, e[1], e[0]))
    print("\n全オフの瞬間のVBUS（電解3個300µF・ESR10mΩ、6S満充電25.2V、モーターは停動・逆起電力0、電池25mΩ＋電線1µH）")
    for lab, I0, Lm, ib in (("5010 2相直列 40µH", 50, 40e-6, 12), ("735 100µH", 50, 100e-6, 12), ("735 300µH", 50, 300e-6, 12),
                           ("735 300µH 電池40A", 50, 300e-6, 40)):
        for bat in (True, False):
            v, it = bus_overshoot(I0, Lm, ib, battery=bat)
            print("  %-18s 50A 電池%s: VBUS最大 %.1fV%s" % (lab, "あり" if bat else "なし（外れ・ヒューズ断）", v, "（TVS %.1fA）" % it if it > 0 else ""))
    print("\nGNDの直流の電位差（XT60のGND=0、V000の瞬間）")
    for I, o in gnd_offsets().items():
        dv = o["drv"] - o["vssa"]
        print("  相電流%4.0fA: DRVのGNDピン %+.1fµV、露出パッド %+.1fµV、VSSA %+.1fµV、ISENSEのC %+.1fµV → DRV−VSSA %+.1fµV = %+.0f mA相当"
              % (I, o["drv"] * 1e6, o["drv_ep"] * 1e6, o["vssa"] * 1e6, o["cfilt"] * 1e6, dv * 1e6, dv / K * 1e3))
