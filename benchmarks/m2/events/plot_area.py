"""Render the certified clipped polygons and measured integrated-area brackets."""
import argparse
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import tarfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


def midpoint(pair):
    low, high = map(Fraction, pair)
    if low > high:
        raise ValueError("inverted enclosure")
    return (low+high)/2


def draw(current, original, destination):
    index = json.loads((current/"index.json").read_bytes())
    family = (current/"family.json").read_bytes()
    receipt = json.loads((current/"reduction.json").read_bytes())
    if (hashlib.sha256(family).hexdigest() != receipt["receipt"]["outputs"]["family.json"]["sha256"]
            or not json.loads(family)["passed"] or len(index["cases"]) != 108):
        raise ValueError("family reduction has not closed")
    geometry = (original/"evidence.tar.gz").read_bytes()
    if hashlib.sha256(geometry).hexdigest() != index["original_archive"]:
        raise ValueError("original geometry archive")
    rows = index["cases"]
    case = next(k for k,r in rows.items() if not r["case"]["periodic"] and r["case"]["epsilon_exponent"] == 9
                and r["case"]["centre_shift_1024"] == 0 and r["case"]["permutation"] == [0,1,2])
    with tarfile.open(fileobj=io.BytesIO(geometry),mode="r:gz") as archive:
        cert = json.load(archive.extractfile(case+"/certificate.json"))
    polys = cert["quantile_polygons"]
    fractions = [Fraction(row["fraction_of_event"]) for row in polys]
    if fractions != [Fraction(1,4),Fraction(1,2),Fraction(3,4)]:
        raise ValueError("three registered interior polygons")
    vertices = [[[midpoint(pair) for pair in vertex] for vertex in row["vertices"]] for row in polys]
    origin = [sum(vertex[j] for vertex in vertices[1])/3 for j in range(3)]
    points = np.array([[[float(x-origin[j]) for j,x in enumerate(v)] for v in tri] for tri in vertices])
    span = float(np.max(np.abs(points)))
    base_z = float(np.min(points[:,:,2])) - .46*span
    top_z = float(np.max(points[:,:,2])) + .23*span
    fig = plt.figure(figsize=(10.0,5.1),layout="constrained")
    tiles = fig.add_gridspec(2,3,height_ratios=(1.25,1.0))
    colors = ["#4c839b","#18786e","#4c839b"]
    for i,label in enumerate(("¼","½","¾")):
        ax = fig.add_subplot(tiles[0,i],projection="3d",proj_type="ortho")
        triangle = points[i]
        # A common horizontal reference plane and perpendicular projections
        # make the physical depth visible without rescaling any of the axes.
        edges = np.array([-span,span])
        for t in np.linspace(-span,span,5):
            ax.plot(edges,[t,t],[base_z,base_z],color="#dbe3e6",lw=.7)
            ax.plot([t,t],edges,[base_z,base_z],color="#dbe3e6",lw=.7)
        shadow = triangle.copy()
        shadow[:,2] = base_z
        ax.add_collection3d(Poly3DCollection([shadow],facecolor="#c5d2d5",alpha=.35,edgecolor="none"))
        for x,y,z in triangle:
            ax.plot([x,x],[y,y],[base_z,z],color="#829399",ls=":",lw=.85)
        patch = Poly3DCollection([triangle],facecolor=colors[i],edgecolor="#23434c",alpha=.78,linewidths=1.3)
        ax.add_collection3d(patch)
        ax.scatter(*triangle.T,s=17,color="#173543",depthshade=False)
        for setter in (ax.set_xlim,ax.set_ylim):
            setter(-span*1.05,span*1.05)
        ax.set_zlim(base_z,top_z)
        ax.set_box_aspect((2.1*span,2.1*span,top_z-base_z),zoom=1.12)
        ax.view_init(elev=31,azim=-64)
        ax.set_axis_off()
        ax.set_title(f"{label} of the contact interval",fontsize=10,color="#2a3944",pad=-2)
        if i==0:
            ax.text2D(.5,.01,f"Grid spacing {span/2:.2g} code length",
                      transform=ax.transAxes,ha="center",fontsize=8,color="#52646b")
    ax = fig.add_subplot(tiles[1,:])
    for periodic, label, color, marker in [(False,"Bounded · Δt = 1","#176c72","o"),
                                           (True,"Periodic · Δt = 0.1","#ac4d30","s")]:
        selected = sorted((r["case"]["epsilon_exponent"],r["area_time"]) for r in rows.values()
                          if r["case"]["periodic"] == periodic and r["case"]["centre_shift_1024"] == 0
                          and r["case"]["permutation"] == [0,1,2])
        if [e for e,_ in selected] != [9,16,28]:
            raise ValueError("original depth inventory")
        mid = np.array([float(midpoint(pair)) for _,pair in selected])
        lo, hi = np.array([[float(Fraction(x)) for x in pair] for _,pair in selected]).T
        ax.errorbar([e for e,p in selected],mid,yerr=[mid-lo,hi-mid],color=color,marker=marker,
                    ms=5,linewidth=1.7,capsize=3,label=label)
    ax.set_yscale("log")
    ax.set_xticks([9,16,28],[r"$2^{-9}$",r"$2^{-16}$",r"$2^{-28}$"])
    ax.set(xlabel="Input perturbation ε",ylabel="Integrated face area\n(code area × time)")
    ax.spines[["top","right"]].set_visible(False)
    ax.grid(axis="y",alpha=.25)
    ax.legend(frameon=False,loc="upper right",fontsize=9)
    fig.suptitle("A transient Voronoi face in three dimensions",fontweight="bold",fontsize=16)
    fig.savefig(destination,dpi=180,bbox_inches="tight",facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("areas",type=Path)
    parser.add_argument("geometry",type=Path)
    parser.add_argument("destination",type=Path)
    args = parser.parse_args()
    draw(args.areas,args.geometry,args.destination)
