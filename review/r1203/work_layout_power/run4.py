from run2 import *
import sys
for r in ['C1','C2','C3','C20','C23','C26','C19','C25','C45','C46','C47','Q1','Q3','Q5']:
    inj=[(pad(r,'5' if r[0]=='Q' else '1'),-10.0)]
    V=solve_multi(B,J1,inj,verbose=False)
    print(r,"R from XT60+ = %.3f mOhm"%(-padV(V,B,inj[0][0])/10*1e3))
