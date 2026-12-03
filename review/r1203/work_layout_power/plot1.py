from dc import *
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
P=m['parts']
def pad(ref,num,layers=(0,)):
    out=[]
    for p in P[ref]['pads']:
        if p['num']==num: out+=box_mask(p['box'],layers,p['code'])
    return out
def show(res,fname,crop,title,vmax=None):
    Jx,Jy=edge_currents(res)
    Jm=np.zeros(res['idx'].shape)
    for l in range(L):
        jx=np.abs(Jx[l]); jy=np.abs(Jy[l])
        Jm[l]=np.sqrt(jx**2+jy**2)*1.0  # A per cell edge (cell width S) -> A/mm = /S
    Jm=Jm/S  # A/mm sheet current density
    x0,y0,x1,y1=crop
    fig,ax=plt.subplots(2,2,figsize=(20,12))
    for l in range(4):
        a=ax[l//2][l%2]
        sl=Jm[l][int((y0-Y0)/S):int((y1-Y0)/S),int((x0-X0)/S):int((x1-X0)/S)]
        im=a.imshow(np.where(sl>0,sl,np.nan),extent=(x0,x1,y1,y0),cmap='inferno',vmin=0,vmax=vmax or np.nanpercentile(Jm[Jm>0],99.5))
        a.set_title("%s %s A/mm"%(LN[l],title)); plt.colorbar(im,ax=a,fraction=0.03)
    plt.tight_layout(); plt.savefig(fname,dpi=70); plt.close()
if __name__=="__main__":
    r=solve('VBUS',pad('J1','1',(0,1,2,3)),pad('Q3','5'),I=30,crop=(0,40,72,73))
    show(r,'vbus_q3.png',(0,40,72,73),'VBUS XT60->Q3 30A',vmax=30)
