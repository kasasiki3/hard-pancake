import json
import os
import xml.etree.ElementTree as ET

tree = ET.parse('review/r1130/pancake.xml')
root = tree.getroot()

comps = {}
for comp in root.findall('./components/comp'):
    ref = comp.get('ref')
    val = comp.findtext('value')
    fp = comp.findtext('footprint')
    lcsc = ''
    for f in comp.findall('./fields/field'):
        if f.get('name') == 'LCSC':
            lcsc = f.text
    comps[ref] = {'value': val, 'footprint': fp, 'lcsc': lcsc, 'pins': {}}

nets = {}
for net in root.findall('./nets/net'):
    net_name = net.get('name')
    nets[net_name] = []
    for node in net.findall('node'):
        ref = node.get('ref')
        pin = node.get('pin')
        pinfunc = node.get('pinfunction', '')
        pintype = node.get('pintype', '')
        nets[net_name].append((ref, pin, pinfunc))
        if ref in comps:
            comps[ref]['pins'][pin] = {
                'net': net_name,
                'pinfunction': pinfunc,
                'pintype': pintype
            }

def strip_pin_suffix(sch_name, pin_num):
    suffix = f"_{pin_num}"
    if sch_name.endswith(suffix):
        return sch_name[:-len(suffix)]
    return sch_name

# 1. U2: DRV8323RHRGZR (Datasheet Table 6-4 p.10-11)
drv8323rh_ds = {
    '1': 'FB', '2': 'PGND', '3': 'CPL', '4': 'CPH', '5': 'VCP', '6': 'VM',
    '7': 'VDRAIN', '8': 'GHA', '9': 'SHA', '10': 'GLA', '11': 'SPA', '12': 'SNA',
    '13': 'SNB', '14': 'SPB', '15': 'GLB', '16': 'SHB', '17': 'GHB', '18': 'GHC',
    '19': 'SHC', '20': 'GLC', '21': 'SPC', '22': 'SNC', '23': 'SOC', '24': 'SOB',
    '25': 'SOA', '26': 'VREF', '27': 'DGND', '28': 'nFAULT', '29': 'MODE', '30': 'IDRIVE',
    '31': 'VDS', '32': 'GAIN', '33': 'ENABLE', '34': 'CAL', '35': 'AGND', '36': 'DVDD',
    '37': 'INHA', '38': 'INLA', '39': 'INHB', '40': 'INLB', '41': 'INHC', '42': 'INLC',
    '43': 'BGND', '44': 'CB', '45': 'SW', '46': 'NC', '47': 'VIN', '48': 'nSHDN', '49': 'PAD'
}

mismatches = []
for p, ds_name in drv8323rh_ds.items():
    info = comps['U2']['pins'].get(p)
    sch_name = strip_pin_suffix(info['pinfunction'], p)
    if sch_name.upper() != ds_name.upper():
        mismatches.append(('U2', p, ds_name, sch_name, info['net']))

# 2. U3: STM32G431/G474 LQFP48 (Datasheet Table 12 p.43-49)
stm32_lqfp48_ds = {
    '1': 'VBAT', '2': 'PC13', '3': 'PC14', '4': 'PC15', '5': 'PF0', '6': 'PF1',
    '7': 'PG10', '8': 'PA0', '9': 'PA1', '10': 'PA2', '11': 'PA3', '12': 'PA4',
    '13': 'PA5', '14': 'PA6', '15': 'PA7', '16': 'PB0', '17': 'PB1', '18': 'PB2',
    '19': 'VSSA', '20': 'VREF+', '21': 'VDDA', '22': 'PB10', '23': 'VSS', '24': 'VDD',
    '25': 'PB11', '26': 'PB12', '27': 'PB13', '28': 'PB14', '29': 'PB15', '30': 'PA8',
    '31': 'PA9', '32': 'PA10', '33': 'PA11', '34': 'PA12', '35': 'VSS', '36': 'VDD',
    '37': 'PA13', '38': 'PA14', '39': 'PA15', '40': 'PB3', '41': 'PB4', '42': 'PB5',
    '43': 'PB6', '44': 'PB7', '45': 'PB8', '46': 'PB9', '47': 'VSS', '48': 'VDD'
}
for p, ds_name in stm32_lqfp48_ds.items():
    info = comps['U3']['pins'].get(p)
    sch_name = strip_pin_suffix(info['pinfunction'], p)
    if sch_name.upper() != ds_name.upper():
        mismatches.append(('U3', p, ds_name, sch_name, info['net']))

# 3. Other ICs
other_ds = {
    'U1': {'1': 'VIN', '2': 'GND', '3': 'EN', '4': 'NC', '5': 'VOUT'},
    'U4': {'1': 'I/O1', '2': 'GND', '3': 'I/O2', '4': 'I/O3', '5': 'VBUS', '6': 'I/O4'},
    'U5': {'1': 'I/O1', '2': 'GND', '3': 'I/O2', '4': 'I/O3', '5': 'VBUS', '6': 'I/O4'},
    'U6': {'1': 'VCC1', '2': 'TXD', '3': 'RXD', '4': 'GND1', '5': 'CANL', '6': 'CANH', '7': 'GND2', '8': 'VCC2'},
    'U7': {'1': 'NC', '2': '', '3': 'GND', '4': '', '5': 'VCC'},
    'U8': {'1': 'NC', '2': '', '3': 'GND', '4': '', '5': 'VCC'},
    'U9': {'1': 'NC', '2': '', '3': 'GND', '4': '', '5': 'VCC'},
    'U10': {'1': 'IN', '2': 'GND', '3': 'OUT'},
    'D6': {'1': 'K', '2': 'K', '3': 'A'},
    'Y1': {'1': '1', '2': 'G', '3': '3', '4': 'G'}
}
for ref, pinmap in other_ds.items():
    for p, ds_name in pinmap.items():
        info = comps[ref]['pins'].get(p)
        sch_name = strip_pin_suffix(info['pinfunction'], p)
        if sch_name.upper() != ds_name.upper():
            mismatches.append((ref, p, ds_name, sch_name, info['net']))

print(f"Pinout name mismatches across U1..U10, D6, Y1: {len(mismatches)}")
for m in mismatches:
    print("  MISMATCH:", m)

# 4. Print detailed functional connection table for every component in the design
print("\n=== Complete Component Connection Audit ===")
for ref in sorted(comps.keys(), key=lambda x: (''.join(filter(str.isalpha, x)), int(''.join(filter(str.isdigit, x)) or 0))):
    c = comps[ref]
    pin_list = []
    for p in sorted(c['pins'].keys(), key=lambda x: int(x) if x.isdigit() else x):
        net = c['pins'][p]['net']
        # find other nodes on this net
        others = [f"{r}.{pn}" for (r, pn, _) in nets[net] if not (r == ref and pn == p)]
        others_str = ",".join(others[:5]) + (f"...(+{len(others)-5})" if len(others) > 5 else "")
        pin_list.append(f"P{p}:{net}[->{others_str}]")
    print(f"{ref:<4} ({c['value']:<15} LCSC={c['lcsc'] or '-':<9}): " + " | ".join(pin_list))
