import { atlas, type Painter } from './gpu'

// Each invocation paints one shaft segment or joint into the character grid.
// The high 16 bits arbitrate visibility so the result is independent of thread order.
const compute = `
struct View { right:vec4f, up:vec4f, depth:vec4f, grid:vec4f, size:vec4f }
struct Segment { origin:vec3f, endX:f32, endYZ:vec2f, radius:f32, marker:f32 }
@group(0) @binding(0) var<uniform> view:View;
@group(0) @binding(1) var<storage,read> segments:array<Segment>;
@group(0) @binding(2) var<storage,read_write> cells:array<atomic<u32>>;

fn project(v:vec3f)->vec3f{
 let p=vec4f(v,1);
 return vec3f(dot(view.right,p)/view.grid.z,dot(view.up,p)/view.grid.w,dot(view.depth,p));
}

@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) gid:vec3u){
 if(gid.x>=u32(view.size.z)){return;}
 let s=segments[gid.x];
 let a=project(s.origin);
 let b=project(vec3f(s.endX,s.endYZ));
 let line=b.xy-a.xy;
 let len2=max(dot(line,line),.00001);
 let margin=s.radius*1.4+1.;
 let lo=max(vec2i(floor(min(a.xy,b.xy)-margin)),vec2i(0));
 let hi=min(vec2i(ceil(max(a.xy,b.xy)+margin)),vec2i(view.grid.xy));
 let hot=s.marker==3.;
 let slope=abs(line.y)/max(.0001,abs(line.x));
 let stroke=select(select(select(6u,5u,line.x*line.y>0.),4u,slope>1.65),3u,slope<.32);
 // Clip each scanline to a conservative capsule span, including at steep zoom.
 for(var y=lo.y;y<hi.y;y++){
   let fy=f32(y)+.5;
   let t0=clamp((fy-a.y)/select(line.y,1.,line.y==0.),0.,1.);
   let mid=a.x+t0*line.x;
   let extent=margin*(1.+abs(line.x)/max(.00001,abs(line.y)));
   let left=max(lo.x,i32(floor(mid-extent)));
   let right=min(hi.x,i32(ceil(mid+extent)));
   for(var x=left;x<right;x++){
     let p=vec2f(f32(x)+.5,fy);
     let t=clamp(dot(p-a.xy,line)/len2,0.,1.);
     let center=mix(a,b,t);
     let delta=p-center.xy;
     let z=clamp(center.z,0.,1.);
     let radius=s.radius*(.66+.72*z);
     let weight=1.-smoothstep(radius-.45,radius+.85,length(delta));
     let core=s.marker>0. && all(floor(p)==floor(a.xy));
     if(weight<.055 && !core){continue;}
     let normal=delta/max(radius,.45);
     let crown=sqrt(max(0.,1.-dot(normal,normal)));
     let diffuse=max(0.,dot(vec3f(normal,crown),vec3f(-.48,.62,.62)));
     let light=(.26+.82*z)*(.46+.62*diffuse+.27*pow(diffuse,6.));
     var code=stroke;
     var shade=light*sqrt(weight);
     var order=.08+.55*z+.14*crown+.09*weight;
     if(core){
       code=8u+u32(s.marker);
       shade=select(.48+.65*z,1.,hot);
       order=.9+.02*s.marker+.02*z;
     }else if(weight<.58){
       code=select(1u,2u,weight>=.27);
     }else if(s.marker>0. || radius>1.){
       let value=light*weight;
       code=2u;
       if(value>.38){code=14u;}
       if(value>.46){code=7u;}
       if(value>.57){code=8u;}
       if(value>.68){code=17u;}
       if(value>.81){code=15u;}
       if(value>.96){code=16u;}
     }
     let packed=(u32(order*65535.)<<16u)|(u32(min(1.,shade)*255.)<<8u)|select(0u,128u,hot)|code;
     atomicMax(&cells[u32(y)*u32(view.grid.x)+u32(x)],packed);
   }
 }
}`

const composite = `
struct View { right:vec4f, up:vec4f, depth:vec4f, grid:vec4f, size:vec4f }
@group(0) @binding(0) var<uniform> view:View;
@group(0) @binding(1) var<storage,read> cells:array<u32>;
@group(0) @binding(2) var atlas:texture_2d<f32>;
@vertex fn vertex(@builtin(vertex_index) i:u32)->@builtin(position) vec4f{
 return vec4f(vec2f(f32(i&1u),f32(i>>1u))*4.-1.,0.,1.);
}
@fragment fn fragment(@builtin(position) p:vec4f)->@location(0) vec4f{
 let pixel=vec2u(vec2f(p.x,view.size.y-p.y));
 let cell=vec2u(view.grid.zw);
 let index=pixel/cell;
 let packed=cells[index.y*u32(view.grid.x)+index.x];
 let uv=pixel%cell;
 let pos=vec2u((packed&127u)*cell.x+uv.x,cell.y-1u-uv.y);
 let coverage=textureLoad(atlas,vec2i(pos),0).a;
 let ink=select(vec3f(1.,.976,.91),vec3f(1.,.4,.07),(packed&128u)!=0u);
 return vec4f(mix(vec3f(9,10,11)/255.,ink,coverage*f32((packed>>8u)&255u)/255.),1.);
}`

