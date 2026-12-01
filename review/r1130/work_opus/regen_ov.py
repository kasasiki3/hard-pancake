# 査読r1130: 回生中に電池が外れた（XT60抜け・ヒューズ断）ときのVBUSの上がり方と、COMP3（30V）→TIM1ブレークで全OFFにした後の跳ね
# 1) 電池なしで回生電流 Ir がそのままバスのコンデンサに入る: dV/dt = Ir/C
# 2) VBUS_SENSE の分圧 R1=100k / R2=5.6k、C6=1nF（τ=R1||R2·C6）。COMP3 のしきい値 30V 相当（1.591V）
# 3) 全OFFの後、モーターのインダクタンスの電流が内蔵ダイオード経由でバスへ戻る（E=½·L·I²）。TVS SMBJ30A はVBR 33.3〜36.8V、
#    VC 48.4V@12.4A を直線（VBR35V＋1.08Ω）で近似。電解の耐圧63V、MLCC 50V（C13 10µF 50V）、DRV VM 絶対最大65V
import numpy as np
R1, R2, C6 = 100e3, 5.6e3, 1e-9
tau = R1 * R2 / (R1 + R2) * C6
k = R2 / (R1 + R2)
print("分圧 %.4f、τ=%.2fµs、30V→%.3fV" % (k, tau * 1e6, 30 * k))
for C in (240e-6, 330e-6):
    for Ir in (10, 30, 50):
        s = Ir / C                       # V/s
        t30 = (30 - 25.2) / s
        # 分圧の出力は傾きsのランプに τ 遅れる（t≫τ）。COMP3＋TIM1ブレークの遅れ 0.1µs（推定）
        vtrip = 30 + s * (tau + 0.1e-6)
        print("C=%3.0fµF 回生%2dA: dV/dt=%.3fV/µs、25.2→30Vまで%.0fµs、全OFF時のVBUS %.2fV" % (C * 1e6, Ir, s / 1e6, t30 * 1e6, vtrip))

# 全OFF後: インダクタ電流 I0 → 0 をバス（C と TVS）に放電。dI/dt = -(V + 2Vf)/L、C dV/dt = I - Itvs(V)
def dump(L, I0, C, V0, dt=2e-8):
    V, I, Et, t = V0, I0, 0.0, 0.0
    vmax = V
    while I > 0:
        itvs = max(0.0, (V - 35.0) / 1.08)
        dI = -(V + 1.6) / L * dt
        V += (I - itvs) / C * dt
        Et += V * itvs * dt
        I += dI
        t += dt
        vmax = max(vmax, V)
    return vmax, Et, t
print("\n全OFF後のモーター電流の戻り（C=240µF、全OFF時31V）")
for L in (50e-6, 100e-6, 200e-6, 400e-6):
    for I0 in (30, 50):
        vmax, Et, t = dump(L, I0, 240e-6, 31.0)
        print("  L=%3.0fµH I=%2dA: VBUS最大 %.1fV、TVSが吸う %.0fmJ、%.0fµs（½LI²=%.0fmJ）" % (L * 1e6, I0, vmax, Et * 1e3, t * 1e6, 0.5 * L * I0 ** 2 * 1e3))
# ファームが止めない場合（COMP3が無効・MCUが固まった）: 回生電流 Ir がTVSへ流れ続ける
print("\nファームが止めない場合（回生電流がTVSに流れ続ける）")
for Ir in (5, 10, 30):
    v = 35 + 1.08 * Ir
    print("  回生%2dA: TVS %.1fV × %dA = %.0fW 連続（SMBJの定格は10/1000µsで600W、連続の許容損失は5W級）" % (Ir, v, Ir, v * Ir))
