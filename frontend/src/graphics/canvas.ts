import type { Painter } from './gpu'
import { alphabet } from './shaders'

// One projected sample per half cell, clipped before sampling even at high zoom.
// Only occupied cells incur a text draw.
export function fallback(ctx: CanvasRenderingContext2D): Painter {
  let points: Float32Array = new Float32Array()
  let glyph = new Uint8Array(),
    shade = new Uint8Array()
  return {
    upload(data) {
      points = data
    },
    dispose() {
      points = new Float32Array()
      glyph = shade = new Uint8Array()
    },
    draw(camera, cw, ch) {
      const { width, height } = ctx.canvas
      const cols = Math.ceil(width / cw),
        rows = Math.ceil(height / ch)
      if (glyph.length !== cols * rows) {
        glyph = new Uint8Array(cols * rows)
        shade = new Uint8Array(cols * rows)
      }
      glyph.fill(0)
      shade.fill(0)
      ctx.fillStyle = '#090a0b'
      ctx.fillRect(0, 0, width, height)
      ctx.font = 'bold ' + Math.floor(ch * 0.94) + 'px monospace'
      ctx.textAlign = 'center'
      const project = (axis: Float32Array, i: number) =>
        points[i] * axis[0] + points[i + 1] * axis[1] + points[i + 2] * axis[2] + axis[3]
      for (let i = 0; i < points.length; i += 8) {
        const x = project(camera.right, i) / cw,
          y = project(camera.up, i) / ch
        const dx = project(camera.right, i + 3) / cw - x,
          dy = project(camera.up, i + 3) / ch - y
        if (
          Math.max(x, x + dx) < 0 ||
          Math.min(x, x + dx) >= cols ||
          Math.max(y, y + dy) < 0 ||
          Math.min(y, y + dy) >= rows
        )
          continue
        const marker = Math.max(0, points[i + 7]),
          slope = Math.abs(dy) / (Math.abs(dx) + 0.0001)
        const code = marker ? 8 + marker : slope < 0.32 ? 3 : slope > 1.65 ? 4 : dx * dy > 0 ? 5 : 6
        const steps = Math.ceil(Math.max(Math.abs(dx), Math.abs(dy)) * 2)
        const value = Math.floor(55 + 195 * project(camera.depth, i))
        for (let j = 0; j <= steps; j++) {
          const t = j / (steps || 1)
          const col = Math.floor(x + t * dx),
            row = Math.floor(y + t * dy)
          if (col < 0 || row < 0 || col >= cols || row >= rows) continue
          const index = row * cols + col
          if (marker ? glyph[index] <= code : value > shade[index]) {
            glyph[index] = code
            shade[index] = marker ? 255 : value
          }
        }
      }
      for (let i = 0; i < glyph.length; i++) {
        const symbol = glyph[i]
        if (!symbol) continue
        ctx.globalAlpha = shade[i] / 255
        ctx.fillStyle = symbol === 11 ? '#ff6512' : '#fff9e8'
        ctx.fillText(
          alphabet[symbol],
          ((i % cols) + 0.5) * cw,
          height - (Math.floor(i / cols) + 0.22) * ch,
          cw,
        )
      }
      ctx.globalAlpha = 1
    },
  }
}
