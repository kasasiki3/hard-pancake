"""J8・J9（RJ45 7810-8P8C）のピン番号を桔梗の雛形と同じ穴に揃え、CANの4本を引き直す（2026-12-02、KiCad 10付属のpythonで実行）。

以前のフットプリントは1番を後列の右端に振っていて、雛形と1↔8が逆だった（雛形のCAN1がうちのGND_ISOに入る）。
穴の位置は同じなので、パッドの番号とネットだけを入れ替える（旧n番の穴 → 新9-n番、ネットは新しい番号のもの）。
12V（4・5番）は入れ替わっても同じネット、GND_ISOはゾーンでつながるので、引き直すのはCAN1H/L・CAN2H/L（JP3・JP4へ行く4本）だけ。

  <KiCad>/bin/python tools/fix_rj45_pinout.py        kicad/pancake.kicad_pcb → build/rj45_prep.kicad_pcb（CANの4本を消した盤）
  <KiCad>/bin/python tools/route_rj45.py               4本を引き直して kicad/pancake.kicad_pcb へ
  kicad-cli pcb drc --refill-zones --save-board kicad/pancake.kicad_pcb   ゾーンの充填（pcbnewのZONE_FILLERだとVBUSの島が切れる）
"""
import os


import pcbnew

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "tools", "build")
SRC = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
PREP = os.path.join(BUILD, "rj45_prep.kicad_pcb")
CAN = ("Net-(JP3-A)", "Net-(JP3-B)", "Net-(JP4-A)", "Net-(JP4-B)")
MM = pcbnew.FromMM


def prep():
    b = pcbnew.LoadBoard(SRC)
    for ref in ("J8", "J9"):
        f = b.FindFootprintByReference(ref)
        pads = [p for p in f.Pads() if p.GetNumber()]
        net = {p.GetNumber(): p.GetNet() for p in pads}
        for p in pads:
            n = str(9 - int(p.GetNumber()))
            p.SetNumber(n)
            p.SetNet(net[n])
            p.SetShape(pcbnew.PAD_SHAPE_RECTANGLE if n == "1" else pcbnew.PAD_SHAPE_CIRCLE)
        for t in f.GraphicalItems():
            if isinstance(t, pcbnew.PCB_TEXT) and t.GetText() == "1":
                t.SetFPRelativePosition(pcbnew.VECTOR2I(MM(-5.2), MM(0)))
    n = 0
    for t in list(b.GetTracks()):
        if t.GetNetname() in CAN:
            b.Remove(t)
            n += 1
    print("removed", n)
    b.Save(PREP)


prep()
