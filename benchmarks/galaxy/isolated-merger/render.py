"""Render physical snapshots with numpy, scipy, Pillow and ffmpeg. No interpolation."""
import argparse
from functools import lru_cache
import os
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, gaussian_filter1d
from scipy.spatial import cKDTree

from review import frame

NAVY, TEXT, MUTED, CYAN = '#081521', '#f0f7ff', '#adc6d6', '#84e1de'
W, H, SIDE = 1920, 922, 574
XS, Y = (58, 674, 1290), 184
# Colour encodes log10(gas cell mass / actual cell area) in solar masses per pc².
STOPS = [-.2, .5, 1, 1.65, 2.3, 3, 3.8, 4.5, 5]
RGB = np.array([[27,42,74],[36,65,112],[32,99,137],[36,148,151],[70,194,163],
                [191,224,145],[253,213,109],[246,135,81],[245,86,120]])
LOGS = np.linspace(STOPS[0], STOPS[-1], 2048)
LUT = np.stack([np.interp(LOGS, STOPS, col) for col in RGB.T], axis=1).astype('u1')


@lru_cache(None)
def font(size, bold):
    name = 'DejaVuSans'+('-Bold' if bold else '')+'.ttf'
    file = Path(os.environ.get('PLOT_FONT_DIR', '/usr/share/fonts/truetype/dejavu'))/name
    return ImageFont.truetype(str(file), size)


def label(draw, pos, s, size=22, color=TEXT, bold=False, anchor='la'):
    draw.text(pos, s, fill=color, font=font(size, bold), anchor=anchor)


def grid(center, width, n):
    t = ((np.arange(n)+0.5)/n-0.5)*width
    xy = np.empty((n,n,2))
    xy[:,:,0] = t+center[0]
    xy[:,:,1] = -t[:,None]+center[1]
    return xy


def cells(tree, color, center, width, edges):
    n = SIDE*(2 if edges else 1)
    # The simulation clips each cell to a 1.5 kpc circle at the free surface.
    _, ids = tree.query(grid(center, width, n), distance_upper_bound=1.5)
    pixels = color[ids]
    if edges:
        line = np.zeros_like(ids, bool)
        line[1:] |= ids[:-1] != ids[1:]
        line[:,1:] |= ids[:,:-1] != ids[:,1:]
        pixels[line] = (pixels[line]*0.3).astype('u1')
    im = Image.fromarray(pixels)
    return im.resize((SIDE,SIDE), Image.Resampling.LANCZOS) if edges else im


def particles(x, center, width):
    # Equal masses. Smooth the displayed point counts by less than a pixel.
    h, _, _ = np.histogram2d(*(x-center).T, bins=SIDE, range=[[-width/2,width/2]]*2)
    h = h.T[::-1]
    amount = 1-np.exp(-2.2*gaussian_filter(h,0.66))
    rgb = [7,18,31]+amount[:,:,None]*np.array([137,218,206])
    return Image.fromarray(np.uint8(rgb))


def scale(draw, x, width):
    extent = max(q*10.**p for p in range(-1,4) for q in (1,2,5) if q*10.**p <= width*.27)
    right = x+SIDE-2
    left = right-round(extent/width*SIDE)
    draw.line((left,Y+SIDE+23,right,Y+SIDE+23), fill=TEXT, width=3)
    for end in (left,right):
        draw.line((end,Y+SIDE+16,end,Y+SIDE+29), fill=TEXT, width=3)
    label(draw,(left-14,Y+SIDE+22),f'{extent:g} kpc',19, MUTED,anchor='rm')


