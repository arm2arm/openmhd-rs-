"""Plot the measured force margins on the same direct midpoint positions."""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLUE = "#18558a"
ORANGE = "#ae471b"
TEXT = "#182f40"


def label(x,y,message,size=16,colour=TEXT,align="start",weight=400):
    print(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
          f'font-weight="{weight}" fill="{colour}">{message}</text>')


def pos(value):
    return round(590+value*1.25,2)


def main():
    with (HERE/"forces.tsv").open() as source:
        rows = [r for r in csv.DictReader(source,delimiter="\t") if r["positions"]=="direct"]
    print('<svg xmlns="http://www.w3.org/2000/svg" width="750" height="315" '
          'viewBox="0 0 1000 420" font-family="Arial, Helvetica, sans-serif">')
    print('<title>Force approximation shifts three clocks across a bin boundary</title>')
    print('<desc>At identical particle positions, two particles slow and one speeds up '
          'when the tree opening angle changes the force approximation.</desc>')
    print('<rect width="1000" height="420" fill="white"/>')
    label(35,42,"Three clock changes at the same particle positions",27,TEXT,weight=700)
    label(35,73,"Signed acceleration margin relative to the bin threshold, in parts per million",18)
    print(f'<circle cx="45" cy="106" r="7" fill="{BLUE}"/>')
    label(62,112,"Direct",17,BLUE,weight=600)
    print(f'<rect x="162" y="99" width="14" height="14" fill="{ORANGE}"/>')
    label(185,112,"TreePM  θ = 0.30",17,ORANGE,weight=600)
    label(35,154,"Particle",15,TEXT,weight=600)
    label(395,154,"Coarser bin",16,TEXT,"middle",600)
    label(745,154,"Finer bin",16,TEXT,"middle",600)
    for tick in range(-300,251,100):
        colour = "#536777" if tick==0 else "#d9e3ea"
        print(f'<path d="M {pos(tick)} 170 V 360" stroke="{colour}" stroke-width="1.5"/>')
        label(pos(tick),385,str(tick),16,TEXT,"middle")
    for n,key in enumerate(dict.fromkeys(r["id"] for r in rows)):
        y = 201+60*n
        label(35,y+6,key,18,TEXT,weight=600)
        pair = [r for r in rows if r["id"]==key]
        values = {r["gravity"]:float(r["above_threshold_ppm"]) for r in pair}
        a,b = values["direct"],values["quad"]
        print(f'<path d="M {pos(a)} {y} H {pos(b)}" stroke="#7991a4" stroke-width="3"/>')
        print(f'<circle cx="{pos(a)}" cy="{y}" r="8" fill="{BLUE}"/>')
        print(f'<rect x="{pos(b)-7}" y="{y-7}" width="14" height="14" fill="{ORANGE}"/>')
        for v,c in ((a,BLUE),(b,ORANGE)):
            label(pos(v)+(15 if v>0 else -15),y+6,f"{v:+.1f}",17,c,"start" if v>0 else "end",600)
    print("</svg>")


if __name__=="__main__":
    main()
