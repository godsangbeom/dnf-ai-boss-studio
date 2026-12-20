import { hits, playerRadius } from './collision.ts'
import { duration, fire, labels, phase, type Pattern, type Point } from './pattern.ts'

export const width = 800, height = 480
export const boss = { x: 400, y: 130 }
type Event = { time: number; text: string; hit: boolean }

export function createGame(pattern: Pattern) {
  const player = { x: 400, y: 360 }
  return {
    player, pattern, hp: 100, time: 0, remainder: 0, total: duration(pattern),
    events: [] as Event[],
    attacks: pattern.attacks.map(a => ({
      data: a, origin: (a.type === 'tracking' ? { ...player } : a) as Point,
      hit: false, fired: false,
    })),
  }
}
export type Game = ReturnType<typeof createGame>
export const finished = (g: Game) => g.hp === 0 || g.time >= g.total

export function advance(g: Game, deltaMs: number, keys: Set<string>) {
  const held = (key: string, arrow: string) => Number(keys.has(key) || keys.has(arrow))
  const x = held('KeyD', 'ArrowRight') - held('KeyA', 'ArrowLeft')
  const y = held('KeyS', 'ArrowDown') - held('KeyW', 'ArrowUp')
  const step = 0.24 / (Math.hypot(x, y) || 1)
  const clamp = (v: number, size: number) => Math.max(playerRadius, Math.min(size - playerRadius, v))
  // Integer ms ticks preserve short attacks and exact lock times across frame rates.
  g.remainder += deltaMs
  while (g.remainder >= 1 && !finished(g)) {
    g.time++
    g.remainder--
    g.player.x = clamp(g.player.x + x * step, width)
    g.player.y = clamp(g.player.y + y * step, height)
    for (const attack of g.attacks) {
      const a = attack.data
      if (a.type === 'tracking' && g.time >= a.startMs && g.time <= fire(a) - a.lockMs) {
        Object.assign(attack.origin, g.player)
      }
      if (phase(a, g.time) !== 'active') continue
      if (!attack.fired) {
        attack.fired = true
        g.events.unshift({ time: g.time, text: labels[a.type] + ' 발동', hit: false })
      }
      if (!attack.hit && g.hp && hits(a, attack.origin, g.player)) {
        attack.hit = true
        g.hp = Math.max(0, g.hp - a.damage)
        g.events.unshift({ time: g.time, text: labels[a.type] + ' 피격 −' + a.damage, hit: true })
      }
    }
  }
}
