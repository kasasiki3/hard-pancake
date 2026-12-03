from dc import *
from plot1 import pad, show
def cut(res,x,y0,y1):
    Jx,Jy=edge_currents(res)
    i=int((x-X0)/S)
    out=[]
    for l in range(4):
        col=Jx[l][int((y0-Y0)/S):int((y1-Y0)/S), i]
        w=(res['on'][l][int((y0-Y0)/S):int((y1-Y0)/S), i]).sum()*S
        out.append((LN[l],round(float(col.sum()),2),round(w,2)))
    return out
if __name__=="__main__":
    for tgt in ("Q5",):
        r=solve('VBUS',pad('J1','1',(0,1,2,3)),pad(tgt,'5'),I=30,crop=(0,40,72,73))
        for x in (14,18,22,26,30,34,38,42,46,50):
            print(tgt,"x=",x,cut(r,x,40,73))
