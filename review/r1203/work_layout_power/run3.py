from run2 import *
from plot2 import *
inj=[(pad(q,'5'),-14.43) for q in ("Q1","Q3","Q5")]
V=solve_multi(B,J1,inj,verbose=False)
Jm=jmap(B,V)
np.save('J_vbus_rot43.npy',Jm)
draw(Jm,'vbus_rot43.png',(0,10,92,73),'VBUS 43A thirds',25)
