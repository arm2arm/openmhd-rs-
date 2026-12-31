"""Show the actual rate choices and the two separate refinement curves."""
import csv
import gzip
import json
import math
from plan import HERE

INK = "#143147"
GREY = "#466073"
RATE = ("#d5e7ee","#61adb4","#175573")
BLUE = "#126179"
RED = "#ad451b"


def text(x,y,label,colour=INK,size=16,align="start",bold=False):
    print(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
          f'font-weight="{700 if bold else 400}" fill="{colour}">{label}</text>')


def rates():
    with (HERE/"changes.tsv").open() as source:
        seq = [r for r in csv.DictReader(source,delimiter="\t") if r["case"]=="base-64"]
    text(32,116,"Which particles changed bin?",size=20,bold=True)
    text(32,145,"Each row follows one plane of 64 dark particles.",GREY)
    for i,colour in enumerate(RATE):
        x = 56+123*i
        print(f'<rect x="{x}" y="167" width="18" height="15" rx="2" fill="{colour}"/>')
        text(x+25,180,f"Bin {i}",INK,15)
    for t,col in enumerate(seq):
        for plane,v in enumerate(col["rates_per_plane"].split("|")):
            x,y = 64+6*t,205+25*plane
            print(f'<rect x="{x}" y="{y}" width="6.1" height="23" fill="{RATE[int(v)]}"/>')
            if not t:
                text(49,y+17,str(plane),GREY,15,"end")
    for step in (1,16,32,48,64):
        text(67+6*(step-1),427,str(step),GREY,15,"middle")
    text(257,457,"Synchronized interval",INK,16,"middle",True)


def errors():
    main = json.loads(gzip.decompress((HERE/"summary.json.gz").read_bytes()))["cases"]
    extra = json.loads(gzip.decompress((HERE/"matched-summary.json.gz").read_bytes()))["cases"]
    text(534,116,"What changed at equal drift width?",size=20,bold=True)
    text(534,145,"RMS difference in dark q from the bin 5 reference.",GREY)
    colors = [("Adaptive pairs",RED),("Uniform pairs",BLUE)]
    for x,(name,col) in zip((553,778),colors):
        print(f'<circle cx="{x}" cy="175" r="6" fill="{col}"/>')
        text(x+15,180,name,col,16,bold=True)
    left = 620
    points = [[main[k+"-64"]["vs_reference"]["DM_q"] for k in ("base","half","quarter")],
              [extra[f"level{k}-64"]["vs_reference"]["DM_q"] for k in (2,3,4)]]
    lo = math.floor(math.log10(min(min(seq) for seq in points)))
    hi = math.ceil(math.log10(max(max(seq) for seq in points)))
    def ordinate(level):
        return 206+193*(hi-level)/(hi-lo)
    for exponent in range(lo,hi+1):
        y = ordinate(exponent)
        print(f'<path d="M {left-10} {y:.2f} H 963" stroke="#d7e3ed" stroke-width="1"/>')
        text(left-21,y+5,f"1e{exponent}",GREY,15,"end")
    for series,(_,colour) in zip(points,colors):
        coordinates = [(left+166*i,ordinate(math.log10(error))) for i,error in enumerate(series)]
        nodes = " ".join(f"{x},{y:.2f}" for x,y in coordinates)
        print(f'<polyline points="{nodes}" fill="none" stroke="{colour}" stroke-width="3"/>')
        for x,y in coordinates:
            print(f'<circle cx="{x}" cy="{y:.2f}" r="6" fill="{colour}" stroke="white" stroke-width="1"/>')
    for i,count in enumerate((4,8,16)):
        text(left+166*i,427,str(count),GREY,15,"middle")
    text(785,457,"Dark drifts per synchronized interval",INK,16,"middle",True)


def draw():
    print('<svg xmlns="http://www.w3.org/2000/svg" width="750" height="390" '
          'viewBox="0 0 1000 520" font-family="Arial, Helvetica, sans-serif">')
    print('<title>Dark pair clocks in the expanding magnetic reference</title>')
    print('<desc>Of 512 particles, 256 switch from bin one to two in intervals 50 '
          'and 51. The comparison uses the same 64 gas steps in all trajectories.</desc>')
    print('<rect width="1000" height="520" fill="white"/>')
    text(30,40,"Adaptive gravity on the expanding magnetic wave",size=27,bold=True)
    text(30,70,"Moving 8³ gas cells and 8³ dark particles over 64 synchronized intervals",GREY,18)
    print('<path d="M 500 95 V 467" stroke="#d7e3ed" stroke-width="1"/>')
    rates()
    errors()
    text(32,498,"The left panel uses the first adaptive clock. The right panel holds the gas and PM steps fixed.",GREY)
    print("</svg>")


if __name__=="__main__":
    draw()
