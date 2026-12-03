import fitz
import re
import json

def parse_netlist(path):
    comps = {}
    cur = None
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if line.startswith('# ネット'):
                break
            if line.startswith('#') or not line.strip():
                continue
            if not line.startswith('    '):
                parts = [p.strip() for p in line.split('|')]
                ref = parts[0]
                cur = {
                    'ref': ref,
                    'val': parts[1] if len(parts) > 1 else '',
                    'fp': parts[2] if len(parts) > 2 else '',
                    'dnp': parts[3] if len(parts) > 3 else '',
                    'lcsc': parts[4] if len(parts) > 4 else '',
                    'pins': {},
                    'pin_labels': {}
                }
                comps[ref] = cur
            else:
                m = re.match(r'\s+(\S+?)(?:\(([^)]+)\))?\s*->\s*(.+)', line)
                if m and cur:
                    pnum, plabel, net = m.group(1), m.group(2) or '', m.group(3).strip()
                    cur['pins'][pnum] = net
                    cur['pin_labels'][pnum] = plabel
    return comps

def extract_stm32_lqfp48(pdf_path):
    doc = fitz.open(pdf_path)
    pins = {}
    for p in range(50, 62):
        tables = doc[p].find_tables()
        for t in tables.tables:
            for row in t.extract():
                if len(row) < 10:
                    continue
                lqfp48 = (row[3] or '').strip()
                if lqfp48.isdigit():
                    pnum = lqfp48
                    name = (row[9] or '').replace('\n', ' ').strip()
                    ptype = (row[10] or '').replace('\n', ' ').strip()
                    io = (row[11] or '').replace('\n', ' ').strip()
                    af = (row[13] or '').replace('\n', ' ').strip() if len(row) > 13 else ''
                    add = (row[14] or '').replace('\n', ' ').strip() if len(row) > 14 else ''
                    pins[pnum] = {'name': name, 'type': ptype, 'io': io, 'af': af, 'add': add}
    return pins

def extract_drv8323rh(pdf_path):
    doc = fitz.open(pdf_path)
    pins = {}
    # Page 10 second table + Page 11 first table = Table 6-4 (48-Pin DRV8323R Devices)
    for p, tidx in [(9, 1), (10, 0)]:
        t = doc[p].find_tables().tables[tidx]
        for row in t.extract():
            if len(row) < 5:
                continue
            name = (row[0] or '').replace('\n', ' ').strip()
            drv_rh = (row[1] or '').replace('\n', ' ').strip()
            ptype = (row[3] or '').replace('\n', ' ').strip()
            desc = (row[4] or '').replace('\n', ' ').strip()
            if drv_rh.isdigit():
                pins[drv_rh] = {'name': name, 'type': ptype, 'desc': desc}
            elif drv_rh == 'PAD':
                pins['49'] = {'name': name, 'type': ptype, 'desc': desc}
    return pins

