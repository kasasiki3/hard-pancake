from dc import *
P=m['parts']
B=build('VBUS')
n=B['n']
ns,lab=cg.connected_components(sp.coo_matrix((B['g'],(B['rows'],B['cols'])),shape=(n,n)),directed=False)
print("VBUS comps",ns)
sizes=np.bincount(lab); 
big=np.argsort(-sizes)[:8]; print([(int(b),int(sizes[b])) for b in big])
def comp_of(ref,num):
    out=set()
    for p in P[ref]['pads']:
        if p['num']==num and p['net']=='VBUS':
            for c in box_mask(p['box'],(0,1,2,3),p['code']):
                if B['idx'][c]>=0: out.add(int(lab[B['idx'][c]]))
    return out
for r,nu in [('J1','1'),('C1','1'),('C2','1'),('C3','1'),('Q1','5'),('Q3','5'),('Q5','5'),('C20','1'),('C23','1'),('C26','1'),('C45','1'),('C46','1'),('C47','1'),('C60','1'),('C62','1'),('C19','1'),('C25','1')]:
    print(r,nu,comp_of(r,nu))
