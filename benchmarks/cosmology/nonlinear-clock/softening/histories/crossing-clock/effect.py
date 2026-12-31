"""Show relative effects on selected pairs and on the complete cube."""
import gzip
import json
from compare import HERE, cases, summarize

INK = "#162f45"
MUTED = "#50657a"
X = "#106c80"
Q = "#913b58"


def text(x,y,value,size=17,colour=INK,weight=400,align="start"):
    print(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
          f'font-weight="{weight}" fill="{colour}">{value}</text>')


def panel(x,title,subtitle,rows,scale,digits):
    text(x,151,title,23,INK,700)
    text(x,178,subtitle,16,MUTED)
    for i in range(5):
        a = x+79*i
        print(f'<path d="M {a} 214 V 466" stroke="#d3dfe8" stroke-width="1"/>')
        text(a,209,f"{i*scale/4:g}%",14,MUTED,400,"middle")
    for j,(name,row) in enumerate(rows):
        y = 247+121*j
        print(f'<rect x="{x}" y="{y-20}" width="319" height="26" fill="#ffffff"/>')
        text(x,y,name,18,INK,700)
        for k,(field,colour) in enumerate((("x_ratio",X),("q_ratio",Q))):
            reduction = 100*(1-row[field])
            width = 316*reduction/scale
            assert 0 < width < 316
            print(f'<rect x="{x}" y="{y+17+33*k}" width="{width:.3f}" height="22" '
                  f'rx="2" fill="{colour}"/>')
            text(x+410,y+35+33*k,f"{reduction:.{digits}f}%",18,colour,700,"end")


def draw(result):
    print('<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="560" '
          'viewBox="0 0 1040 560" font-family="Arial, Helvetica, sans-serif">')
    print('<title>Effect of the combined crossing clock in two 64³ replays</title>')
    print('<desc>Position and momentum differences fall by 31 to 62 percent on selected '
          'close pairs and by less than half a percent over the entire cube.</desc>')
    print('<rect width="1040" height="560" fill="#ffffff"/>')
    text(35,42,"Delaying coarsening helps most at close encounters",28,INK,700)
    text(35,73,"Reduction in RMS difference from the η/64 reference, relative to the ordinary clock",19)
    for x,label,colour in ((35,"Comoving position",X),(258,"Canonical momentum",Q)):
        print(f'<rect x="{x}" y="91" width="18" height="15" rx="2" fill="{colour}"/>')
        text(x+26,105,label,17,colour,600)
    text(1004,105,"Scales differ between panels",16,MUTED,600,"end")
    print('<path d="M 517 130 V 468" stroke="#cad8e2" stroke-width="1.5"/>')
    groups = result["combined"]
    selected = [(f"{g['pairs']} {mode} crossings",g["values"]["both"]) for mode,g in groups.items()]
    epochs = result["epochs"]
    full = [(f"Start at a = {a}",epochs[k]["box"]["both"])
            for k,a in (("s1","0.354"),("s2","0.595"))]
    panel(49,"Selected pairs","Two members per pair, pooled across epochs",selected,80,1)
    panel(569,"All 262,144 particles","Separate comparisons at each epoch",full,0.6,3)
    print('<path d="M 35 482 H 1005" stroke="#cad8e2" stroke-width="1.2"/>')
    text(35,511,"Both directions use one rule. Slowing pairs keep their faster clock for one extra interval.",17)
    text(35,539,"Each replay covers two PM intervals. The registered halo comparison remains at 23 of 24.",16,MUTED)
    print("</svg>")


if __name__=="__main__":
    records,selection = cases()
    data = json.loads(gzip.decompress((HERE/"endpoints.json.gz").read_bytes()))
    draw(summarize(data,records,selection))
