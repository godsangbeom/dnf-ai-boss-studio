// Requires a running FastAPI server. Run separately from the offline engine tests.
import assert from 'node:assert/strict'
import { createGame, advance, finished } from '../src/engine.ts'
import presets from '../src/patterns.json' with { type: 'json' }
import avoidable from '../../shared/examples/avoidable.json' with { type: 'json' }
import full from '../../shared/examples/full-grid.json' with { type: 'json' }
import unreachable from '../../shared/examples/unreachable.json' with { type: 'json' }

const base = process.env.VALIDATION_URL ?? 'http://127.0.0.1:8000/api/validate'
for (const [pattern, status] of [[avoidable, 'PASS'], [presets[1], 'PASS'], [full, 'FAIL'],
                                 [unreachable, 'FAIL'], [presets[2], 'UNKNOWN']]) {
  const response = await fetch(base, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(pattern),
  })
  assert.equal(response.status, 200)
  const report = await response.json()
  assert.equal(report.status, status)
  if (status === 'PASS') {
    const game = createGame(pattern)
    for (const point of report.path.slice(1)) {
      const keys = new Set()
      const dx = point.x - game.player.x, dy = point.y - game.player.y
      if (Math.abs(dx) > 1e-6) keys.add(dx > 0 ? 'KeyD' : 'KeyA')
      if (Math.abs(dy) > 1e-6) keys.add(dy > 0 ? 'KeyS' : 'KeyW')
      advance(game, point.holdMs, keys)
      advance(game, point.timeMs - game.time, new Set())
      assert(Math.hypot(game.player.x-point.x, game.player.y-point.y) < 1e-6)
      assert.equal(game.hp, 100)
    }
    assert(finished(game))
  }
  console.log(pattern.name, status, report.elapsedMs)
}
