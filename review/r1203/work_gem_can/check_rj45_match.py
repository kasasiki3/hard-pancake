import pcbnew
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')

p_board = pcbnew.LoadBoard(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb")
k_board = pcbnew.LoadBoard(r"C:\Users\naota\Downloads\Kikyo-template-main\Kikyo-template-main\桔梗の雛形.kicad_pcb")

def dump_rj45(board, ref, label):
    fp = board.FindFootprintByReference(ref)
    if not fp:
        print(f"{label} {ref}: NOT FOUND")
        return None
    pos = fp.GetPosition()
    rot = fp.GetOrientationDegrees()
    print(f"\n=== {label} {ref} ({fp.GetFPIDAsString()}) pos=({pcbnew.ToMM(pos.x):.3f}, {pcbnew.ToMM(pos.y):.3f}) rot={rot} layer={board.GetLayerName(fp.GetLayer())} ===")
    pads = []
    for pad in fp.Pads():
        p = pad.GetPosition()
        # Local coordinates in footprint frame (undo rotation around fp pos)
        dx = pcbnew.ToMM(p.x - pos.x)
        dy = pcbnew.ToMM(p.y - pos.y)
        # Note: KiCad Y is down, rotation is CCW in KiCad 8/9/10? Let's verify using pad.GetPosition() vs local
        rad = math.radians(rot)
        # KiCad rotation: x_board = x_pos + lx*cos(a) + ly*sin(a), y_board = y_pos - lx*sin(a) + ly*cos(a)
        lx = dx * math.cos(rad) - dy * math.sin(rad)
        ly = dx * math.sin(rad) + dy * math.cos(rad)
        sz = pad.GetSize()
        dr = pad.GetDrillSize()
        pads.append({
            "name": pad.GetName(),
            "net": pad.GetNetname(),
            "bx": pcbnew.ToMM(p.x),
            "by": pcbnew.ToMM(p.y),
            "dx": dx,
            "dy": dy,
            "lx": lx,
            "ly": ly,
            "drill": (pcbnew.ToMM(dr.x), pcbnew.ToMM(dr.y)),
            "size": (pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)),
            "attr": pad.GetAttribute(),
        })
    pads.sort(key=lambda d: (d["name"] == "", d["name"]))
    for d in pads:
        print(f"  Pin {d['name']:>3s} | net={d['net']:<20s} | board=({d['bx']:7.3f},{d['by']:7.3f}) | local=({d['lx']:7.3f},{d['ly']:7.3f}) | drill={d['drill'][0]:.2f}x{d['drill'][1]:.2f} size={d['size'][0]:.2f}x{d['size'][1]:.2f} attr={d['attr']}")
    return fp, pads

# Also list all RJ45/J* footprints in Kikyo template
print("=== 桔梗の雛形 コネクタ一覧 ===")
for fp in k_board.GetFootprints():
    ref = fp.GetReference()
    if ref.startswith("J") or "8P8C" in fp.GetFPIDAsString() or "RJ45" in fp.GetFPIDAsString():
        p = fp.GetPosition()
        print(f"  {ref}: {fp.GetValue()} | {fp.GetFPIDAsString()} @ ({pcbnew.ToMM(p.x):.2f}, {pcbnew.ToMM(p.y):.2f}) rot={fp.GetOrientationDegrees()}")

# Also inspect board edges of Kikyo and Pancake to know which side is the plug entry (+X/-X/+Y/-Y)
p_bb = p_board.GetBoardEdgesBoundingBox()
k_bb = k_board.GetBoardEdgesBoundingBox()
print(f"\nPancake board bbox: x=[{pcbnew.ToMM(p_bb.GetLeft()):.2f}, {pcbnew.ToMM(p_bb.GetRight()):.2f}], y=[{pcbnew.ToMM(p_bb.GetTop()):.2f}, {pcbnew.ToMM(p_bb.GetBottom()):.2f}]")
print(f"Kikyo   board bbox: x=[{pcbnew.ToMM(k_bb.GetLeft()):.2f}, {pcbnew.ToMM(k_bb.GetRight()):.2f}], y=[{pcbnew.ToMM(k_bb.GetTop()):.2f}, {pcbnew.ToMM(k_bb.GetBottom()):.2f}]")

p_j8 = dump_rj45(p_board, "J8", "Pancake")
p_j9 = dump_rj45(p_board, "J9", "Pancake")
k_j2 = dump_rj45(k_board, "J2", "Kikyo")

