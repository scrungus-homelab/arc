import * as shader from './shaders'
import type { Camera } from './geometry'

export interface Painter {
  upload(data: Float32Array): void
  draw(camera: Camera, cellWidth: number, cellHeight: number): void
  dispose(): void
}

export function atlas(cw: number, ch: number) {
  const sheet = document.createElement('canvas')
  sheet.width = cw * shader.alphabet.length
  sheet.height = ch
  const ctx = sheet.getContext('2d')!
  ctx.font = 'bold ' + Math.round(ch * 0.93) + 'px monospace'
  ctx.textAlign = 'center'
  for (let i = 0; i < shader.alphabet.length; i++)
    ctx.fillText(shader.alphabet[i], cw * (i + 0.5), Math.round(ch * 0.78), cw)
  return sheet
}

export function gpu(gl: WebGL2RenderingContext): Painter {
  const cleanup: Array<() => void> = []
  function own<T>(obj: T | null, release: (resource: T) => void): T {
    if (!obj) throw Error('WebGL allocation failed')
    cleanup.push(() => release(obj))
    return obj
  }
  function dispose() {
    gl.useProgram(null)
    for (const free of cleanup.splice(0)) free()
  }
  function program(vertex: string, fragment: string) {
    const p = own(gl.createProgram(), (v) => gl.deleteProgram(v))
    for (const source of [vertex, fragment]) {
      const s = own(
        gl.createShader(source === vertex ? gl.VERTEX_SHADER : gl.FRAGMENT_SHADER),
        (v) => gl.deleteShader(v),
      )
      gl.shaderSource(s, source)
      gl.compileShader(s)
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
        throw Error(gl.getShaderInfoLog(s) || 'Compile failure')
      gl.attachShader(p, s)
    }
    gl.linkProgram(p)
    if (!gl.getProgramParameter(p, gl.LINK_STATUS))
      throw Error(gl.getProgramInfoLog(p) || 'Link failure')
    return p
  }
  function texture(unit: number) {
    const tex = own(gl.createTexture(), (v) => gl.deleteTexture(v))
    gl.activeTexture(unit)
    gl.bindTexture(gl.TEXTURE_2D, tex)
    for (const key of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER])
      gl.texParameteri(gl.TEXTURE_2D, key, unit === gl.TEXTURE0 ? gl.NEAREST : gl.LINEAR)
    for (const key of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T])
      gl.texParameteri(gl.TEXTURE_2D, key, gl.CLAMP_TO_EDGE)
    return tex
  }
  try {
    const path = program(shader.branches, shader.coverage),
      screen = program(shader.screen, shader.composite)
    const loc = (key: string) => gl.getUniformLocation(path, key)
    const right = loc('rightAxis'),
      up = loc('upAxis'),
      depth = loc('depthAxis'),
      grid = loc('grid'),
      size = loc('cell')
    const pixel = gl.getUniformLocation(screen, 'cell')
    gl.useProgram(screen)
    gl.uniform1i(gl.getUniformLocation(screen, 'atlas'), 1)
    gl.uniform1i(gl.getUniformLocation(screen, 'cells'), 0)
    texture(gl.TEXTURE1)
    let glyphWidth = 0,
      glyphHeight = 0
    const cells = texture(gl.TEXTURE0)
    const target = own(gl.createFramebuffer(), (v) => gl.deleteFramebuffer(v))
    const z = own(gl.createRenderbuffer(), (v) => gl.deleteRenderbuffer(v))
    const vao = own(gl.createVertexArray(), (v) => gl.deleteVertexArray(v))
    const buffer = own(gl.createBuffer(), (v) => gl.deleteBuffer(v))
    gl.bindVertexArray(vao)
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
    for (let i = 0; i < 3; i++) {
      gl.enableVertexAttribArray(i)
      gl.vertexAttribPointer(i, i === 2 ? 2 : 3, gl.FLOAT, false, 32, i * 12)
      gl.vertexAttribDivisor(i, 1)
    }
    gl.disable(gl.DITHER)
    let w = 0,
      h = 0,
      count = 0,
      capacity = 0
    return {
      dispose,
      upload(data) {
        count = data.length / 8
        gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
        if (data.byteLength > capacity) {
          capacity = 2 ** Math.ceil(Math.log2(data.byteLength))
          gl.bufferData(gl.ARRAY_BUFFER, capacity, gl.DYNAMIC_DRAW)
        }
        if (count) gl.bufferSubData(gl.ARRAY_BUFFER, 0, data)
      },
      draw(camera, cw, ch) {
        // Context loss can precede its DOM event by a frame. Restoration
        // recreates the painter and uploads the retained scene.
        if (gl.isContextLost()) return
        const width = gl.drawingBufferWidth,
          height = gl.drawingBufferHeight
        const cols = Math.ceil(width / cw),
          rows = Math.ceil(height / ch)
        if (cw !== glyphWidth || ch !== glyphHeight) {
          gl.activeTexture(gl.TEXTURE1)
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, atlas(cw, ch))
          gl.activeTexture(gl.TEXTURE0)
          glyphWidth = cw
          glyphHeight = ch
        }
        gl.bindFramebuffer(gl.FRAMEBUFFER, target)
        if (w !== cols || h !== rows) {
          w = cols
          h = rows
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null)
          gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, cells, 0)
          gl.bindRenderbuffer(gl.RENDERBUFFER, z)
          gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT16, w, h)
          gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, z)
          if (
            gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE &&
            !gl.isContextLost()
          )
            throw Error('Incomplete glyph buffer')
        }
        gl.viewport(0, 0, w, h)
        gl.enable(gl.DEPTH_TEST)
        gl.depthFunc(gl.GREATER)
        gl.clearDepth(0)
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT)
        gl.useProgram(path)
        gl.bindVertexArray(vao)
        gl.uniform4fv(right, camera.right)
        gl.uniform4fv(up, camera.up)
        gl.uniform4fv(depth, camera.depth)
        gl.uniform2f(grid, w, h)
        gl.uniform2f(size, cw, ch)
        if (count) gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count)
        gl.bindFramebuffer(gl.FRAMEBUFFER, null)
        gl.disable(gl.DEPTH_TEST)
        gl.viewport(0, 0, width, height)
        gl.useProgram(screen)
        gl.bindVertexArray(null)
        gl.uniform2f(pixel, cw, ch)
        gl.drawArrays(gl.TRIANGLES, 0, 3)
      },
    }
  } catch (error) {
    dispose()
    throw error
  }
}
