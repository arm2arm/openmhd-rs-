#include <metal_stdlib>
using namespace metal;
struct Camera {float4 right, up, eye, layout;};
constexpr sampler grid(coord::normalized, address::repeat, filter::linear);
float value(texture3d<float> vol,float3 p) {return vol.sample(grid,p).x;}
float3 glow(float3 c) {return c*smoothstep(.35f,.97f,max(c.r,c.g));}

kernel void volume(texture3d<float> vol [[texture(0)]],
                   texture2d<half, access::write> frame [[texture(1)]],
                   constant Camera &cam [[buffer(0)]],
                   device const float4 *lines [[buffer(1)]],
                   uint2 uv [[thread_position_in_grid]]) {
    float2 s=(float2(uv)+.5f-cam.layout.xy)/cam.layout.z;
    float3 ray=cam.eye.xyz;
    float3 o=.5f+s.x*cam.right.xyz-s.y*cam.up.xyz;
    float3 a=-o/ray,b=(1.f-o)/ray,lo=min(a,b),hi=max(a,b);
    float near=min(hi.x,min(hi.y,hi.z)), far=max(lo.x,max(lo.y,lo.z));
    float3 bg=float3(.012,.024,.048)+float3(.025,.056,.084)*exp(-1.75f*dot(s,s));
    float3 color=0;
    float tau=1;
    float4 l=lines[uv.y*frame.get_width()+uv.x];
    // Front-to-back radiance and extinction at subcell spacing.
    if (near>far) {
        float ds=1.f/224.f;
        const float h=.015625f;
        const float3 dx(h,0,0),dy(0,h,0),dz(0,0,h);
        float3 light=normalize(float3(-.4,-.45,.85));
        for(float t=near-.5f*ds; t>=far-.5f*ds && tau>.01f; t-=ds) {
            if(l.y>0 && l.x>t) {
                color+=tau*l.y*l.z*float3(.36,1.02,1.09);
                tau*=1-l.y;
                l.y=0;
            }
            float3 p=o+t*ray;
            float j=value(vol,p);
            if (j<=11.f) continue;
            float3 normal=float3(value(vol,p+dx)-value(vol,p-dx),
                                 value(vol,p+dy)-value(vol,p-dy),
                                 value(vol,p+dz)-value(vol,p-dz));
            normal=normalize(normal+1e-6f);
            float rim=pow(1-abs(dot(ray,normal)),2.f);
            float lam=max(0.f,dot(light,-normal));
            float hot=smoothstep(12.f,26.f,j);
            float depth=clamp(.85f+t*.47f,.4f,1.15f);
            float3 hue=mix(float3(1,.234,.058),float3(1,.81,.39),hot);
            float alpha=1-exp(-ds*30.f*smoothstep(11.f,20.f,j));
            float3 emission=hue*(.52f+.50f*lam+.48f*rim+.17f*hot)*depth;
            color+=tau*alpha*emission;
            tau*=1-alpha;
        }
    }
    if(l.y>0) {
        color+=tau*l.y*l.z*float3(.36,1.02,1.09);
        tau*=1-l.y;
    }
    frame.write(half4(half3(color+tau*bg),1),uv);
}

constexpr sampler linearPx(coord::pixel,address::clamp_to_edge,filter::linear);
kernel void bloom(texture2d<half> frame [[texture(0)]],
                  device uchar4 *out [[buffer(0)]],
                  uint2 uv [[thread_position_in_grid]]) {
    float2 p=float2(uv)+.5f;
    float3 c=float3(frame.read(uv).xyz);
    float3 g=0;
    for(int k=0;k<28;k++) {
        float a=k*2.399963f,r=1.5f+.045f*k*k;
        g+=glow(float3(frame.sample(linearPx,p+r*float2(cos(a),sin(a))).xyz));
    }
    c+=g*(.28f/28.f);
    c=min(c,.87f)+.13f*(1-exp(-max(c-.87f,0.f)/.13f));
    out[uv.y*frame.get_width()+uv.x]=uchar4(uchar3(saturate(c)*255.f+.5f),255);
}
