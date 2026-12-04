"""J7（SWD）を JST PH 5ピン → 2x5 ボックスヘッダ（ST-Link V2 互換品と同じ並び）に替える回路図の書き換え。
互換品の並び: 1 RST, 2 SWDIO, 3 GND, 4 GND, 5 SWIM, 6 SWCLK, 7 3.3V, 8 3.3V, 9 5V, 10 5V。
基板側: 1 NRST, 2 SWDIO, 3/4 GND, 6 SWCLK, 9/10 SWD_5V。5・7・8 は未接続（ST-Link の 3.3V は基板の 3.3V につながない）。"""
import re, uuid
P = 'kicad/ctrl.kicad_sch'
s = open(P, encoding='utf-8').read()
U = lambda: str(uuid.uuid4())

def block(s, start):
    d = 0; j = start
    while True:
        c = s[j]
        if c == '(': d += 1
        elif c == ')':
            d -= 1
            if d == 0: return start, j + 1
        j += 1

def find_sym(s, ref):
    i = s.index(f'(reference "{ref}")'); st = s.rfind('\n\t(symbol\n', 0, i) + 1
    return block(s, st)

# 1. lib_symbols にキャッシュを追加
lib = open('C:/Program Files/KiCad/10.0/share/kicad/symbols/Connector_Generic.kicad_sym', encoding='utf-8').read()
a, b = block(lib, lib.index('(symbol "Conn_02x05_Odd_Even"'))
cache = re.sub(r'\n\t*\(embedded_fonts no\)', '', lib[a:b]).replace('(symbol "Conn_02x05_Odd_Even"', '(symbol "Connector_Generic:Conn_02x05_Odd_Even"', 1)
cache = '\n'.join('\t' + l if l.strip() else l for l in cache.split('\n'))
if 'Connector_Generic:Conn_02x05_Odd_Even' not in s:
    k = s.index('\t\t(symbol "Connector_Generic:Conn_01x05"')
    s = s[:k] + '\t' + cache.lstrip('\t') + '\n' + s[k:]

# 2. J7 本体
a, b = find_sym(s, 'J7'); j7 = s[a:b]
j7 = j7.replace('(lib_id "Connector_Generic:Conn_01x05")', '(lib_id "Connector_Generic:Conn_02x05_Odd_Even")')
j7 = j7.replace('(at 99.06 162.56 0)\n\t\t(mirror y)', '(at 99.06 162.56 0)', 1)
j7 = j7.replace('(property "Reference" "J7"\n\t\t\t(at 96.29 161.29 0)', '(property "Reference" "J7"\n\t\t\t(at 96.52 173.99 0)')
j7 = j7.replace('(property "Value" "SWD"\n\t\t\t(at 96.29 163.83 0)', '(property "Value" "SWD"\n\t\t\t(at 96.52 176.53 0)')
j7 = j7.replace('Connector_JST:JST_PH_B5B-PH-K_1x05_P2.00mm_Vertical', 'Connector_IDC:IDC-Header_2x05_P2.54mm_Vertical')
j7 = j7.replace('"B5B-PH-K-S"', '"BH254V-10P"').replace('"C157993"', '"C492442"')
pins = ''.join(f'\t\t(pin "{n}"\n\t\t\t(uuid "{U()}")\n\t\t)\n' for n in range(1, 11))
j7 = re.sub(r'(\t\t\(pin "\d+"\n\t\t\t\(uuid "[^"]+"\)\n\t\t\)\n)+', pins, j7)
s = s[:a] + j7 + s[b:]

# 3. 配線
def wire(x1, y1, x2, y2):
    return (f'\t(wire\n\t\t(pts\n\t\t\t(xy {x1} {y1}) (xy {x2} {y2})\n\t\t)\n\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n'
            f'\t\t(uuid "{U()}")\n\t)\n')
def sub_wire(s, p1, p2, new):  # p1,p2 は元の端点の文字列
    m = re.search(r'\t\(wire\n\t\t\(pts\n\t\t\t\(xy ' + re.escape(p1) + r'\)\s*\(xy ' + re.escape(p2) + r'\)\n[\s\S]*?\n\t\)\n', s)
    assert m, (p1, p2)
    return s[:m.start()] + new + s[m.end():]
s = sub_wire(s, '111.76 157.48', '104.14 157.48', '')                              # 旧 1番(5V) の線
s = sub_wire(s, '104.14 160.02', '175.26 160.02', wire(110.49, 160.02, 175.26, 160.02))  # SWDIO
s = sub_wire(s, '104.14 162.56', '175.26 162.56', wire(106.68, 162.56, 175.26, 162.56))  # SWCLK = 6番
s = sub_wire(s, '114.3 165.1', '104.14 165.1', wire(114.3, 165.1, 111.76, 165.1))        # NRST
s = sub_wire(s, '104.14 167.64', '106.68 167.64', '')                              # 旧 5番(GND)
add = ''
add += wire(106.68, 157.48, 110.49, 157.48) + wire(110.49, 157.48, 110.49, 160.02)        # 2番 SWDIO
add += wire(106.68, 170.18, 106.68, 172.72)                                         # 9・10番の渡り → SWD_5V（下へ）
add += wire(93.98, 167.64, 93.98, 170.18) + wire(93.98, 170.18, 106.68, 170.18) + wire(106.68, 170.18, 106.68, 167.64)  # 9番-10番
for x, y in ((93.98, 162.56), (93.98, 165.1), (106.68, 165.1)):
    add += f'\t(no_connect\n\t\t(at {x} {y})\n\t\t(uuid "{U()}")\n\t)\n'
add += f'\t(junction\n\t\t(at 106.68 167.64)\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n\t\t(uuid "{U()}")\n\t)\n'
for x, y, ang, just in ((93.98, 157.48, 180, 'right bottom'), (111.76, 165.1, 0, 'left bottom')):
    add += (f'\t(label "NRST"\n\t\t(at {x} {y} {ang})\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n'
            f'\t\t\t(justify {just})\n\t\t)\n\t\t(uuid "{U()}")\n\t)\n')

# 4. SWD_5V の階層ラベルを 9・10番の渡りの下へ（下向き）
old = '(hierarchical_label "SWD_5V"\n\t\t(shape output)\n\t\t(at 111.76 157.48 0)\n\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify left)'
assert old in s
s = s.replace(old, old.replace('111.76 157.48 0', '106.68 172.72 270').replace('(justify left)', '(justify right)'))

# 5. GND: #PWR107 を 4番へ、3番用に #PWR141 を追加
a, b = find_sym(s, '#PWR107'); g = s[a:b]
g4 = g.replace('(at 106.68 167.64 90)', '(at 106.68 160.02 90)').replace('(at 106.68 167.64 0)', '(at 106.68 160.02 0)').replace('(at 112.18 167.64 0)', '(at 112.18 160.02 0)')
g3 = g.replace('(at 106.68 167.64 90)', '(at 93.98 160.02 270)').replace('(at 106.68 167.64 0)', '(at 93.98 160.02 0)').replace('(at 112.18 167.64 0)', '(at 88.48 160.02 0)')
g3 = g3.replace('#PWR107', '#PWR141')
g3 = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{U()}")', g3)
s = s[:a] + g4 + '\n' + g3 + s[b:]

k = s.rstrip().rindex(')')  # ファイル末尾の閉じ括弧の前（キャッシュ内の embedded_fonts を拾わない）
s = s[:k] + add + s[k:]
open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
