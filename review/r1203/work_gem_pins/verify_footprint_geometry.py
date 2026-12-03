import pcbnew
import math

board = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")

def local_pad_pos(fp, pad):
    # Compute pad position in footprint-local coordinates (rot=0, KiCad +X right, +Y down)
    p = pad.GetPosition() - fp.GetPosition()
    dx = pcbnew.ToMM(p.x)
    dy = pcbnew.ToMM(p.y)
    # KiCad rotation angle is CCW in mathematical coords? Let's test:
    # In KiCad, rot=+90 moves (1, 0) to (0, -1) (CCW on screen where +Y is down).
    # So inverse rotation by -rot:
    # x_loc = dx * cos(a) - dy * sin(a)
    # y_loc = dx * sin(a) + dy * cos(a)
    # Wait: if screen rot +90 maps (1,0)->(0,-1), then:
    # x_scr = x_loc * cos(a) + y_loc * sin(a)
    # y_scr = -x_loc * sin(a) + y_loc * cos(a)
    # Inverse:
    # x_loc = x_scr * cos(a) - y_scr * sin(a)
    # y_loc = x_scr * sin(a) + y_scr * cos(a)
    a = math.radians(fp.GetOrientationDegrees())
    x_loc = dx * math.cos(a) - dy * math.sin(a)
    y_loc = dx * math.sin(a) + dy * math.cos(a)
    return round(x_loc, 3), round(y_loc, 3)

check_refs = [
    "U1", "U2", "U3", "U4", "U5", "U6", "U7", "U10",
    "D1", "D2", "D3", "D4", "D6", "D7", "D10",
    "Q1", "C1", "Y1", "SW1", "L1", "J1", "J5", "J7", "J8", "R11"
]

fp_by_ref = {fp.GetReference(): fp for fp in board.GetFootprints()}

for ref in check_refs:
    fp = fp_by_ref[ref]
    fpid = str(fp.GetFPID().GetUniStringLibItemName())
    print(f"\n=== {ref} ({fp.GetValue()}) | {fpid} | rot={fp.GetOrientationDegrees():.1f} ===")
    pads = list(fp.Pads())
    if len(pads) <= 10:
        for pad in pads:
            xl, yl = local_pad_pos(fp, pad)
            ps = pad.GetSize()
            print(f"  pad {pad.GetNumber():>3s}: loc=({xl:+6.2f}, {yl:+6.2f}) sz=({pcbnew.ToMM(ps.x):.2f}x{pcbnew.ToMM(ps.y):.2f}) net={pad.GetNetname()}")
    else:
        # Check corners: pin 1, pin 12, pin 13, pin 24, pin 25, pin 36, pin 37, pin 48, pin 49
        interesting = {'1', '2', '12', '13', '24', '25', '36', '37', '48', '49'}
        for pad in pads:
            if pad.GetNumber() in interesting:
                xl, yl = local_pad_pos(fp, pad)
                print(f"  pad {pad.GetNumber():>3s}: loc=({xl:+6.2f}, {yl:+6.2f}) net={pad.GetNetname()}")
    # Check cathode/polarity/pin1 graphics on F.SilkS and F.Fab
    gfx_summary = []
    for item in fp.GraphicalItems():
        lyr = board.GetLayerName(item.GetLayer())
        if lyr in ("F.SilkS", "F.Fab"):
            if isinstance(item, pcbnew.PCB_TEXT):
                txt = item.GetText()
                if txt in ("+", "-", "K", "A", "1"):
                    gfx_summary.append(f"{lyr} text '{txt}'")
    if gfx_summary:
        print("  Graphics:", ", ".join(gfx_summary))