# Transform Pancake J8 into Kikyo J2's orientation (aligned by plug opening direction)
# Let's determine plug opening direction from silkscreen/fab or board edge proximity!
def check_opening_dir(board, fp, label):
    bb = board.GetBoardEdgesBoundingBox()
    p = fp.GetPosition()
    px, py = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
    dists = {
        "-X(left)": px - pcbnew.ToMM(bb.GetLeft()),
        "+X(right)": pcbnew.ToMM(bb.GetRight()) - px,
        "-Y(top)": py - pcbnew.ToMM(bb.GetTop()),
        "+Y(bottom)": pcbnew.ToMM(bb.GetBottom()) - py,
    }
    print(f"  {label} {fp.GetReference()} dist to board edges: " + ", ".join(f"{k}={v:.2f}mm" for k, v in dists.items()))

print("\n=== 差込口（基板端）の方向確認 ===")
check_opening_dir(p_board, p_j8[0], "Pancake")
check_opening_dir(p_board, p_j9[0], "Pancake")
check_opening_dir(k_board, k_j2[0], "Kikyo")

# Normalize each RJ45 into canonical frame:
#   +u = toward plug opening (front edge of RJ45)
#   +v = right-hand side when looking DOWN at top of PCB with plug opening pointing DOWN (+Y -> +u, +X -> +v)
#   Wait: in standard right-handed 2D (X right, Y down on screen):
#   If opening is +Y (down): u = +Y, v = +X (so -X is left, +X is right when opening faces down)
#   If opening is -X (left): rotate board by -90 deg (CCW 90? No, -X -> +Y is 90 deg CCW in screen coords: (x,y)->(y,-x)? Wait: (-1,0)->(0,1) is (u,v)=(-dx, dy)?)
#   Let's do exact 2D rotation matrix (det = +1, no mirroring!):
#   Unit vector toward opening = (ox, oy).
#   We want opening vector -> (0, +1) (same as Kikyo J2 if Kikyo opening is +Y).
#   Right-handed perpendicular to (ox, oy): in screen coords (X right, Y down), rotating (0,1) by -90 deg gives (+1,0).
#   So if u_hat = (ox, oy) [pointing toward opening], then v_hat = (oy, -ox) [pointing to the RIGHT when looking from top with opening at bottom? Check: ox=0,oy=1 -> v_hat=(1,0)=+X! Check: ox=-1,oy=0 -> v_hat=(0,1)=+Y! Let's verify det([v_hat; u_hat]) = oy*oy - (-ox)*ox = +1!].
#   Wait: if you rotate the whole board in your hand (top side up) so the plug opening points toward you (+Y):
#   - Kikyo (opening at +Y): already pointing toward you. Right is +X, Left is -X.
#   - Pancake (opening at -X, left edge): rotate board 90 deg CCW (so left edge moves to bottom). Then old +Y moves to +X (right), old -Y moves to -X (left), old -X moves to +Y (bottom).
#   Check v_hat = (oy, -ox) for ox=-1, oy=0: v_hat = (0, +1) = old +Y! YES!
#   Let's verify with mounting holes (plastic posts & shield tabs) to be 1000% sure!

def canonicalize(pads, ox, oy, label):
    # Compute centroid of the 8 signal pins as origin
    sig = [d for d in pads if d["name"] in {"1","2","3","4","5","6","7","8"}]
    cx = sum(d["bx"] for d in sig) / len(sig)
    cy = sum(d["by"] for d in sig) / len(sig)
    vx, vy = oy, -ox
    out = []
    for d in pads:
        rx = d["bx"] - cx
        ry = d["by"] - cy
        u = rx * ox + ry * oy   # +u = toward plug opening (front)
        v = rx * vx + ry * vy   # +v = right when looking from top with opening facing you
        out.append((d["name"], d["net"], u, v, d["drill"][0]))
    out.sort(key=lambda t: (t[0]=="", t[0], round(t[2],1), round(t[3],1)))
    print(f"\n=== 正規化座標（{label}: +u=差込口側, +v=差込口を手前に見たときの右側, 原点=信号8ピン重心） ===")
    for name, net, u, v, dr in out:
        print(f"  Pin {name:>3s} | u(前+)={u:+7.3f}, v(右+)={v:+7.3f} | drill={dr:.2f} | net={net}")
    return out

c_k = canonicalize(k_j2[1], -1, 0, "Kikyo J2 (opening=-X)")
c_p8 = canonicalize(p_j8[1], -1, 0, "Pancake J8 (opening=-X)")
c_p9 = canonicalize(p_j9[1], -1, 0, "Pancake J9 (opening=-X)")

print("\n=== 物理穴位置マッチング（Kikyo J2 vs Pancake J8） ===")
for name_k, net_k, uk, vk, drk in c_k:
    best = min(c_p8, key=lambda t: math.hypot(t[2]-uk, t[3]-vk))
    err = math.hypot(best[2]-uk, best[3]-vk)
    print(f"  Kikyo Pin {name_k:>2s} ({net_k:<16s}) <--> Pancake J8 Pin {best[0]:>2s} ({best[1]:<16s}) | 位置差={err:.3f}mm (drill {drk:.2f} vs {best[4]:.2f})")
