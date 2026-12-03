import re,sys
s=open('kicad/pancake.kicad_pcb',encoding='utf-8').read()
refs=sys.argv[1:]
# split footprints
idx=[m.start() for m in re.finditer(r'\n\t\(footprint ',s)]
idx.append(len(s))
for a,b in zip(idx,idx[1:]):
    blk=s[a:b]
    m=re.search(r'\(property "Reference" "([^"]+)"',blk)
    if not m or m.group(1) not in refs: continue
    at=re.search(r'\(at ([\d.\-]+) ([\d.\-]+)(?: ([\d.\-]+))?\)',blk)
    print("FP",m.group(1),at.group(0), re.search(r'\(layer "([^"]+)"',blk).group(1))
    for p in re.finditer(r'\(pad "([^"]*)" (\w+) (\w+) \(at ([\d.\-]+) ([\d.\-]+)(?: ([\d.\-]+))?\)\s+\(size ([\d.]+) ([\d.]+)\)(.*?)\(net "([^"]*)"\)',blk,re.S):
        print("  pad",p.group(1),p.group(2),"at",p.group(4),p.group(5),"rot",p.group(6),"size",p.group(7),p.group(8),"net",p.group(10).split('/')[-1])
