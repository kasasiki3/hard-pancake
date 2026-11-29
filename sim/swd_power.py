"""SWDコネクタの5V（ST-Link V2互換品）だけで給電したときの電源と回り込み（2026-11-29、LTspice .op）。

回路（kicad/pancake.kicad_sch より）:
  SWD_5V ─D2(BAT54C)─┬─ U1 RT9013-33 ─ +3V3（MCU・MT6701・DRVのVREF・CA-IS2062AのVDDL・U7〜U9）
  +5V    ─D2(BAT54C)─┘
  +5V: DRVの降圧の出力（L1→SW）、FBの分圧R9+R10、CA-IS2062AのVDDP、J6(ENC2)のVCC、U4・U5(SRV05-4)のVBUSピン
  ENC1の信号: J5 ─ U4のI/O ─ 100Ω(R21〜R23) ─ MCU（PB3〜PB6）。U4のI/OからVBUS(+5V)へは順方向のダイオード

近似（データシートの値が無いもの）:
  RT9013: 出力3.3V・ドロップアウト0.25V/0.5A（0.5Ω）の理想的なLDO
  BAT54C: LTspice標準ライブラリのBAT54CHY（Rohm）
  SRV05-4の上側ダイオード: 汎用の小信号ダイオード（Vf 約0.7V/5mA）。SRV05-4の実測値ではない
  MCU・MT6701の出力: 3.3V、出力抵抗50Ω（STM32の VOH ≥ VDD−0.4V @8mA から）
  CA-IS2062AのVDDP: UVLO（上昇2.5〜2.9V）未満で0.2mA、超えたらDC-DCが動いて15mA（レセシブの代表10mA＋余裕）
  DRVの降圧: SWからVIN(VBUS)へ高側スイッチのボディダイオード。VBUSの負荷はR1+R2（105.6kΩ）とR39
"""
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "run")
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
os.makedirs(OUT, exist_ok=True)

LDO = """
* RT9013-33 ideal: error amp gain 100A/V, pass element min 0.5 ohm
Bldo ldo_in vdd I=max(0, min((V(ldo_in)-V(vdd))/0.5, 100*(3.3-V(vdd))))
Cout vdd 0 10u
Rleak vdd 0 10Meg
"""
DIODES = """
.model BAT54CHY D(Is=30.411E-9 N=1.0541 Rs=.63327 Ikf=31.993 Xti=2 Eg=.7 Cjo=18.076E-12 M=.40571 Vj=.3905 Isr=52.643E-9 Nr=1.3500 Bv=30)
.model DESD D(Is=2.5n N=1.75 Rs=1 Bv=6)
.model DBODY D(Is=1e-12 N=1.0 Rs=0.05)
"""


def run(name, body, meas):
    f = os.path.join(OUT, name + ".cir")
    with open(f, "w", encoding="ascii") as fp:
        fp.write("* " + name + "\n" + DIODES + body + "\n" + "\n".join(meas) + "\n.op\n.end\n")
    subprocess.run([LT, "-b", f], timeout=120, creationflags=0x08000000)
    log = open(f[:-4] + ".log", "rb").read().decode("utf-8", errors="ignore")
    res = {}
    for m in re.finditer(r"^(\w+): .*?=([-+0-9.eE]+) at ", log, re.M):
        res[m.group(1).lower()] = float(m.group(2))
    return res


def power_path(vusb, iload, rcable=0.5):
    """SWDだけ: USBの5V → ケーブル → D2 → LDO → +3V3の負荷"""
    body = f"""
Vusb usb 0 {vusb}
Rcab usb swd5 {rcable}
D2a swd5 ldo_in BAT54CHY
D2b v5 ldo_in BAT54CHY
Cin ldo_in 0 1u
R5 v5 0 118k
{LDO}
Iload vdd 0 {iload}
"""
    return run("swd_pp_%g_%g" % (vusb, iload * 1e3), body, [
        ".meas op V3 find V(vdd)", ".meas op VIN find V(ldo_in)", ".meas op VF find V(swd5)-V(ldo_in)",
        ".meas op V5 find V(v5)", ".meas op ID2 find I(D2a)"])


def backfeed(mode, caiso_on, enc2_r, esd_to="v5"):
    """SWDだけのとき、ENC1の信号の3.3VがU4の上側ダイオード経由で+5Vへ回り込む量。
    mode: 'abz' = MT6701がA・B・Zを出す（3本ともHighの最悪）/ 'ssi' = MCUがCLK(PB3)・CSN(PB5)をHigh、DOはハイインピーダンス"""
    if mode == "abz":
        src = """
Va va 0 3.3
Rsa va na 50
Vb vb 0 3.3
Rsb vb nb 50
Vz vz 0 3.3
Rsz vz nz 50
"""
    else:
        src = """
Vclk vclk 0 3.3
Rclk vclk pclk 50
R22 pclk nb 100
Vcsn vcsn 0 3.3
Rcsn vcsn pcsn 50
R21 pcsn nz 100
Rdo na 0 1G
"""
    enc2 = f"Renc2 v5 0 {enc2_r}" if enc2_r else ""
    body = f"""
{src}
Dua na {esd_to} DESD
Dub nb {esd_to} DESD
Duz nz {esd_to} DESD
* +5V loads: FB divider, CA-IS2062A VDDP, ENC2 encoder, DRV buck SW->VIN body diode
R910 v5 0 118k
Rcaiso v5 0 {3.0 / 15e-3 if caiso_on else 3.0 / 0.2e-3}
{enc2}
L1 v5 sw 22u
Dbody sw vbus DBODY
Rvbus vbus 0 {1 / (1 / 105.6e3 + 1 / 100e3)}
"""
    tag = "swd_bf_%s_%s_%s_%s" % (mode, "caon" if caiso_on else "caoff", enc2_r or "noenc2", esd_to)
    meas = [".meas op V5 find V(v5)", ".meas op VBUS find V(vbus)", ".meas op VB find V(nb)", ".meas op VZ find V(nz)"]
    meas += [".meas op IB find I(Dub)", ".meas op IZ find I(Duz)", ".meas op IA find I(Dua)"]
    return run(tag, body, meas)


if __name__ == "__main__":
    print("== 電源の経路（SWDだけ）: USBの電圧・+3V3の負荷 → +3V3, LDOの入力, D2の電圧降下, D2の電流")
    for vusb in (4.4, 4.75, 5.0):
        for il in (0.03, 0.1, 0.15):
            r = power_path(vusb, il)
            print("  VUSB=%.2fV I=%3dmA: +3V3=%.3fV  LDO入力=%.3fV  D2降下=%.3fV  +5V=%.3fV" % (
                vusb, il * 1e3, r["v3"], r["vin"], r["vf"], r["v5"]))
    print("== 回り込み（SWDだけ、U4のVBUSピン=+5V の今の回路）")
    for mode in ("ssi", "abz"):
        for ca in (False, True):
            for enc2 in (None, 830):
                r = backfeed(mode, ca, enc2)
                print("  %s CA-IS2062A %s ENC2 %s: +5V=%.2fV VBUS=%.2fV  ダイオード電流 A=%.1f B=%.1f Z=%.1fmA  信号のHigh B=%.2fV Z=%.2fV" % (
                    mode, "動作" if ca else "停止", "あり(830Ω)" if enc2 else "なし", r["v5"], r["vbus"],
                    r["ia"] * 1e3, r["ib"] * 1e3, r["iz"] * 1e3, r["vb"], r["vz"]))
