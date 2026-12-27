/* Serial equal-luminosity Monte Carlo on an isolated 3D Voronoi mesh.
 * Binary scene and result layouts are paired with prepare.py and reduce.py.
 * All accumulators are in packet units unless indicated. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { IR = 256, NT = 4096, WIDTH = 120, BLOCKS = 12, CHANNELS = 6 };
static const double pi = 3.141592653589793, solar_erg_s = 3.828e33;
static const double solar_g = 1.3271244e20 / 6.67430e-11 * 1e3;
typedef struct { double x, y, z; } Vec;
typedef struct { Vec r; double column_per_kpc, mass_msun; } Site;
typedef struct { Vec d; double half_d2; int next; } Face;
typedef struct { Vec r; double column[2]; } Star;
typedef struct { double k, albedo, g, band[3]; } Opacity;
typedef struct { Vec r; int cell; } Ray;
typedef struct { int star, spectrum; } Link;
typedef struct { int hi; double f; } Index;
static const Vec eyes[2] = {{0,0,1},{0,-1,0}};
static Site *site;
static Vec lower, upper; /* padded bounds over every dusty cell vertex */
static Face *faces;
static int *offset, cells;
static Opacity dust[IR];
static double nu[IR], dnu[IR], emitted[NT+1][IR], temp[NT+1];
static double *absorptions, *primary;
static double maps[2][WIDTH*WIDTH][CHANNELS], batches[BLOCKS][18];
static double ir_escape[IR], ir_emissions[IR];
static double packet;  /* solar luminosities per packet */
static uint64_t state;

static void check(int ok, const char *why) {
    if (!ok) { fprintf(stderr, "%s\n", why); exit(1); }
}
static void *alloc(size_t n, size_t size) {
    void *p = calloc(n, size);
    check(p != NULL, "allocation failed");
    return p;
}
#ifndef CHECKS
static void *read_array(FILE *f, size_t n, size_t size) {
    void *p = alloc(n, size);
    check(fread(p, size, n, f) == n, "short input");
    return p;
}
static void write_array(FILE *f, const void *p, size_t bytes) {
    check(fwrite(p, 1, bytes, f) == bytes, "short output");
}
#endif