def main():
    netlist = parse_netlist('review/r1203/netlist.txt')
    stm32_ds = extract_stm32_lqfp48('datasheet/STM32G431CBT6.pdf')
    drv_ds = extract_drv8323rh('datasheet/drv8323r.pdf')

    print(f"Extracted STM32 LQFP48 pins from DS: {len(stm32_ds)} / 48")
    print(f"Extracted DRV8323RH VQFN48 pins from DS: {len(drv_ds)} / 49")

    # 1. Verify U3 (STM32G474CBT6)
    print("\n================ U3: STM32G474CBT6 (LQFP48) ================")
    u3 = netlist['U3']
    u3_mismatches = 0
    for i in range(1, 49):
        p = str(i)
        ds = stm32_ds.get(p, {'name': 'MISSING', 'io': '', 'af': '', 'add': ''})
        nl_net = u3['pins'].get(p, 'MISSING')
        nl_lbl = u3['pin_labels'].get(p, '')
        # Check symbol pin name vs datasheet pin name
        sym_base = nl_lbl.rsplit('_', 1)[0] if '_' in nl_lbl else nl_lbl
        ds_base = ds['name'].split('-')[0].split(' ')[0].strip()
        match = (sym_base == ds_base) or (sym_base == 'VREF+' and ds_base == 'VREF+')
        flag = "OK" if match else "MISMATCH!"
        if not match:
            u3_mismatches += 1
        print(f"  Pin {i:2d} | DS={ds['name']:18s} | Sym={sym_base:8s} | {flag:9s} | Net={nl_net}")
    print(f"U3 Pin-Name Mismatches: {u3_mismatches}")

    # 2. Verify U2 (DRV8323RHRGZR)
    print("\n================ U2: DRV8323RHRGZR (VQFN48+EP) ================")
    u2 = netlist['U2']
    u2_mismatches = 0
    for i in range(1, 50):
        p = str(i)
        ds = drv_ds.get(p, {'name': 'MISSING', 'type': '', 'desc': ''})
        nl_net = u2['pins'].get(p, 'MISSING')
        nl_lbl = u2['pin_labels'].get(p, '')
        sym_base = nl_lbl.rsplit('_', 1)[0] if '_' in nl_lbl else nl_lbl
        ds_base = ds['name'].strip()
        match = (sym_base == ds_base) or (i == 49 and sym_base == 'PAD' and 'Thermal' in ds_base)
        flag = "OK" if match else "MISMATCH!"
        if not match:
            u2_mismatches += 1
        print(f"  Pin {i:2d} | DS={ds_base:12s} | Sym={sym_base:8s} | {flag:9s} | Net={nl_net}")
    print(f"U2 Pin-Name Mismatches: {u2_mismatches}")

    # 3. Verify all other ICs and Active Components against DS pinouts
    other_ds = {
        'U6': ('ISO1044BDR (SOIC-8, DS p.3)', {
            '1': ('VCC1', '+3V3'),
            '2': ('TXD', 'Net-(U3-PA12)'),
            '3': ('RXD', 'Net-(U3-PA11)'),
            '4': ('GND1', 'GND'),
            '5': ('CANL', 'Net-(JP2-B)'),
            '6': ('CANH', 'Net-(JP1-A)'),
            '7': ('GND2', 'GND_ISO'),
            '8': ('VCC2', 'Net-(U10-OUT)'),
        }),
        'U10': ('L78M05ABDT-TR (DPAK TO-252-2, DS p.3)', {
            '1': ('IN', 'Net-(U10-IN)'),
            '2': ('GND(Tab)', 'GND_ISO'),
            '3': ('OUT', 'Net-(U10-OUT)'),
        }),
        'U1': ('RT9013-33GB (SOT-23-5, Richtek DS)', {
            '1': ('VIN', 'Net-(U1-EN)'),
            '2': ('GND', 'GND'),
            '3': ('EN', 'Net-(U1-EN)'),
            '4': ('NC', 'unconnected-(U1-NC-Pad4)'),
            '5': ('VOUT', '+3V3'),
        }),
        'U7': ('SN74LVC1G17DBVR UMW (SOT-23-5, DS p.1-2)', {
            '1': ('NC', 'unconnected-(U7-NC-Pad1)'),
            '2': ('INA', 'Net-(R24-Pad1)'),
            '3': ('GND', 'GND'),
            '4': ('OUTY', 'Net-(U3-PA4)'),
            '5': ('VCC', '+3V3'),
        }),
        'U8': ('SN74LVC1G17DBVR UMW (SOT-23-5, DS p.1-2)', {
            '1': ('NC', 'unconnected-(U8-NC-Pad1)'),
            '2': ('INA', 'Net-(R25-Pad1)'),
            '3': ('GND', 'GND'),
            '4': ('OUTY', 'Net-(U3-PA5)'),
            '5': ('VCC', '+3V3'),
        }),
        'U9': ('SN74LVC1G17DBVR UMW (SOT-23-5, DS p.1-2)', {
            '1': ('NC', 'unconnected-(U9-NC-Pad1)'),
            '2': ('INA', 'Net-(R26-Pad1)'),
            '3': ('GND', 'GND'),
            '4': ('OUTY', 'Net-(U3-PA6)'),
            '5': ('VCC', '+3V3'),
        }),
        'U4': ('SRV05-4 (SOT-23-6, C85364)', {
            '1': ('I/O1', 'Net-(J5-Pin_4)'),
            '2': ('GND', 'GND'),
            '3': ('I/O2', 'Net-(J5-Pin_5)'),
            '4': ('I/O3', 'Net-(J5-Pin_6)'),
            '5': ('VBUS', '+3V3'),
            '6': ('I/O4', 'unconnected-(U4-I/O4-Pad6)'),
        }),
        'U5': ('SRV05-4 (SOT-23-6, C85364)', {
            '1': ('I/O1', 'Net-(J6-Pin_5)'),
            '2': ('GND', 'GND'),
            '3': ('I/O2', 'Net-(J6-Pin_6)'),
            '4': ('I/O3', 'Net-(J6-Pin_4)'),
            '5': ('VBUS', '+5V'),
            '6': ('I/O4', 'unconnected-(U5-I/O4-Pad6)'),
        }),
        'D2': ('BAT54C (SOT-23, C37704)', {
            '1': ('A1', '+5V'),
            '2': ('A2', '/制御 (MCU・CAN・エンコーダ)/SWD_5V'),
            '3': ('K_common', 'Net-(U1-EN)'),
        }),
        'D6': ('ESDCAN24-2BLY (SOT-23, C246766)', {
            '1': ('IO1/CANH', 'Net-(JP1-A)'),
            '2': ('IO2/CANL', 'Net-(JP2-B)'),
            '3': ('GND', 'GND_ISO'),
        }),
        'D1': ('SMBJ30A (D_SMB, C19077584)', {
            '1': ('K', 'VBUS'),
            '2': ('A', 'GND'),
        }),
        'D3': ('SS16 (D_SMA, C18199176)', {
            '1': ('K', 'Net-(D3-K)'),
            '2': ('A', 'GND'),
        }),
        'D4': ('LED (LED_0603, C2286)', {
            '1': ('K', 'GND'),
            '2': ('A', 'Net-(D4-A)'),
        }),
        'D5': ('LED (LED_0603, C2286)', {
            '1': ('K', 'GND'),
            '2': ('A', 'Net-(D5-A)'),
        }),
        'D7': ('RB160M-30 (D_SOD-123, C7502715)', {
            '1': ('K', 'Net-(D7-K)'),
            '2': ('A', 'GND'),
        }),
        'D8': ('RB160M-30 (D_SOD-123, C7502715)', {
            '1': ('K', 'Net-(D8-K)'),
            '2': ('A', 'GND'),
        }),
        'D9': ('RB160M-30 (D_SOD-123, C7502715)', {
            '1': ('K', 'Net-(D9-K)'),
            '2': ('A', 'GND'),
        }),
        'D10': ('BZT52C12 (D_SOD-123, C19077410)', {
            '1': ('K', 'Net-(D10-K)'),
            '2': ('A', 'GND'),
        }),
        'Y1': ('X322516MLB4SI (3225-4P, C13738)', {
            '1': ('XTAL1', 'Net-(U3-PF0)'),
            '2': ('GND', 'GND'),
            '3': ('XTAL2', 'Net-(U3-PF1)'),
            '4': ('GND', 'GND'),
        }),
    }

    print("\n================ Other ICs & Active Components ================")
    other_mismatches = 0
    for ref, (desc, expected) in other_ds.items():
        c = netlist[ref]
        all_ok = True
        for p, (ds_fn, exp_net) in expected.items():
            actual = c['pins'].get(p, 'MISSING')
            if actual != exp_net:
                all_ok = False
                other_mismatches += 1
                print(f"  MISMATCH {ref}.{p} ({ds_fn}): actual={actual} vs exp={exp_net}")
        # Check extra pins
        extra = set(c['pins']) - set(expected)
        if extra:
            all_ok = False
            other_mismatches += len(extra)
            print(f"  EXTRA PINS {ref}: {extra}")
        if all_ok:
            print(f"  OK {ref:4s} ({desc}): {len(expected)} pins verified")

    print(f"\nOther ICs/Active Mismatches: {other_mismatches}")

    # 4. Verify Q1-Q7 (NTMFS5C628NLT1G)
    print("\n================ Q1-Q7: NTMFS5C628NLT1G ================")
    for q in ['Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'Q6', 'Q7']:
        c = netlist[q]
        s_nets = {c['pins'].get(p) for p in ['1', '2', '3']}
        g_net = c['pins'].get('4')
        d_net = c['pins'].get('5')
        ok_s = len(s_nets) == 1
        print(f"  {q}: S(1-3)={s_nets if not ok_s else next(iter(s_nets))} | G(4)={g_net} | D(5)={d_net}")

if __name__ == '__main__':
    main()
