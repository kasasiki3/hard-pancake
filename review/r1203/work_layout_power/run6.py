from dc import *
B=build('VBUS'); on=B['on']
def runs(l,x):
    i=int((x-X0)/S); col=on[l][:,i]; r=[];s=None
    for j in range(NY):
        if col[j] and s is None: s=j
        if not col[j] and s is not None: r.append((round(Y0+s*S+S/2,1),round(Y0+(j-1)*S+S/2,1))); s=None
    return r
for x in (23,25,26,27,28,29,30,36,38,40):
    print(x,"F",runs(0,x),"In2",runs(2,x),"B",runs(3,x))
