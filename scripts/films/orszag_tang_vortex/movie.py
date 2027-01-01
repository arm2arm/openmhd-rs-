import ctypes as C, json, time, sys, subprocess, math
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache

R=Path("results/film")
ev=json.loads((R/"evidence.json").read_text())
ts=[s["t"] for s in ev["samples"]]
data=[np.fromfile(R/f"s{i:02}.bin",np.float32).reshape(64,64,64,4) for i in range(13)]
renderer=C.CDLL(str(R/"render.dylib"))
ptr=C.c_void_p
renderer.render.argtypes=[ptr,ptr,C.c_float,ptr]
renderer.render.restype=C.POINTER(C.c_ubyte)
renderer.setup()
W,H=3840,2160
white="#f1f5fc"
gray="#a2b7ca"
cyan="#6ef5ff"
amber="#ff9e56"
lilac="#c3b6ff"
@lru_cache(None)
def font(size,weight):
    return ImageFont.truetype("/System/Library/Fonts/"+("Menlo" if weight==6 else "Avenir Next")+".ttc",size,index=0 if weight==6 else weight)

def draw(n):
    phase=n/479
    yaw=math.radians(-60+109*(.5-.5*math.cos(phase*math.pi)))
    el=math.radians(35+14*math.sin(phase*math.pi)-6*phase)
    eye=np.array([math.cos(yaw)*math.cos(el),math.sin(yaw)*math.cos(el),math.sin(el)])
    right=np.array([-math.sin(yaw),math.cos(yaw),0])
    up=np.cross(eye,right)
    scale=1190+33*math.cos(phase*math.pi*2)
    cam=np.array([list(u)+[0] for u in (right,up,eye)]+[[2430,1080,scale,0]],np.float32)
    assert np.allclose(np.cross(right,up),eye)
    assert 2430-abs(right).sum()*scale/2>1100
    q=np.clip((n-12)/36,0,12)
    a=min(int(q),11)
    u=np.clip((q-a-.10)/.80,0,1)
    f=u-.22*math.sin(2*math.pi*u)/(2*math.pi)
    t=ts[a]*(1-f)+ts[a+1]*f
    snap=f==0 or f==1
    buf=renderer.render(data[a].ctypes.data,data[a+1].ctypes.data,f,cam.ctypes.data)
    raw=np.ctypeslib.as_array(buf,shape=(H,W,4))
    im=Image.fromarray(raw)
    d=ImageDraw.Draw(im)
    def label(x,y,s,size=44,c=white,w=5,anchor="lm"):
        d.text((x,y),s,font=font(size,w),fill=c,anchor=anchor)
    def project(p):
        return tuple(np.rint([2430+scale*(p@right),1080-scale*(p@up)]).astype(int))
    for k in range(3):
        others=[j for j in range(3) if j!=k]
        for x in (-.5,.5):
            for y in (-.5,.5):
                p=np.zeros(3);p[others]=[x,y]
                d.line([project(p+v*np.eye(3)[k]) for v in [-.5,.5]],fill="#59768a" if p@eye>0 else "#233b51",width=2)
    for k in range(3):
        vec=np.array([right[k],-up[k]])
        o=np.array([3600,1925])
        d.line([tuple(o),tuple(o+vec*123)],fill=gray,width=4)
        label(*(o+vec*160),"xyz"[k],42,white,2,"mm")
    label(140,126,"OPENMHD-RS     /     C03 DRIFT",40,gray,2)
    label(135,258,"Orszag–Tang",130,white,2)
    label(140,380,"3D vortex   ·   64³ periodic grid",54,gray)
    d.line([(140,465),(972,465)],fill="#344655",width=2)
    label(140,570,f"t = {t:.3f}",74,white,6)
    label(972,578,"Snapshot" if snap else "Interpolated",46,lilac if snap else gray,5,"rm")
    d.line([(141,676),(972,676)],fill="#435467",width=4)
    d.line([(141,676),(141+t*831,676)],fill=lilac,width=5)
    for i in range(13):
        d.circle((141+i*831/12,676),9,fill=lilac if i/12<=t+1e-8 else "#738697")
    d.circle((141+t*831,676),15,fill=white)
    label(140,748,"0",38,gray,6)
    label(556,748,"13 snapshots",40,gray,5,"mm")
    label(972,748,"1",38,gray,6,"rm")
    d.line([(143,880),(234,880),(210,866)],fill=cyan,width=6)
    d.line([(234,880),(210,894)],fill=cyan,width=6)
    label(274,880,"Magnetic field lines",55,cyan,2)
    d.rounded_rectangle((141,979,233,995),8,fill=amber)
    label(274,984,"Current sheets",55,amber,2)
    label(274,1057,"|curl B| > 11   ·   code units",44,gray)
    label(140,1193,"Gas density",54,white,2)
    label(972,1193,"z = 0.50",43,lilac,6,"rm")
    # Center plane through cell centers above and below z=1/2.
    rho=(1-f)*data[a][31:33,...,3].mean(0)+f*data[a+1][31:33,...,3].mean(0)
    colors=np.array([[8,18,42],[34,49,102],[101,95,199],[179,138,238],[246,197,228],[255,248,214]])
    lut=np.array([np.interp(np.linspace(0,5,256),np.arange(6),c) for c in colors.T]).T.astype("uint8")
    sl=Image.fromarray(rho[::-1].astype("f")).resize((720,720),Image.Resampling.BILINEAR)
    im.paste(Image.fromarray(lut[np.clip(np.asarray(sl)*510,0,255).astype(int)]),(141,1270))
    d=ImageDraw.Draw(im)
    d.rectangle((140,1269,861,1990),outline="#6c7190",width=2)
    im.paste(Image.fromarray(lut[::-1,None,:]).resize((23,720)),(903,1270))
    for i in range(6):
        label(950,1990-i*144,f"{i/10:.1f}",37,gray,6)
    label(141,2054,"+x right    /    +y up",37,gray)
    return im

def encode(start,stop,path):
    tic=time.perf_counter()
    p=subprocess.Popen(["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgba","-s","3840x2160","-r","24","-i","-","-an","-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p","-c:v","libx264","-threads","8","-crf","15","-preset","fast","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-movflags","+faststart",path],stdin=subprocess.PIPE)
    for n in range(start,stop):
        p.stdin.write(draw(n).tobytes())
        if (n-start)%24==0:print(n,round(time.perf_counter()-tic,2),flush=True)
    p.stdin.close()
    assert p.wait()==0
    print("seconds",time.perf_counter()-tic,flush=True)
if __name__=="__main__":
    if len(sys.argv)==3:draw(int(sys.argv[1])).save(sys.argv[2])
    else: encode(int(sys.argv[1]),int(sys.argv[2]),sys.argv[3])
