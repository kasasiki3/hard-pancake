import re,sys,math
s=open('kicad/pancake.kicad_pcb',encoding='utf-8').read()
segs=[];vias=[]
for m in re.finditer(r'\(segment\s+\(start ([\d.\-]+) ([\d.\-]+)\)\s+\(end ([\d.\-]+) ([\d.\-]+)\)\s+\(width ([\d.]+)\)\s+\(layer "([^"]+)"\)\s+\(net "([^"]*)"\)',s):
    x1,y1,x2,y2,w=map(float,m.group(1,2,3,4,5)); segs.append((m.group(7),m.group(6),w,x1,y1,x2,y2))
for m in re.finditer(r'\(via\s+\(at ([\d.\-]+) ([\d.\-]+)\)\s+\(size ([\d.]+)\)\s+\(drill ([\d.]+)\).*?\(net "([^"]*)"\)',s,re.S):
    vias.append((m.group(5),float(m.group(1)),float(m.group(2)),float(m.group(3)),float(m.group(4))))
keys=sys.argv[1:]
tot={}
for n,l,w,x1,y1,x2,y2 in segs:
    if any(k in n for k in keys):
        L=math.hypot(x2-x1,y2-y1); tot[(n,l,w)]=tot.get((n,l,w),0)+L
        print(f"SEG {n} {l} w={w} ({x1},{y1})->({x2},{y2}) L={L:.2f}")
for n,x,y,sz,d in vias:
    if any(k in n for k in keys): print(f"VIA {n} ({x},{y}) size={sz} drill={d}")
print("TOTAL");[print(k,round(v,2)) for k,v in sorted(tot.items())]
