import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { advance, createGame, finished } from '../src/engine.ts'
import snapshot from '../public/full-v2/snapshot.json' with { type: 'json' }

const read = name => JSON.parse(readFileSync(new URL(
  '../../experiments/results/full-v2/' + name + '.json', import.meta.url), 'utf8'))

test('full-v2 snapshot and all nine successful D routes agree with the engine', () => {
  assert.deepEqual(snapshot.summary, read('summary'))
  const ids = []
  for (const id of read('manifest').protocol.ids) {
    const { D: run } = read(id)
    if (run.status !== 'PASS') continue
    ids.push(id)
    const game = createGame(run.final)
    const { path } = run.attempts.at(-1).validation
    if (snapshot.cases[id]) {
      const saved = snapshot.cases[id].D.attempts.at(-1)
      assert.deepEqual(saved.after, run.final)
      assert.deepEqual(saved.validation.path, path)
    }
    for (const p of path.slice(1)) {
      const keys = new Set()
      const dx = p.x - game.player.x, dy = p.y - game.player.y
      if (Math.abs(dx) > 1e-6) keys.add(dx > 0 ? 'KeyD' : 'KeyA')
      if (Math.abs(dy) > 1e-6) keys.add(dy > 0 ? 'KeyS' : 'KeyW')
      advance(game, p.holdMs, keys)
      advance(game, p.timeMs - game.time, new Set())
      assert(Math.hypot(game.player.x - p.x, game.player.y - p.y) < 1e-6, id)
    }
    assert(finished(game), id)
    assert.equal(game.hp, 100, id)
  }
  assert.equal(ids.length, 9)
  assert.deepEqual(ids.sort(), [...snapshot.verified].sort())
})