export async function webgpu(canvas: HTMLCanvasElement, lost: () => void): Promise<Painter> {
  const adapter = await navigator.gpu?.requestAdapter()
  if (!adapter || adapter.info?.isFallbackAdapter) throw Error('No hardware WebGPU adapter')
  const device = await adapter.requestDevice()
  try {
    const format = navigator.gpu.getPreferredCanvasFormat()
    const module = device.createShaderModule({ code: composite })
    const [geometry, screen] = await Promise.all([
      device.createComputePipelineAsync({
        layout: 'auto',
        compute: { module: device.createShaderModule({ code: compute }), entryPoint: 'main' },
      }),
      device.createRenderPipelineAsync({
        layout: 'auto',
        vertex: { module, entryPoint: 'vertex' },
        fragment: { module, entryPoint: 'fragment', targets: [{ format }] },
      }),
    ])
    const ctx = canvas.getContext('webgpu')
    if (!ctx) throw Error('WebGPU canvas unavailable')
    ctx.configure({ device, format, alphaMode: 'opaque' })
    let disposed = false
    const fail = () => {
      if (!disposed) lost()
    }
    device.lost.then(fail)
    device.addEventListener('uncapturederror', fail)
    const params = new Float32Array(20)
    const view = device.createBuffer({
      size: params.byteLength,
      usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST,
    })
    function storage(size: number) {
      return device.createBuffer({ size, usage: GPUBufferUsage.STORAGE | GPUBufferUsage.COPY_DST })
    }
    let segments = storage(32),
      cells = storage(4),
      count = 0
    let glyphs: GPUTexture | undefined,
      bindings: GPUBindGroup | undefined,
      output: GPUBindGroup | undefined
    return {
      upload(data) {
        count = data.length / 8
        if (data.byteLength > segments.size) {
          segments.destroy()
          segments = storage(2 ** Math.ceil(Math.log2(data.byteLength)))
          bindings = undefined
        }
        if (count)
          device.queue.writeBuffer(
            segments,
            0,
            data.buffer as ArrayBuffer,
            data.byteOffset,
            data.byteLength,
          )
      },
      draw(camera, cw, ch) {
        const { width, height } = canvas
        const cols = Math.ceil(width / cw),
          rows = Math.ceil(height / ch)
        if (cells.size < cols * rows * 4) {
          cells.destroy()
          cells = storage(cols * rows * 4)
          bindings = output = undefined
        }
        if (!glyphs || cw !== params[14] || ch !== params[15]) {
          glyphs?.destroy()
          const sheet = atlas(cw, ch)
          const size = [sheet.width, sheet.height]
          glyphs = device.createTexture({
            size,
            format: 'rgba8unorm',
            usage:
              GPUTextureUsage.TEXTURE_BINDING |
              GPUTextureUsage.COPY_DST |
              GPUTextureUsage.RENDER_ATTACHMENT,
          })
          device.queue.copyExternalImageToTexture({ source: sheet }, { texture: glyphs }, size)
          output = undefined
        }
        params.set(camera.right)
        params.set(camera.up, 4)
        params.set(camera.depth, 8)
        params.set([cols, rows, cw, ch, width, height, count], 12)
        device.queue.writeBuffer(view, 0, params)
        bindings ??= device.createBindGroup({
          layout: geometry.getBindGroupLayout(0),
          entries: [view, segments, cells].map((buffer, binding) => ({
            binding,
            resource: { buffer },
          })),
        })
        output ??= device.createBindGroup({
          layout: screen.getBindGroupLayout(0),
          entries: [
            { binding: 0, resource: { buffer: view } },
            { binding: 1, resource: { buffer: cells } },
            { binding: 2, resource: glyphs.createView() },
          ],
        })
        const encoder = device.createCommandEncoder()
        encoder.clearBuffer(cells)
        if (count) {
          const pass = encoder.beginComputePass()
          pass.setPipeline(geometry)
          pass.setBindGroup(0, bindings)
          pass.dispatchWorkgroups(Math.ceil(count / 64))
          pass.end()
        }
        const render = encoder.beginRenderPass({
          colorAttachments: [
            { view: ctx.getCurrentTexture().createView(), loadOp: 'clear', storeOp: 'store' },
          ],
        })
        render.setPipeline(screen)
        render.setBindGroup(0, output)
        render.draw(3)
        render.end()
        device.queue.submit([encoder.finish()])
      },
      dispose() {
        disposed = true
        device.removeEventListener('uncapturederror', fail)
        ctx.unconfigure()
        device.destroy()
      },
    }
  } catch (e) {
    device.destroy()
    throw e
  }
}
