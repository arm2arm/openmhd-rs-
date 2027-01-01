#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <simd/simd.h>
#include <algorithm>
#include <cstdio>
#include <vector>
#include <cmath>
using namespace simd;
template<class T> inline T blend(T a,T b,float w){return a+(b-a)*w;}
constexpr int N=64,M=N*N*N,W=3840,H=2160;
static id<MTLDevice> gpu;
static id<MTLCommandQueue> queue;
static id<MTLComputePipelineState> volume,bloom;
static id<MTLBuffer> lines,output;
static id<MTLTexture> vol,frame;
static float4 field[M],screen[4];
static float strength[M];
static float4 jumps[64*2*144*2];
static int used;
extern "C" int segment_count(){return used/2;}
extern "C" float *current_grid(){return strength;}
extern "C" float4 *segments(){return jumps;}
static float4 *pixels;
inline float3 at(int i,int j,int k) {return field[(i&63)+64*(j&63)+4096*(k&63)].xyz;}
inline float3 direction(float3 p){
    float3 f=p*64-.5f; int3 q=__builtin_convertvector(floor(f),int3); f-=floor(f);
    int i=q.x,j=q.y,k=q.z;
    auto layer=[=](int z){
        return blend(blend(at(i,j,z),at(i+1,j,z),f.x),blend(at(i,j+1,z),at(i+1,j+1,z),f.x),f.y);
    };
    float3 v=blend(layer(k),layer(k+1),f.z);
    return v/std::max(length(v),1e-8f);
}
inline float3 proj(float3 p){
    float3 d=p-.5f;
    return {screen[3].x+screen[3].z*dot(d,screen[0].xyz),screen[3].y-screen[3].z*dot(d,screen[1].xyz),dot(d,screen[2].xyz)};
}
void stroke(float3 a,float3 b,float r,float opacity){
    float2 v=b.xy-a.xy;
    float inv=1.f/std::max(dot(v,v),.0001f);
    int xmin=std::max(0,int(std::min(a.x,b.x)-r-1)),xmax=std::min(W-1,int(std::max(a.x,b.x)+r+1));
    int ymin=std::max(0,int(std::min(a.y,b.y)-r-1)),ymax=std::min(H-1,int(std::max(a.y,b.y)+r+1));
    for(int y=ymin;y<=ymax;++y) for(int x=xmin;x<=xmax;++x){
        float2 w=float2{float(x)+.5f,float(y)+.5f}-a.xy;
        float t=std::clamp(dot(w,v)*inv,0.f,1.f);
        float dist=length(w-v*t);
        float f=opacity*std::clamp(r+.5f-dist,0.f,1.f);
        if(f<=0)continue;
        float z=a.z+t*(b.z-a.z);
        float4& l=pixels[y*W+x];
        if(l.y==0|| (std::abs(z-l.x)<.009f ? f>l.y : z>l.x && f>.25f))
            l=float4{z,f,(.81f+.45f*z)*(1.12f-.30f*dist/r),0};
    }
}
float radical(int n,int base){
    float p=1.f,x=0;
    for(;n;n/=base){p/=base;x+=(n%base)*p;}
    return x;
}
void trace(float3 seed,int sign){
    float3 p=seed;
    constexpr int steps=144;
    for(int i=0;i<steps;i++){
        float h=sign*.003f;
        float3 q;
        // Resolve high curvature at weak fields. Stop at an unresolved null.
        for(;;h*=.5f){
            float3 a=direction(p),b=direction(p+h*.5f*a),c=direction(p+h*.5f*b),d=direction(p+h*c);
            q=p+(h/6.f)*(a+2.f*b+2.f*c+d);
            float3 tangent=direction(.5f*(p+q));
            if(dot(q-p,tangent)*sign>.99f*std::abs(h) && dot(a,d)>.9f) break;
            if(std::abs(h)<.00005f)return;
        }
        jumps[used++]={p.x,p.y,p.z,float(sign)};
        jumps[used++]={q.x,q.y,q.z,float(i)};
        // Split at each coordinate crossing before mapping to the unit cube.
        float3 start=floor(p),end=floor(q),v=q-p;
        float cuts[5]={0,1};
        int nc=2;
        for(int j=0;j<3;j++) if(start[j]!=end[j])
            cuts[nc++]=(std::max(start[j],end[j])-p[j])/v[j];
        std::sort(cuts,cuts+nc);
        for(int pass=1;pass<nc;pass++){
            float lo=cuts[pass-1],hi=cuts[pass];
            float3 base=floor(p+v*((lo+hi)*.5f)),u=p-base;
            if(hi<=lo)continue;
            float3 aa=proj(u+v*lo),bb=proj(u+v*hi);
            assert(length(bb.xy-aa.xy)<=screen[3].z*.00301f);
            float fade=std::min(1.f,(steps-i)/45.f);
            stroke(aa,bb,2.7f,fade);
            if(sign==1 && i==28 && lo==0 && hi==1 && length(bb.xy-aa.xy)>2.1f){
                float2 unit=normalize(bb.xy-aa.xy);
                float2 ortho={-unit.y,unit.x};
                for(int s:{-1,1}){
                    float3 tail=bb;
                    tail.xy+=-17.f*unit+(s*8.f)*ortho;
                    stroke(tail,bb,2.6f,1);
                }
            }
        }
        p=q;
    }
}
extern "C" void setup(){ @autoreleasepool {
    gpu=MTLCreateSystemDefaultDevice();
    queue=[gpu newCommandQueue];
    NSError *err=nil;
    NSString *code=[NSString stringWithContentsOfFile:@"scripts/films/orszag_tang_vortex/sheets.metal" encoding:NSUTF8StringEncoding error:&err];
    auto lib=[gpu newLibraryWithSource:code options:nil error:&err];
    if(!lib){NSLog(@"%@",err);abort();}
    volume=[gpu newComputePipelineStateWithFunction:[lib newFunctionWithName:@"volume"] error:&err];
    bloom=[gpu newComputePipelineStateWithFunction:[lib newFunctionWithName:@"bloom"] error:&err];
    if(!volume||!bloom){NSLog(@"%@",err);abort();}
    lines=[gpu newBufferWithLength:W*H*16 options:MTLResourceStorageModeShared];
    output=[gpu newBufferWithLength:W*H*4 options:MTLResourceStorageModeShared];
    pixels=(float4*)lines.contents;
    auto td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float width:W height:H mipmapped:NO];
    td.usage=MTLTextureUsageShaderRead|MTLTextureUsageShaderWrite;
    td.storageMode=MTLStorageModePrivate;
    frame=[gpu newTextureWithDescriptor:td];
    td.textureType=MTLTextureType3D;td.width=td.height=td.depth=N;
    td.pixelFormat=MTLPixelFormatR32Float;td.storageMode=MTLStorageModeShared;
    vol=[gpu newTextureWithDescriptor:td];
}}
extern "C" void *render(float4* A,float4* B,float f,float4* camera){ @autoreleasepool {
    memcpy(screen,camera,sizeof(screen));
    if(f==0 || f==1)memcpy(field,f==0?A:B,sizeof(field));
    else for(int i=0;i<M;i++)field[i]=blend(A[i],B[i],f);
    for(int m=0;m<M;m++){
        int x=m%64,y=m/64%64,z=m/4096;
        float3 dx=at(x+1,y,z)-at(x-1,y,z),dy=at(x,y+1,z)-at(x,y-1,z),dz=at(x,y,z+1)-at(x,y,z-1);
        strength[m]=32*length(float3{dy.z-dz.y,dz.x-dx.z,dx.y-dy.x});
    }
    [vol replaceRegion:MTLRegionMake3D(0,0,0,N,N,N) mipmapLevel:0 slice:0 withBytes:strength bytesPerRow:N*4 bytesPerImage:N*N*4];
    memset(pixels,0,W*H*16);
    used=0;
    for(int n=1;n<=56;n++){
        float3 seed={radical(n,2),radical(n,3),radical(n,5)};
        for(int sign:{1,-1}) trace(seed,sign);
    }
    auto cmd=[queue commandBuffer];
    auto e=[cmd computeCommandEncoder];
    [e setComputePipelineState:volume];
    [e setTexture:vol atIndex:0];[e setTexture:frame atIndex:1];
    [e setBytes:screen length:sizeof(screen) atIndex:0];[e setBuffer:lines offset:0 atIndex:1];
    [e dispatchThreads:MTLSizeMake(W,H,1) threadsPerThreadgroup:MTLSizeMake(16,8,1)];
    [e endEncoding];
    e=[cmd computeCommandEncoder];[e setComputePipelineState:bloom];
    [e setTexture:frame atIndex:0];[e setBuffer:output offset:0 atIndex:0];
    [e dispatchThreads:MTLSizeMake(W,H,1) threadsPerThreadgroup:MTLSizeMake(16,8,1)];
    [e endEncoding];[cmd commit];[cmd waitUntilCompleted];
    if(cmd.error){NSLog(@"%@",cmd.error);abort();}
    return output.contents;
}}
