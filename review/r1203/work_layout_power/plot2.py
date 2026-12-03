from dc import *
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
def jmap(B,V):
    Jx,Jy=currents(B,V)
    return np.sqrt(Jx**2+Jy**2)/S   # A/mm
def draw(Jm,fname,crop,title,vmax):
    x0,y0,x1,y1=crop
    fig,ax=plt.subplots(2,2,figsize=(22,13))
    for l in range(4):
        a=ax[l//2][l%2]
        sl=Jm[l][int((y0-Y0)/S):int((y1-Y0)/S),int((x0-X0)/S):int((x1-X0)/S)]
        im=a.imshow(np.where(sl>0.02,sl,np.nan),extent=(x0,x1,y1,y0),cmap='inferno',vmin=0,vmax=vmax)
        a.set_title("%s %s [A/mm]"%(LN[l],title)); plt.colorbar(im,ax=a,fraction=0.03)
        a.set_xticks(range(int(x0),int(x1)+1,5)); a.set_yticks(range(int(y0),int(y1)+1,5)); a.grid(alpha=.3)
    plt.tight_layout(); plt.savefig(fname,dpi=65); plt.close()
