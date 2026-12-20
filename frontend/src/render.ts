import { boss, height, width, type Game } from './engine.ts'
import { playerRadius } from './collision.ts'
import { phase, rad, type Attack } from './pattern.ts'

type Context = CanvasRenderingContext2D
const tau = Math.PI * 2
function area(c: Context, a: Attack) {
  c.beginPath()
  if (a.type === 'line') {
    c.rotate(rad(a.direction))
    c.rect(0, -a.width / 2, a.length, a.width)
  } else if (a.type === 'sector') {
    c.moveTo(0, 0)
    c.arc(0, 0, a.radius, rad(a.direction - a.angle / 2), rad(a.direction + a.angle / 2))
    c.closePath()
  } else {
    c.arc(0, 0, a.radius, 0, tau)
    if (a.type === 'donut') {
      c.moveTo(a.innerRadius, 0)
      c.arc(0, 0, a.innerRadius, 0, tau)
    }
  }
}

export function draw(c: Context, game: Game) {
  c.setTransform(c.canvas.width / width, 0, 0, c.canvas.height / height, 0, 0)
  const bg = c.createRadialGradient(400,240,20,400,240,460)
  bg.addColorStop(0, '#1a2537')
  bg.addColorStop(1, '#0b101c')
  c.fillStyle = bg
  c.fillRect(0, 0, width, height)
  c.strokeStyle = '#273143'
  c.lineWidth = 1
  c.beginPath()
  for (let x = 0; x <= width; x += 40) { c.moveTo(x,0); c.lineTo(x,height) }
  for (let y = 0; y <= height; y += 40) { c.moveTo(0,y); c.lineTo(width,y) }
  c.stroke()
  c.strokeStyle = '#42516a'
  c.strokeRect(1,1,width-2,height-2)
  c.lineWidth = 2
  for (const stage of ['warning', 'active']) {
    for (const { data, origin } of game.attacks) {
      if (phase(data, game.time) !== stage) continue
      c.save()
      c.translate(origin.x, origin.y)
      area(c, data)
      const warning = stage === 'warning'
      c.strokeStyle = warning ? '#ffbe55' : '#ff6576'
      c.fillStyle = warning ? '#ffae322b' : '#ff304e99'
      if (warning) c.setLineDash([8, 5])
      c.fill('evenodd')
      c.stroke()
      c.restore()
    }
  }

  c.save()
  c.translate(boss.x, boss.y)
  c.fillStyle = '#a78bfa'
  c.strokeStyle = '#dfcaff'
  c.beginPath()
  for (const [x,y] of [[-28,-23],[-10,-13],[0,-24],[10,-13],[28,-23],[20,10],[0,28],[-20,10]]) c.lineTo(x,y)
  c.closePath()
  c.fill()
  c.stroke()
  c.rotate(Math.PI/4)
  c.fillStyle = '#fff'
  c.fillRect(-6,-6,12,12)
  c.restore()

  c.textAlign = 'center'
  c.font = 'bold 12px monospace'
  c.fillStyle = '#decaff'
  c.fillText('BOSS', boss.x, boss.y-37)
  c.save()
  c.translate(game.player.x,game.player.y)
  c.beginPath()
  c.fillStyle="#a6ceff"
  c.fillText("PLAYER",0,-20)
  c.arc(0,0,playerRadius,0,tau)
  c.fillStyle = '#60a5fa'
  c.strokeStyle = '#defffc'
  c.fill()
  c.stroke()
  c.restore()
}
