import re,math,collections,sys
sys.stdout.reconfigure(encoding='utf-8')
s=open('kicad/pancake.kicad_pcb',encoding='utf-8').read()
segs=[]
for m in re.finditer(r'\(segment\s+\(start ([\d.\-]+) ([\d.\-]+)\)\s+\(end ([\d.\-]+) ([\d.\-]+)\)\s+\(width ([\d.]+)\)\s+\(layer "([^"]+)"\)\s+\(net "([^"]*)"\)',s):
    x1,y1,x2,y2,w=map(float,m.group(1,2,3,4,5)); segs.append((m.group(7),m.group(6),w,x1,y1,x2,y2))
def d_pt_seg(px,py,x1,y1,x2,y2):
    dx,dy=x2-x1,y2-y1; L=dx*dx+dy*dy
    t=0 if L==0 else max(0,min(1,((px-x1)*dx+(py-y1)*dy)/L))
    return math.hypot(px-x1-t*dx,py-y1-t*dy)
def short(n): return n.split('/')[-1]
sens=sys.argv[1:]
for key in sens:
    res=collections.defaultdict(float)
    tot=0
    for n,l,w,x1,y1,x2,y2 in segs:
        if key not in n: continue
        L=math.hypot(x2-x1,y2-y1); k=max(1,int(L/0.1)); tot+=L
        for i in range(k):
            px=x1+(x2-x1)*(i+.5)/k; py=y1+(y2-y1)*(i+.5)/k
            near=set()
            for n2,l2,w2,a,b,c,d in segs:
                if l2!=l or n2==n: continue
                gap=d_pt_seg(px,py,a,b,c,d)-w/2-w2/2
                if gap<0.5: near.add((short(n2)))
            for nn in near: res[nn]+=L/k
    print(f"== {key} total {tot:.1f}mm; length with other-net trace within 0.5mm gap (same layer):")
    for nn,v in sorted(res.items(),key=lambda x:-x[1])[:10]: print(f"   {nn}: {v:.1f}mm")
