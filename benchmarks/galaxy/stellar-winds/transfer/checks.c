/* Independent analytic fixtures for transport.c. One scenario per workflow. */
#define CHECKS
#include "transport.c"

static void cube(void) {
    /* Origin owns [-1,1]^3. All other sites are vacuum. After first
     * outward crossing an escaping ray cannot return to this convex cube. */
    static Site test[7];
    static int ind[]={0,6,7,8,9,10,11,12}, other[]={1,2,3,4,5,6,0,0,0,0,0,0};
    site=test; cells=7; offset=ind;
    lower=(Vec){-1.1,-1.1,-1.1};
    upper=(Vec){1.1,1.1,1.1};
    site[0].mass_msun=1.;
    site[0].column_per_kpc=1.;
    site[1].r.x=site[3].r.y=site[5].r.z=2.;
    site[2].r.x=site[4].r.y=site[6].r.z=-2.;
    geometry(other);
    absorptions=alloc(cells,sizeof(double));
    primary=alloc(cells,sizeof(double));
    state=7093;
}
static void near(double got, double expected, double tolerance, const char *label) {
    printf("%s %.12g expected %.12g tolerance %.6g\n",label,got,expected,tolerance);
    check(fabs(got-expected)<=tolerance,label);
}
int main(int argc, char **argv) {
    check(argc==2,"specify fixture");
    cube();
    const int n=200000;
    Ray r={{0},0};
    Opacity op={.7,0.,0.,{1.,0.,0.}};
    double *b=batches[0];
    if (!strcmp(argv[1],"clear")) {
        site[0].column_per_kpc=0.;
        for (int i=0; i<n; ++i) {
            peel(r,(Vec){0},&op,3,b);
            history(r,direction(eyes[0],0.),&op,b);
        }
        near(b[0],n,0.,"direct");
        near(b[1]+b[2],0.,0.,"processed");
        near(b[9]+b[15],2.*n,0.,"two eyes");
    } else if (!strcmp(argv[1],"absorb")) {
        Ray p={{.1,.4,-.7},0};
        near(foreground(p,0),1.7,1e-14,"+z");
        near(foreground(p,1),1.4,1e-14,"-y");
        double col;
        trace(&p,unit((Vec){1.,2.,3.}),INFINITY,&col);
        near(col,.3*sqrt(14.),1e-14,"oblique");
        near(foreground((Ray){{0.,0.,2.},5},0),0.,0.,"outside receding");
        near(foreground((Ray){{0.,0.,-2.},6},0),2.,1e-14,"outside entering");
        peel(r,(Vec){0},&op,3,b);
        near(b[9],exp(-.7),1e-14,"direct attenuation");
        int hits=0;
        for (int i=0; i<n; ++i) {
            p=r;
            hits+=trace(&p,eyes[0],-log(uniform())/op.k,&col);
        }
        near((double)hits/n,1.-exp(-.7),.006,"absorbed fraction");
    } else if (!strcmp(argv[1],"scatter")) {
        op.g=.6;
        op.albedo=1.;
        double mu=0., norm=0., first=0.;
        for (int i=0; i<n; ++i) {
            Vec v=direction(eyes[1],op.g);
            mu+=dot(v,eyes[1]);
            norm+=phase(op.g,2*(i+.5)/n-1);
            /* First scattering into the original pencil beam. The
             * two attenuation factors always multiply to exp(-tau). */
            Ray p=r;
            double col, beam[18]={0};
            if (trace(&p,eyes[0],-log(uniform())/op.k,&col)) {
                peel(p,eyes[0],&op,4,beam);
                first+=beam[6];
            }
            history(r,direction(eyes[0],0.),&op,b);
        }
        near(mu/n,.6,.006,"HG mean");
        near(norm/n,1.,1e-8,"HG integral");
        near(first/n,.7*exp(-.7)*10.,.05,"forward peel");
        near(b[0]+b[1],n,0.,"elastic escape");
        near(b[2],0.,0.,"no thermal photons");
        near(b[6]/n,b[12]/n,.025,"cubic symmetry");
        check(b[3]>b[1],"no multiple scattering");
    } else if (!strcmp(argv[1],"thermal")) {
        /* Nearly transparent grey IR. Compare the temperature and
         * integrated emitted power to Stefan-Boltzmann, independently
         * check sampling of the telescope sum of spectral increments. */
        const double kappa=1e-10, t=25., sigma=5.670374419e-5;
        for (int j=0; j<IR; ++j) {
            double a=2.99792458e14/pow(1e4,(double)j/IR);
            double z=2.99792458e14/pow(1e4,(double)(j+1)/IR);
            dust[j].k=kappa;
            nu[j]=sqrt(a*z); dnu[j]=a-z;
        }
        equilibrium();
        double power=4*kappa*sigma*pow(t,4);
        packet=power*solar_g/(solar_erg_s*n*(1-exp(-op.k)));
        for (int i=0; i<n; ++i) history(r,eyes[0],&op,b);
        near(b[2]/n,1-exp(-op.k),.006,"thermal escape");
        near(primary[0],b[2],0.,"IR balance");
        double actual=absorptions[0]*packet*solar_erg_s/solar_g;
        Index p=level(actual);
        double recovered=temp[p.hi-1]+p.f*(temp[p.hi]-temp[p.hi-1]);
        near(recovered,pow(actual/(4*sigma*kappa),.25),.003,"grey equilibrium K");
        double sum=0.,worst=0.;
        for (int j=0; j<IR; ++j) {
            sum+=ir_emissions[j];
            worst=fmax(worst,fabs(sum/absorptions[0]-mix(p,j)/actual));
        }
        near(worst,0.,.01,"emission CDF discrepancy");
        near(sum,absorptions[0],0.,"packet conservation");
    } else check(0,"unknown scenario");
    return 0;
}