def picture(path, dm_width, gas_width):
    a, b, area, _ = frame(path)
    centers = a[15:27].reshape(4,3)[:,:2]
    midpoint = centers[:2].mean(0)
    tree = cKDTree(b[:20000,:2])
    index = np.clip(np.searchsorted(LOGS, np.log10(5./area)),0,len(LUT)-1)
    color = np.vstack((LUT[index], np.array([7,18,31], dtype='u1')))
    im = Image.new('RGB',(W,H),NAVY)
    d = ImageDraw.Draw(im)
    label(d,(58,32),'Two gas disks in live dark matter halos',43,bold=True)
    label(d,(W-56,32),f'{a[0]/1000:.2f} Gyr',43,CYAN,True,'ra')
    label(d,(58,104),'20,000 gas cells     /     20,000 halo particles     /     Isothermal gas in the orbital plane',23,MUTED)
    label(d,(W-56,104),f'Core separation      gas  {a[1]:.2f} kpc      halos  {a[2]:.2f} kpc',22,MUTED,anchor='ra')
    gas_a = centers[0]
    panels = [
        ('Projected dark matter', dm_width, particles(b[20000:,:2],centers[2:].mean(0),dm_width)),
        ('Gas surface density', gas_width,cells(tree,color,midpoint,gas_width,False)),
        ('Voronoi cells around core A',14.,cells(tree,color,gas_a,14.,True))
    ]
    for x,(title,width,img) in zip(XS,panels):
        label(d,(x,148),title,24,bold=True)
        im.paste(img,(x,Y))
        d.rectangle((x,Y,x+SIDE-1,Y+SIDE-1),outline='#435970')
        scale(d,x,width)
        label(d,(x,Y+SIDE+10), f'{width:,.0f} kpc field',19,MUTED)
    # Outline the detail field in the gas view.
    x,y = (gas_a-midpoint)*SIDE/gas_width
    x += XS[1]+SIDE/2
    y = Y+SIDE/2-y
    dr = SIDE*7/gas_width
    d.rectangle((x-dr,y-dr,x+dr,y+dr),outline='#fff5cf',width=2)
    label(d,(58,833),'Gas surface density   (M☉ / pc²)',22)
    bar = Image.fromarray(LUT[None,:,:]).resize((740,18))
    im.paste(bar,(448,837))
    for k in range(6):
        x = round(448+740*(k-LOGS[0])/(LOGS[-1]-LOGS[0]))
        label(d,(x,867),f'{10**k:,}'+('+' if k==5 else ''),18,MUTED,anchor='ma')
    label(d,(XS[2],830),'White square shows the 14 kpc detail.',21)
    label(d,(XS[2],864),'Zoom changes with separation. Colours stay fixed.',19,MUTED)
    return im


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--previews',action='store_true')
    parser.add_argument('--continuation',type=Path,help='verified outputs from 7.70 to 10 Gyr')
    args=parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    files=sorted(args.source.glob('frame-*.bin'))
    assert len(files)==386
    if args.continuation:
        extra=sorted(args.continuation.glob('frame-*.bin'))
        assert len(extra)==116 and files[-1].read_bytes()==extra[0].read_bytes()
        files.extend(extra[1:])
    d=np.array([np.fromfile(f,'<f8',count=3,offset=16) for f in files])
    assert np.array_equal(d[:,0],np.arange(len(d))*20)
    # Smooth only the camera width. No time interpolation of physical fields.
    width1 = gaussian_filter1d(d[:,2], 2)+460
    width2 = np.maximum(gaussian_filter1d(d[:,1], 2)+70,d[:,1]+54)
    stills = {0,203,260,341,347,385,len(files)-1}
    def render(k):
        return picture(files[k],width1[k],width2[k])
    if args.previews:
        for i in sorted(stills):
            render(i).save(args.out/f'snapshot-{i:03}.png')
        return
    cmd=['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}',
         '-framerate','16','-i','-','-an','-c:v','libx264','-pix_fmt','yuv420p','-preset','medium',
         '-threads','4','-crf','18','-movflags','+faststart',str(args.out/'merger.mp4')]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as pipe, ThreadPoolExecutor(5) as pool:
        for start in range(0,len(files),15):
            for i,im in enumerate(pool.map(render, range(start,min(len(files),start+15))),start):
                if i in stills:
                    im.save(args.out/f'snapshot-{i:03}.png')
                pipe.stdin.write(im.tobytes())
        pipe.stdin.close()
        assert pipe.wait()==0


if __name__ == '__main__':
    main()
