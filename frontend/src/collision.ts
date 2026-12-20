import { rad, type Attack, type Point } from './pattern.ts'

export const playerRadius = 10
export function hits(a: Attack, origin: Point, player: Point) {
  const dx = player.x - origin.x
  const dy = player.y - origin.y
  const distance = Math.hypot(dx, dy)
  const r = playerRadius + 1e-8
  if (a.type === 'line') {
    const angle = rad(a.direction)
    const along = dx * Math.cos(angle) + dy * Math.sin(angle)
    const across = dy * Math.cos(angle) - dx * Math.sin(angle)
    return Math.hypot(Math.max(0, -along, along - a.length),
      Math.max(0, Math.abs(across) - a.width / 2)) <= r
  }
  if (distance > a.radius + r) return false
  if (a.type === 'donut') return distance + r >= a.innerRadius
  if (a.type !== 'sector') return true
  const offset = Math.atan2(dy, dx) - rad(a.direction)
  const half = rad(a.angle / 2)
  if (Math.cos(offset) >= Math.cos(half)) return true
  // Outside the angular interval, test the nearest point on either radial edge.
  return [-half, half].some(edge => {
    const angle = rad(a.direction) + edge
    const x = Math.cos(angle), y = Math.sin(angle)
    const u = Math.min(a.radius, Math.max(0, dx * x + dy * y))
    return Math.hypot(dx - u * x, dy - u * y) <= r
  })
}
