# 独立検算（自前）: 損失を数式で出し、熱は2D有限差分（銅1枚の等価シート＋両面対流）で定常解を出して、既存モデルの数値と突き合わせる。
import numpy as np, math, csv
import scipy.sparse as sp, scipy.sparse.linalg as spl
VB=25.2
def rf(T): return np.interp(T,[25,100,150,175],[1.0,1.4,1.8,2.0])
R25=2.4e-3
def psw(i,f=20e3,k=1.0):
    ton=10.5e-9/60e-3; toff=10.5e-9/120e-3
    return 0.5*VB*abs(i)*(ton+toff)*k*f+60e-9*VB*f+1700e-12*VB**2*f
def dtl(i,f=20e3): return 0.8*i*2*600e-9*f
# ---- 損失（25℃時のa,b）: rot（電流振幅A）
def rot(A,f=20e3):
    irms2=A*A/2; ibat=0.866*A
    sw=0.5*VB*(A/math.pi)*(10.5e-9/60e-3+10.5e-9/120e-3)*f+60e-9*VB*f+1700e-12*VB**2*f
    return {q:(irms2/2,sw+0.8*(A/math.pi)*2*600e-9*f) for q in "123456"} | {"7":(ibat**2,0)}
# ---- 板: 1mmメッシュ、シート導電 Gs(W/K) ＋対流 h
pos={}
for r in csv.DictReader(open("../pos.csv",encoding="utf-8")):
    if r["Ref"] in ("Q1","Q2","Q3","Q4","Q5","Q6","Q7"): pos[r["Ref"][1]]=(float(r["PosX"]),-float(r["PosY"]))
def solve(loads,Gs,h=10.0,Rjb=2.3,W=92,H=73,extraW=0.0):
    # loads: {'1':(a,b)}; 反復でTj
    n=1.0; nx,ny=int(W/n),int(H/n)
    idx=lambda i,j:j*nx+i
    rows=[];cols=[];vals=[]
    for j in range(ny):
        for i in range(nx):
            for di,dj in((1,0),(0,1)):
                ii,jj=i+di,j+dj
                if ii<nx and jj<ny:
                    g=Gs  # 正方形メッシュ→辺の導電＝Gs
                    a,b=idx(i,j),idx(ii,jj); rows+= [a,b,a,b]; cols+=[b,a,a,b]; vals+=[-g,-g,g,g]
    G=sp.csc_matrix((vals,(rows,cols)),shape=(nx*ny,nx*ny))+sp.identity(nx*ny)*(2*h*(n*1e-3)**2)
    T=np.full(7,100.0)
    cells={}
    for q,(x,y) in pos.items():
        cells[q]=[idx(min(nx-1,max(0,int(x+dx))),min(ny-1,max(0,int(y+dy)))) for dx in range(-2,3) for dy in range(-2,3)]
    lu=spl.splu(G)
    for it in range(30):
        P={q:loads[q][0]*R25*float(rf(T[int(q)-1]))+loads[q][1] for q in loads}
        qv=np.zeros(nx*ny)
        for q,p in P.items():
            for c in cells[q]: qv[c]+=p/len(cells[q])
        th=lu.solve(qv)
        Tn=np.array([40+th[cells[str(k)]].mean()+P[str(k)]*Rjb for k in range(1,8)])
        if abs(Tn-T).max()<0.05: break
        T=Tn
    return T,P
if __name__=="__main__":
    for A in (13.7,):
        L=rot(A)
        print("rot",A,{q:(round(a*R25,3),round(b,3)) for q,(a,b) in L.items()})
        for name,Gs,h in (("4層全結合 fill0.6 (Gs=0.025)",0.0248,10),("4層全結合 fill0.3",0.0124,10),("上面のみ fill0.5 (Gs=0.0068)",0.0068,10),("上面のみ fill0.3",0.0041,10),("上面のみ fill0.5 h=7",0.0068,7)):
            T,P=solve(L,Gs,h)
            print("  %-34s"%name,"Tj(Q1..Q7)=",np.round(T,0), "総損失 %.1fW"%sum(P.values()))
