"""Periodic slices of the actual 3D cells around the first remap. Requires Pycairo."""
from itertools import product
from pathlib import Path
import gzip
import sys
import cairo
import numpy as np
from verify import unpack, require, review

W, H = 1500, 934
SIDE, WIDTH = 448, 0.60
DARK, TEXT, GRID = "102f38", "465e67", "d3ddde"


def rgb(code):
    return tuple(int(code[k:k+2],16)/255 for k in (0,2,4))


def colour(density):
    edge = "167189" if density < 1 else "cf5624"
    a = min(1., abs(density-1)/0.17)
    return tuple((1-a)*f+a*t for f,t in zip(rgb("f7f5e9"),rgb(edge)))


def clip(poly, normal, bound):
    """Sutherland–Hodgman in z=0 with the full 3D bisector distance."""
    result = []
    a = poly[-1]
    da = normal@a-bound
    for b in poly:
        db = normal@b-bound
        if (da <= 0) != (db <= 0):
            result.append(a+(da/(da-db))*(b-a))
        if db <= 0:
            result.append(b)
        a, da = b, db
    return result


def sections(frame, origin):
    # For each xy image only the nearest vertical lift can win.
    # A full box padding also includes all competing xy images.
    positions = {}
    for key, row in frame.items():
        p = (row[:3]-origin+0.5)%1.-0.5
        for dx,dy in product((-1,0,1), repeat=2):
            q = p+np.array((dx,dy,0))
            if np.max(np.abs(q[:2])) <= 0.5+WIDTH/2:
                positions[key,dx,dy] = q
    area = 0.
    pieces = []
    for owner,p in positions.items():
        poly = [np.array(x)*WIDTH/2 for x in ((-1,-1),(1,-1),(1,1),(-1,1))]
        for k,q in positions.items():
            if k != owner and poly:
                poly = clip(poly, (q-p)[:2], 0.5*(q@q-p@p))
        if poly:
            poly = np.array(poly)
            x, y = poly.T
            cross = x*np.roll(y,-1)-y*np.roll(x,-1)
            a = cross.sum()/2
            area += a
            if a > 1e-14:
                center = cross@(poly+np.roll(poly,-1,axis=0))/(6*a)
                pieces.append((owner[0],poly,a,center))
    require(abs(area-WIDTH**2)<1e-12, "slice gap")
    return pieces


def plot(path, destination):
    raw = gzip.decompress((path/"mixed-4-rest.gz").read_bytes())
    summary = review.read(path/"comparison.json")["measurements"]["cases"]["mixed-4-rest"]
    require(review.sha(raw)==summary["sha256"], "unbound trace")
    frames, links = unpack(raw)
    split, merge = links[0], links[2]
    site = split["site"]
    require(site == merge["site"], "different site")
    child = frames[1][1][site]
    origin = np.array([0.,0.75,child[2]])
    volume = split["volume"]
    owners = sorted(volume, key=volume.get, reverse=True)
    canvas = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(canvas)
    ctx.set_source_rgb(1,1,1)
    ctx.paint()

    def ink(code):
        ctx.set_source_rgb(*rgb(code))

    def text(x,y,label,size,color=DARK,bold=False,align=0):
        ctx.select_font_face("Arial", cairo.FONT_SLANT_NORMAL, int(bold))
        ctx.set_font_size(size)
        ink(color)
        ctx.move_to(x-align*ctx.text_extents(label).x_advance, y)
        ctx.show_text(label)

    def rect(x,y,w,h,code):
        ink(code)
        ctx.rectangle(x,y,w,h)
        ctx.fill()

    def polygon(left, poly):
        xy = poly*np.array([1,-1])*(SIDE/WIDTH)+np.array([left+SIDE/2,179+SIDE/2])
        ctx.move_to(*xy[0])
        for p in xy[1:]:
            ctx.line_to(*p)
        ctx.close_path()

    text(48,58,"Ten neighbours supply one new Voronoi cell",43,bold=True)
    text(49,100,f"3D periodic MHD    /    Slice at z = {origin[2]:.4f} through the x boundary    /    Width 0.60 box lengths",23,TEXT)
    text(1094,39,"Gas density",20,TEXT,True)
    for i in range(354):
        ctx.set_source_rgb(*colour(0.83+0.34*i/353))
        ctx.rectangle(1095+i,52,1,16)
        ctx.fill()
    for i,v in enumerate(["0.83","1.00","1.17"]):
        text(1095+177*i,95,v,20,TEXT,align=0.5*i)
    outline = None
    for j,(index,title) in enumerate([(0,"Before refinement"),(1,"After insertion"),(3,"After removal")]):
        left = 48+478*j
        cells = frames[index][1]
        text(left,154,title,28,bold=True)
        text(left+SIDE,154,f"{len(cells)} cells",23,TEXT,align=1)
        pieces = sections(cells,origin)
        for key, poly, area, center in pieces:
            polygon(left,poly)
            ctx.set_source_rgb(*colour(cells[key][4]))
            ctx.fill_preserve()
            ink(DARK)
            ctx.set_line_width(1.45)
            ctx.stroke()
            if key == site:
                outline = poly
        if outline is not None:
            polygon(left,outline)
            ctx.set_line_width(4 if j==1 else 2.5)
            if j==2:
                ctx.set_dash([7.,5.])
            ink(DARK)
            ctx.stroke()
            ctx.set_dash([])
        for key, poly, area, center in pieces:
            if key == site or (key in owners and area>0.006):
                x,y = center*np.array([1,-1])*(SIDE/WIDTH)
                # Offset the upper right label away from the oblique dashed edge.
                if j == 2 and key == split["target"]:
                    y -= 24
                label = "New" if key==site else str(int(key[16:],16))
                color = "ffffff" if cells[key][4]<0.88 or cells[key][4]>1.13 else DARK
                text(left+SIDE/2+x,179+SIDE/2+y+7,label,22,color,True,0.5)
        ctx.rectangle(left,179,SIDE,SIDE)
        ctx.set_line_width(2)
        ink(DARK)
        ctx.stroke()
    text(48,672,"Share of the new cell’s 3D volume",27,bold=True)
    text(1452,672,"Numbers identify the original cells. The dashed line marks the removed cell.",20,TEXT,align=1)
    for i,key in enumerate(owners):
        left = 49+714*(i//5)
        y = 714+39*(i%5)
        percent = 100*volume[key]/child[3]
        text(left+35,y,str(int(key[16:],16)),22,DARK,True,1)
        rect(left+53,y-15,472,15,"e3ebec")
        rect(left+53,y-15,472*percent/25,15,"167189")
        label = f"{percent:.2f}%" if percent>=0.1 else f"{percent:.4f}%" if percent>=0.001 else "<0.001%"
        text(left+650,y,label,22,align=1)
    rect(49,897,1401,1,GRID)
    text(49,923,"OpenMHD-RS    /    REANA    /    Mixed timesteps    /    First split and merge",18,TEXT)
    text(1450,923,"Volume fractions use all neighbours, including those outside the slice.",18,TEXT,align=1)
    canvas.write_to_png(str(destination))


if __name__ == "__main__":
    plot(Path(sys.argv[1]), Path(sys.argv[2]))