/* SplitMix64. Open interval even at the last representable midpoint. */
static double uniform(void) {
    uint64_t a = (state += UINT64_C(0x9e3779b97f4a7c15));
    a = (a ^ (a >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    a = (a ^ (a >> 27)) * UINT64_C(0x94d049bb133111eb);
    return ((double)((a ^ (a >> 31)) >> 12) + .5) * 0x1p-52;
}
#ifndef CHECKS
static int sample(const double *cdf, int n) {
    int lo = 0, hi = n-1;
    double u = uniform() * cdf[hi];
    while (lo < hi) {
        int mid = (lo+hi)/2;
        if (cdf[mid] > u) hi = mid;
        else lo = mid+1;
    }
    return lo;
}
#endif
static double dot(Vec a, Vec b) { return a.x*b.x + a.y*b.y + a.z*b.z; }
static Vec sub(Vec a, Vec b) { return (Vec){a.x-b.x,a.y-b.y,a.z-b.z}; }
static Vec plus(Vec a, double s, Vec b) {
    return (Vec){a.x+s*b.x, a.y+s*b.y, a.z+s*b.z};
}
static Vec cross(Vec a, Vec b) {
    return (Vec){a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x};
}
static Vec unit(Vec a) { return plus((Vec){0}, 1./sqrt(dot(a,a)), a); }

/* Henyey-Greenstein density relative to uniform solid angle. */
static double phase(double g, double mu) {
    double d = 1 + g*g - 2*g*mu;
    return (1-g*g)/(d*sqrt(d));
}
static Vec direction(Vec axis, double g) {
    double u = uniform(), az = 2*pi*uniform();
    double mu = 2*u-1;
    if (fabs(g) > 1e-8) {
        double q = (1-g*g)/(1-g+2*g*u);
        mu = fmax(-1.,fmin(1.,(1+g*g-q*q)/(2*g)));
    }
    Vec ref = fabs(axis.z)<.9 ? eyes[0] : eyes[1];
    Vec a = unit(cross(ref,axis)), b = cross(axis,a);
    double s = sqrt(1-mu*mu);
    return unit(plus(plus(plus((Vec){0},mu,axis),s*cos(az),a),s*sin(az),b));
}

/* Beyond this slab intersection the ray cannot traverse any dust. Avoid
 * constructing enormous spurious chords out in the unbounded vacuum. */
static int slab(double r, double v, double a, double b, double *lo, double *hi) {
    if (v==0.) return a<=r && r<=b;
    double x=(a-r)/v, y=(b-r)/v;
    *lo=fmax(*lo,fmin(x,y));
    *hi=fmin(*hi,fmax(x,y));
    return *lo<*hi;
}

/* First forward intersection with each site's bisector planes. A finite
 * target stops at an interaction. Infinity integrates the full column. */
static int trace(Ray *ray, Vec v, double target, double *column) {
    double sum=0., lo=0., hi=INFINITY;
    *column=0.;
    if (!slab(ray->r.x,v.x,lower.x,upper.x,&lo,&hi) ||
        !slab(ray->r.y,v.y,lower.y,upper.y,&lo,&hi) ||
        !slab(ray->r.z,v.z,lower.z,upper.z,&lo,&hi)) return 0;
    for (int step=0; step<=cells; ++step) {
        int i = ray->cell, next = -1;
        double ds = INFINITY;
        Vec rel = sub(ray->r,site[i].r);
        for (int j=offset[i]; j<offset[i+1]; ++j) {
            Face h = faces[j];
            double den = dot(v,h.d);
            if (den <= 0.) continue;
            double t = (h.half_d2-dot(rel,h.d))/den;
            if (t < ds) { ds = t; next = h.next; }
        }
        double rho = site[i].column_per_kpc;
        if (next < 0 || ds >= hi) {
            check(rho==0., "dust outside scene bounds");
            *column = sum;
            return 0;
        }
        if (ds < -1e-8)
            fprintf(stderr,"chord %.12g from %d to %d at %.12g %.12g %.12g along %.12g %.12g %.12g\n",
                    ds,i,next,ray->r.x,ray->r.y,ray->r.z,v.x,v.y,v.z);
        check(ds >= -1e-8, "negative Voronoi chord");
        ds = fmax(0.,ds);
        if (rho>0. && target < sum+ds*rho) {
            ray->r = plus(ray->r,(target-sum)/rho,v);
            *column = target;
            return 1;
        }
        sum += ds*rho;
        hi -= ds;
        ray->r = plus(ray->r,ds,v);
        ray->cell = next;
    }
    check(0,"Voronoi walk did not terminate");
    return 0;
}
static double foreground(Ray ray, int eye) {
    double column;
    trace(&ray,eyes[eye],INFINITY,&column);
    return column;
}

static void geometry(const int *other) {
    faces = alloc(offset[cells],sizeof(Face));
    for (int i=0; i<cells; ++i) {
        check(offset[i]<offset[i+1], "empty adjacency list");
        for (int j=offset[i]; j<offset[i+1]; ++j) {
            int k = other[j];
            check(k>=0 && k<cells && i!=k, "invalid neighbour");
            Vec d = sub(site[k].r,site[i].r);
            faces[j] = (Face){d,.5*dot(d,d),k};
        }
    }
}

/* LTE emitted power per gram of dust (erg/s/g), cumulative in bin order.
 * Linear mixing of the two bracketing spectra gives exactly the target
 * integrated power, including the first increment out of a cold cell. */
static void equilibrium(void) {
    const double h=6.62607015e-27, k=1.380649e-16, c=2.99792458e10;
    for (int i=1; i<=NT; ++i) {
        temp[i] = exp(log(1500.)*(i-1)/(NT-1));
        double sum=0;
        for (int j=0; j<IR; ++j) {
            double b = 2*h*nu[j]*nu[j]*nu[j]/(c*c)/expm1(h*nu[j]/(k*temp[i]));
            sum += 4*pi*dust[j].k*(1-dust[j].albedo)*b*dnu[j];
            emitted[i][j] = sum;
        }
        check(sum>emitted[i-1][IR-1], "invalid Planck table");
    }
}
static Index level(double power) {
    int lo=1, hi=NT;
    while (lo<hi) {
        int mid=(lo+hi)/2;
        if (emitted[mid][IR-1]<power) lo=mid+1;
        else hi=mid;
    }
    double a=emitted[lo-1][IR-1], b=emitted[lo][IR-1];
    check(power<=b && power>=0., "dust power outside temperature grid");
    return (Index){lo,(power-a)/(b-a)};
}
static double mix(Index p, int j) {
    double a=emitted[p.hi-1][j];
    return a + p.f*(emitted[p.hi][j]-a);
}
static int reemit(int cell) {
    double step=packet*solar_erg_s/(solar_g*site[cell].mass_msun);
    Index old=level(step*absorptions[cell]);
    Index now=level(step*(++absorptions[cell]));
    double u = step*uniform();
    int lo=0, hi=IR-1;
    while (lo<hi) {
        int mid=(lo+hi)/2;
        if (mix(now,mid)-mix(old,mid)>u) hi=mid;
        else lo=mid+1;
    }
    ir_emissions[lo]++;
    return lo;
}

/* Channel order: scattered F555W, F438W, F336W, then direct, scattered
 * and thermal bolometric power. Maps are finite apertures. The factor
 * 4 pi in the observer equivalent cancels the 1/(4 pi) phase normalization. */
static void peel(Ray r, Vec v, const Opacity *op, int channel, double *batch) {
    for (int eye=0; eye<2; ++eye) {
        int height = eye ? WIDTH/3 : WIDTH;
        int x=(int)floor(WIDTH*(.5+r.r.x/30.));
        int y=(int)floor(.5*height-(eye ? r.r.z : r.r.y)*(WIDTH/30.));
        if (x<0 || x>=WIDTH || y<0 || y>=height) continue;
        double *p = maps[eye][y*WIDTH+x];
        double w = exp(-op->k*foreground(r,eye));
        if (channel==4 || (channel==5 && dot(v,v)>0.))
            w *= phase(op->g,dot(v,eyes[eye]));
        p[channel] += w;
        if (channel==4) {
            for (int b=0; b<3; ++b) {
                double value=w*op->band[b];
                p[b] += value;
                batch[6+eye*6+b] += value;
            }
        }
        batch[6+eye*6+channel] += w;
    }
}

/* Analog histories. Each packet escapes exactly once. A stellar absorption
 * changes its class permanently to thermal, even after later scattering. */
static void history(Ray r, Vec v, const Opacity *op, double *batch) {
    int thermal=-1, scattered=0;
    for (int event=0; event<10000; ++event) {
        double column;
        if (!trace(&r,v,-log(uniform())/op->k,&column)) {
            if (thermal>=0) { ir_escape[thermal]++; batch[2]++; }
            else batch[scattered]++;
            return;
        }
        if (uniform()<op->albedo) {
            batch[thermal<0 ? 3 : 4]++;
            peel(r,v,op,thermal<0 ? 4 : 5,batch);
            v=direction(v,op->g);
            scattered=1;
        } else {
            if (thermal<0) primary[r.cell]++;
            else batch[5]++;
            thermal=reemit(r.cell);
            op=&dust[thermal];
            peel(r,(Vec){0},op,5,batch);
            v=direction(eyes[0],0.);
        }
    }
    check(0,"interaction limit exceeded");
}

#ifndef CHECKS
int main(int argc, char **argv) {
    check(argc==5,"usage: transport scene.bin output.bin packets seed");
    int n=atoi(argv[3]);
    check(n>=BLOCKS && n%BLOCKS==0,"packet count must be a multiple of 12");
    state=strtoull(argv[4],NULL,10);
    FILE *f=fopen(argv[1],"rb");
    check(f!=NULL,"missing scene");
    int h[7];
    check(fread(h,sizeof h,1,f)==1 && h[0]==314160 && h[1]==IR,"scene version");
    check(fread(&lower,sizeof lower,1,f)==1 && fread(&upper,sizeof upper,1,f)==1,"bounds");
    cells=h[2];
    int stars=h[3], spectra=h[4], waves=h[5], links=h[6];
    check(cells>0 && stars>0 && spectra>0 && waves>0 && links>0,"empty scene");
    site=read_array(f,cells,sizeof(Site));
    offset=read_array(f,cells+1,sizeof(int));
    int *other=read_array(f,offset[cells],sizeof(int));
    geometry(other);
    Star *source=read_array(f,stars,sizeof(Star));
    int *start=read_array(f,stars,sizeof(int));
    Link *link=read_array(f,links,sizeof(Link));
    double *cdf=read_array(f,links,sizeof(double));
    double *sed=read_array(f,(size_t)waves*spectra,sizeof(double));
    Opacity *optical=read_array(f,waves,sizeof(Opacity));
    check(fread(dust,sizeof dust,1,f)==1 && fread(nu,sizeof nu,1,f)==1 &&
          fread(dnu,sizeof dnu,1,f)==1 && fgetc(f)==EOF,"scene layout");
    fclose(f);
    equilibrium();
    packet=cdf[links-1]/n;
    absorptions=alloc(cells,sizeof(double));
    primary=alloc(cells,sizeof(double));
    double worst=0.;
    for (int s=0; s<stars; ++s) {
        check(start[s]>=0 && start[s]<cells,"invalid source site");
        Ray r={source[s].r,start[s]};
        for (int eye=0; eye<2; ++eye)
            worst=fmax(worst,fabs(foreground(r,eye)-source[s].column[eye]));
    }
    printf("worst column error %.12g g/cm²\n",worst);
    fflush(stdout);
    check(worst<1e-12,"reference star columns do not match");
    for (int i=0; i<n; ++i) {
        double *batch=batches[i/(n/BLOCKS)];
        Link l=link[sample(cdf,links)];
        check(l.star>=0 && l.star<stars && l.spectrum>=0 && l.spectrum<spectra,"source link");
        int j=sample(sed+(size_t)l.spectrum*waves,waves);
        Ray r={source[l.star].r,start[l.star]};
        peel(r,(Vec){0},&optical[j],3,batch);
        history(r,direction(eyes[0],0.),&optical[j],batch);
    }
    f=fopen(argv[2],"wb");
    check(f!=NULL,"cannot write results");
    write_array(f,&worst,sizeof(double));
    write_array(f,&packet,sizeof(double));
    write_array(f,batches,sizeof batches);
    write_array(f,primary,cells*sizeof(double));
    write_array(f,absorptions,cells*sizeof(double));
    write_array(f,ir_emissions,sizeof ir_emissions);
    write_array(f,ir_escape,sizeof ir_escape);
    write_array(f,maps,sizeof maps);
    check(fclose(f)==0,"close failed");
    printf("escaped %d packets\n",n);
    return 0;
}
#endif
