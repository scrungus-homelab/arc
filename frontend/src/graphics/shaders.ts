// Atlas indices are shared with the Canvas path.
export const alphabet = ' .:-|/\\+*o#@'

export const branches = `#version 300 es
layout(location=0) in vec3 start;
layout(location=1) in vec3 finish;
layout(location=2) in vec2 attributes;
uniform vec4 rightAxis, upAxis, depthAxis;
uniform vec2 grid, cell;
flat out vec3 a,b;
flat out vec2 style;
vec3 project(vec3 v){
 vec4 h=vec4(v,1.);
 return vec3(dot(rightAxis,h)/cell.x,dot(upAxis,h)/cell.y,dot(depthAxis,h));
}
void main(){
 a=project(start);
 b=project(finish);
 style=attributes;
 vec2 delta=b.xy-a.xy;
 vec2 tangent=length(delta)<.001?vec2(1,0):normalize(delta);
 vec2 normal=vec2(-tangent.y,tangent.x);
 vec2 corner=vec2(gl_VertexID&1,gl_VertexID>>1);
 vec2 v=mix(a.xy,b.xy,corner.x)+(attributes.x+1.)*mat2(tangent,normal)*(corner*2.-1.);
 gl_Position=vec4(v/grid*2.-1.,0,1);
}`

export const coverage = `#version 300 es
precision highp float;
flat in vec3 a,b;
flat in vec2 style;
out vec4 record;
void main(){
 vec2 line=b.xy-a.xy;
 float t=clamp(dot(gl_FragCoord.xy-a.xy,line)/max(.00001,dot(line,line)),0.,1.);
 vec3 center=mix(a,b,t);
 float d=distance(center.xy,gl_FragCoord.xy);
 float z=center.z;
 float radius=style.x*(.72+.6*z);
 float weight=1.-smoothstep(radius-.45,radius+.78,d);
 if(weight<.045) discard;
 bool node=style.y>0.;
 bool core=node && all(equal(floor(a.xy),floor(gl_FragCoord.xy)));
 bool hot=style.y==3.;
 float slope=abs(line.y)/max(.0001,abs(line.x));
 float symbol=slope<.32?3.:slope>1.65?4.:line.x*line.y>0.?5.:6.;
 float light=.19+.94*z;
 if(node){
   light*=1.3;
   symbol=d<radius*.42?8.:d<radius*.72?7.:2.;
 }else if(weight<.6) symbol=weight<.32?1.:2.;
 if(core)symbol=8.+style.y;
 float intensity=core?(hot?1.:.29+.79*z):light*weight;
 // Resolve overlaps once per cell. Keep all markers in front of filaments.
 gl_FragDepth=core?.9+.02*style.y+.02*z:.36*z+.38*weight+(node?.12:0.);
 record=vec4(symbol/255.,intensity,hot?1.:0.,1.);
}`

export const screen = `#version 300 es
void main(){
 gl_Position=vec4(vec2(gl_VertexID&1,gl_VertexID>>1)*4.-1.,0,1);
}`

export const composite = `#version 300 es
precision highp float;
uniform highp sampler2D cells,atlas;
uniform vec2 cell;
out vec4 result;
void main(){
 vec2 p=gl_FragCoord.xy/cell;
 vec3 info=texelFetch(cells,ivec2(p),0).rgb;
 vec3 bg=vec3(9,10,11)/255.;
 vec3 ink=mix(vec3(1.,.976,.91),vec3(1.,.4,.07),info.b);
 vec2 uv=fract(p);
 uv.y=1.-uv.y;
 uv.x=(uv.x+round(info.r*255.))/${alphabet.length}.;
 float alpha=textureLod(atlas,uv,0.).a;
 result=vec4(mix(bg,ink,alpha*info.g),1.);
}`
