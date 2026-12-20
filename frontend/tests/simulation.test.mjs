import test from 'node:test'
import assert from 'node:assert/strict'
import { hits } from '../src/collision.ts'
import { createGame, advance } from '../src/engine.ts'
import { phase } from '../src/pattern.ts'
import patterns from '../src/patterns.json' with {type:'json'}

const origin = {x:0,y:0}
const circle = {type:'circle', radius:50}
const line = {type:'line', direction:90, length:100, width:20}
const sector = {type:'sector', radius:100, direction:0, angle:90}
const donut = {type:'donut', radius:100, innerRadius:50}
for (const [a, inside, outside] of [
  [circle, [[0,0],[36,48]], [[61,0]]],
  [{...circle,type:'tracking'}, [[0,0],[60,0]], [[0,61]]],
  [line, [[20,50],[0,110],[16,108]], [[21,50],[0,-11],[18,108]]],
  [sector, [[110,0],[50,-60],[-10,0]], [[111,0],[50,65],[-11,0]]],
  [{...sector,direction:350,angle:270}, [[50,5],[0,-50]], [[-50,0]]],
  [donut, [[40,0],[110,0],[0,60]], [[0,0],[39,0],[111,0]]],
]) {
  test(JSON.stringify(a), () => {
    for (const [x,y] of inside) assert.equal(hits(a,origin,{x,y}),true)
    for (const [x,y] of outside) assert.equal(hits(a,origin,{x,y}),false)
  })
}
const sample = patterns[0].attacks[0]
const idle = new Set()
test('warning and active windows are half-open', () => {
  assert.deepEqual([-1,0,1399,1400,1899,1900].map(t=>phase(sample,t)),
    ['pending','warning','warning','active','active','ended'])
})
test('short overlapping attacks each hit once across a long frame', () => {
  const a = {...sample,durationMs:5}
  const g = createGame({attacks:[a,a]})
  advance(g,1399,idle)
  assert.equal(g.hp,100)
  advance(g,500,idle)
  assert.equal(g.hp,70)
  assert.equal(g.events.length,4)
})
test('tracking locks before fire and can be dodged', () => {
  const g = createGame(patterns[2])
  const right = new Set(['KeyD'])
  advance(g,900,right)
  assert.deepEqual(g.attacks[0].origin,g.player)
  advance(g,600,right)
  assert.ok(Math.abs(g.attacks[0].origin.x-616)<0.01)
  assert.equal(g.hp,100)
})
test('diagonal speed and arena limits', () => {
  const g = createGame(patterns[0])
  const keys = new Set(['ArrowRight','KeyS'])
  advance(g,100,keys)
  assert.ok(Math.abs(Math.hypot(g.player.x-400,g.player.y-360)-24)<1e-6)
  advance(g,3000,keys)
  assert.deepEqual(g.player,{x:790,y:470})
  advance(g,4800,new Set(['KeyA','ArrowUp']))
  assert.deepEqual(g.player,{x:10,y:10})
})
test('all presets give identical outcomes across frame sizes', () => {
  for (const p of patterns) {
    const a = createGame(p), b = createGame(p)
    advance(a,a.total,idle)
    for(let t=0;t<b.total;t+=12.5) advance(b,12.5,idle)
    assert.deepEqual(a.events,b.events)
    assert.equal(a.hp,b.hp)
    assert.equal(a.events.filter(e=>!e.hit).length,p.attacks.length)
    assert.equal(a.time,b.time)
    if (p === patterns[0]) {
      assert.equal(a.hp,0)
      assert.equal(a.time,7400)
    } else assert.equal(a.time,a.total)
  }
})
