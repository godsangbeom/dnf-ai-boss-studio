export type Point = { x: number; y: number }
type Timing = { startMs: number; warningMs: number; durationMs: number; damage: number }
export type Attack = Timing & (
  | (Point & { type: 'circle'; radius: number })
  | (Point & { type: 'line'; length: number; width: number; direction: number })
  | (Point & { type: 'sector'; radius: number; direction: number; angle: number })
  | (Point & { type: 'donut'; radius: number; innerRadius: number })
  | { type: 'tracking'; radius: number; lockMs: number }
)
export type Pattern = { version: 1; name: string; attacks: Attack[] }
export const labels = { circle: '원형', line: '직선', sector: '부채꼴', donut: '도넛', tracking: '추적' }
export const rad = (degrees: number) => degrees * Math.PI / 180
export const fire = (a: Attack) => a.startMs + a.warningMs
export const end = (a: Attack) => fire(a) + a.durationMs
export const duration = (p: Pattern) => Math.max(...p.attacks.map(end))
export function phase(a: Attack, t: number) {
  if (t < a.startMs) return 'pending'
  if (t < fire(a)) return 'warning'
  return t < end(a) ? 'active' : 'ended'
}
