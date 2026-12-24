# Zel'dovich start, 32^3 particles, 50 Mpc/h box mapped to length 2, BBKS shape, sigma8 = 0.8 today
import numpy as np
N,L,Om=32,50.,.3; rng=np.random.default_rng(7)
k1=2*np.pi*np.fft.fftfreq(N,L/N); K=np.stack(np.meshgrid(k1,k1,k1,indexing='ij')); k=np.sqrt((K**2).sum(0)); k[0,0,0]=1
def P(k):
    q=k/(Om*1.); q=k/0.21
    T=np.log(1+2.34*q)/(2.34*q)*(1+3.89*q+(16.1*q)**2+(5.46*q)**3+(6.71*q)**4)**-.25
    return k*T*T
kk=np.logspace(-4,2,20000); x=8*kk; W=3*(np.sin(x)-x*np.cos(x))/x**3
f=kk**3*P(kk)*W*W/(2*np.pi**2); s2=np.sum((f[1:]+f[:-1])/2*np.diff(np.log(kk))); A=.64/s2
w=np.fft.fftn(rng.standard_normal((N,)*3)); d=w*np.sqrt(A*P(k)*(N/L)**3); d[0,0,0]=0
d[np.abs(K).max(0)>=np.pi*N/L*.999]=0
psi=np.stack([np.fft.ifftn(1j*K[i]/k**2*d).real for i in range(3)])
H=lambda a:np.sqrt(Om/a**3+1-Om)
def D(a):
    s=(np.arange(20000)+.5)/20000*a; return H(a)*np.sum(1/(s*H(s))**3)*a/20000
a=.1; g=D(a)/D(1.); h=1e-4; fr=(np.log(D(a*(1+h)))-np.log(D(a*(1-h))))/(2*h)
psi*=2/L*g; q=np.stack(np.meshgrid(*[(np.arange(N)+.5)*2/N]*3,indexing='ij'))
x=(q+psi)%2; p=a*a*H(a)*fr*psi
print("rms displacement / spacing",np.sqrt((psi**2).sum(0).mean())/(2/N),"growth",g,"f",fr)
np.concatenate([x,p]).reshape(6,-1).T.astype('<f8').tofile('ic.bin')
