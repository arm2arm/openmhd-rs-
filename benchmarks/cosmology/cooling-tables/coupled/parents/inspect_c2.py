"""One read-only audit of a retained public C2 output. No physics steps."""
import json,struct,hashlib,math
from pathlib import Path
from math import fsum,isfinite
from itertools import chain
W=50.
fb=.0482/.308
def load(name,side,a):
 data=Path(name).read_bytes()
 digest=hashlib.sha256(data).hexdigest()
 head=struct.unpack_from('<6d',data)
 n=side**3
 assert head[0]==a and head[4:]==(n,n) and len(data)==48+n*184
 frame=memoryview(data)
 return dict(name=name,sha256=digest,bytes=len(frame),head=head),struct.iter_unpack('<16d',frame[48:48+128*n]),struct.iter_unpack('<7d',frame[48+128*n:])
def kin(m,u):
 return .5*m*(u[0]*u[0]+u[1]*u[1]+u[2]*u[2])
def inspect():
 info,gas,dark=load('a-0.2000.bin',32,.2)
 a,step,repeats,released,ng,nd=info['head']
 thermal=owed=kinetic=mass=0.
 least=math.inf
 most=0.
 volumes=[]
 for q in gas:
  m=q[3]
  assert all(map(isfinite,q)) and m>0 and q[8]==q[9]==0 and q[15]>0
  assert all(0<=p<W for p in q[:3])
  e=q[7]-kin(1,q[4:7])/m
  assert e>0
  thermal+=e
  owed+=q[10]
  kinetic+=q[7]-e
  mass+=m
  least=min(m,least)
  most=max(m,most)
  volumes.append(q[15])
 dm=[]
 for m,x,y,z,u,v,w in dark:
  assert all(map(isfinite,(m,x,y,z,u,v,w))) and m>0 and all(0<=p<W for p in (x,y,z))
  dm.append(m)
  kinetic+=kin(m,(u,v,w))
 value=dict(a=a,step=step,repeats=repeats,thermal=thermal,owed=owed,kinetic=kinetic,
           released=released,mass=mass,least=least,most=most)
 info.update(value=value,volume_relative=fsum(volumes)/W**3-1,baryon_relative=mass/(mass+fsum(dm))/fb-1)
 columns=[0,1,2,3,4,5,7,8,10,11]
 for motion in ['collapsing','flow']:
  history=Path(motion+'-32-history.tsv').read_text().splitlines()
  saved=[row.split() for row in history if float(row.split()[0])==a]
  fields=['.6f','.0f','.0f','.10e','.10e','.10e','.10e','.12e','.4e','.4e']
  if saved:
   assert len(saved)==1
   info[motion+'_row']=saved[0]
   info[motion+'_matches']={k:float(format(val,f))==float(saved[0][j]) for (k,val),f,j in zip(value.items(),fields,columns,strict=True)}
 print(json.dumps(info,sort_keys=True),flush=True)
 assert abs(info['volume_relative'])<1e-9 and abs(info['baryon_relative'])<1e-9
 return info
def phases():
 # Identify groups in the common Lagrangian lattice using the matter-era
 # growing-mode displacement for lookup only. Compare the original positions
 # and velocities without any linear approximation, ID matching or fitting.
 coarse=W/32
 center=lambda p:p-W*round(p/W)
 speed=100*math.sqrt(.308/64)
 starts=[]
 allgroups={}
 for side in [32,64]:
  info,gas,dark=load('initial'+str(side)+'.bin',side,1/64)
  starts.append(info)
  if side==64:
   assert info['sha256']=='5eb049544a03564b3bd4d959cde284a9c5eed86f123addd8efbe14461cb25976'
  groups={}
  spacing=W/side
  offset_error=0.
  for cell,d in zip(gas,dark,strict=True):
   x=[(p-.5*fb*spacing)%W for p in d[1:4]]
   v=d[4:]
   index=tuple(math.floor((t-u/speed)/coarse+.125)%32 for t,u in zip(x,v))
   dx=[center(t-i*coarse) for t,i in zip(x,index)]
   groups.setdefault(index,[]).append((d[0],dx,v))
   offset_error=max(offset_error,max(abs(center(cell[j]-d[j+1]+.5*spacing)) for j in range(3)))
  allgroups[side]=groups
  info.update(gas_dm_offset_error=offset_error,groups=len(groups),counts={n:sum(len(l)==n for l in groups.values()) for n in sorted(set(map(len,groups.values())))})
 good=0
 errors=[0.,0.,0.]
 for key,row in allgroups[32].items():
  fine=allgroups[64].get(key,[])
  if len(row)!=1 or len(fine)!=8:continue
  good+=1
  mass,pos,vel=row[0]
  joined=fsum(v[0] for v in fine)
  errors[0]=max(errors[0],abs(joined/mass-1))
  for j,vec in enumerate([pos,vel],start=1):
   for k,x in enumerate(vec):
    errors[j]=max(errors[j],abs(x-fsum(v[0]*v[j][k] for v in fine)/joined))
 result=dict(starts=starts,complete_groups=good,max_errors=dict(mass_relative=errors[0],position_Mpc_h=errors[1],velocity_km_s=errors[2]))
 print(json.dumps(result,sort_keys=True),flush=True)
 return result
info=inspect()
p=phases()
