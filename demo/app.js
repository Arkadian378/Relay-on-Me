import {world} from '../relay_on_me/dashboard/static/scene.js'
import {at, end, hz, limit, panels, unpack} from './mission.js'

const $ = id => document.getElementById(id)
const seconds = t => t.toFixed(1) + ' s'
const modal = document.querySelector('dialog')
const chapters = ['labyrinth', 'industrial', 'warehouse', 'comparison']
const sites = {
  warehouse: ['Warehouse U', 55, 'One photo takes 71 seconds to confirm',
    'Watch panel B. Scout takes the photo at 55 seconds. A weak link delays delivery, and the next photo waits in the queue until B is confirmed.'],
  industrial: ['Industrial L', 40, 'Three receipts at the panels',
    'Scout gets all three confirmations within 10 cm of the inspection points. Watch the second transfer from capture at 42 seconds to confirmation at 45.2 seconds.'],
  labyrinth: ['Labyrinth', 56, 'Scout leaves before the receipt arrives',
    'Watch Scout drive away from panel B with the photo still in transit. Confirmation arrives 6.4 seconds after capture.'],
  comparison: ['Moving vs. parked Relay', 140, 'Two more photos make it through',
    'Here, the mobile team finishes with 0.8 seconds left. The parked team captures all three photos but gets only one receipt. Across 300 matched development trials, moving Relay raised completions from 270 to 295. The gains came from two of 20 layouts.']
}

function makeView(id) {
  const box = $(id)
  box.append($('view').content.cloneNode(true))
  for (const el of box.querySelectorAll('[data-id]')) el.id = id + el.dataset.id
  const hint = box.querySelector('.hint')
  $(id + 'top').addEventListener('click', () => hint.textContent = 'Drag to pan')
  $(id + 'orbit').addEventListener('click', () => hint.textContent = 'Drag to rotate')
  const draw = world(box.querySelector('canvas'), null, id)
  const signals = box.querySelector('.signals')
  const meters = ['Scout → Relay', 'Relay → Base'].map((title, i) => {
    const meter = document.createElement('div')
    meter.innerHTML = '<span>' + title + '</span><b></b><i></i>'
    meter.className = i ? 'blue' : 'red'
    signals.append(meter)
    return meter
  })
  return (run, geometry, tick, title) => {
    const {index, row, acks, states, time} = at(run, tick)
    const done = time === end(run)
    box.querySelector('h2').textContent = title
    const score = box.querySelector('strong')
    score.textContent = (done ? (acks.length === 3 ? 'Complete' : 'Timed out') + ' · ' : '') +
      acks.length + ' / 3 confirmed'
    score.className = done && acks.length !== 3 ? 'weak' : ''
    draw({rows:run.rows, geometry, index, acks, limit, showLinks:true})
    meters.forEach((meter, i) => {
      const n = row.links[i ? 'rb' : 'sr'].dbm
      meter.querySelector('b').textContent = n.toFixed(1) + ' dBm'
      meter.style.setProperty('--level', Math.max(0, Math.min(100, (n + 110) / 75 * 100)) + '%')
      meter.classList.toggle('weak', n < limit)
    })
    return {acks, states}
  }
}

const primary = makeView('left'), secondary = makeView('right')
let runs, geometry, tick = 0, last = 0, request = 0, animation, origin, chapter, transition
const cards = panels.map(p => {
  const btn = document.createElement('button')
  btn.innerHTML = '<img alt=""><span><b>Panel ' + p + '</b><em></em><span></span></span><i>⤢</i>'
  btn.onclick = () => openPhoto(btn, p)
  $('photos').append(btn)
  return btn
})

function openPhoto(btn, p) {
  pause()
  $('photoTitle').textContent = $('title').textContent + ' · Panel ' + p
  $('image').src = btn.querySelector('img').src
  $('image').alt = 'Scout camera view of inspection panel ' + p
  $('photoTimes').replaceChildren()
  const e = runs[0].events[p]
  for (const [label, t] of [['Captured', e.capture], ['At base', e.received], ['Confirmed', e.confirmed]]) {
    const b = document.createElement('button')
    b.textContent = label + ' · ' + seconds(t)
    b.onclick = () => { modal.close(); seek(t * hz) }
    $('photoTimes').append(b)
  }
  modal.showModal()
}
$('close').onclick = () => modal.close()

function render(next) {
  tick = Math.max(0, Math.min(last, Math.round(next)))
  const compare = runs.length === 2
  const {states, acks} = primary(runs[0], geometry, tick, compare ? 'Mobile Relay' : 'Rover positions')
  if (compare) secondary(runs[1], geometry, tick, 'Parked Relay')
  else {
    $('score').textContent = acks.length + ' / 3'
    cards.forEach((card, i) => {
      const e = runs[0].events[panels[i]]
      const state = states[i]
      card.dataset.state = state
      card.querySelector('em').textContent = state
      card.querySelector('span span').textContent = state === 'Confirmed' ?
        'ACK at ' + seconds(e.confirmed) : 'Capture at ' + seconds(e.capture)
    })
  }
  $('seek').value = tick
  $('seek').setAttribute('aria-valuetext', seconds(tick / hz))
  $('seek').style.setProperty('--progress', (tick / last * 100) + '%')
  $('clock').textContent = seconds(tick / hz)
  $('play').textContent = animation ? 'Pause' : tick === last ? 'Replay' : 'Play'
}

function pause() {
  clearTimeout(transition)
  cancelAnimationFrame(animation)
  animation = null
  $('play').textContent = tick === last ? 'Replay' : 'Play'
}
function seek(value) { pause(); render(value) }
const ticksPerMs = () => Number($('speed').value) * hz / 1000
function rebase() { origin = performance.now() - tick / ticksPerMs() }
function advance(now) {
  const next = Math.floor((now - origin) * ticksPerMs())
  if (next >= last) {
    seek(last)
    if (chapter >= 0 && chapter < chapters.length - 1) {
      transition = setTimeout(() => load(chapter + 1), 1800)
    }
    return
  }
  if (next > tick) render(next)
  animation = requestAnimationFrame(advance)
}
function play() {
  if (tick === last) render(0)
  rebase()
  animation = requestAnimationFrame(advance)
  $('play').textContent = 'Pause'
}
$('play').onclick = () => animation ? pause() : play()
$('seek').oninput = e => seek(Number(e.target.value))
$('speed').onchange = rebase
$('restart').onclick = () => seek(0)
document.addEventListener('visibilitychange', () => { if (document.hidden) pause() })

async function load(part = 0) {
  pause()
  modal.close()
  const id = ++request
  const tour = location.hash === '#tour'
  chapter = tour ? part : -1
  const selected = tour ? chapters[part] : location.hash.slice(1)
  const key = Object.hasOwn(sites, selected) ? selected : 'warehouse'
  const compare = key === 'comparison'
  const [name, moment, highlight, explanation] = sites[key]
  $('title').textContent = name
  document.title = name + ' · Relay on Me'
  $('sites').hidden = compare || tour
  $('tour').hidden = !tour
  if (tour) {
    $('chapter').textContent = 'Tour ' + (part + 1) + ' / ' + chapters.length + ' · ' + sites[key][2]
    $('next').textContent = part === chapters.length - 1 ? 'Restart tour' : 'Next →'
    $('next').onclick = () => load((part + 1) % chapters.length)
  }
  $('source').textContent = compare ? 'Local experiment · Warehouse 600002' : 'Cyberwave · Simulation replay'
  $('subtitle').textContent = compare ?
    'Same map, policy and radio seed. In the parked run, Relay stays at launch with its radio on.' :
    'Scout takes three photos. Relay helps deliver them to base within 180 seconds.'

  if (!compare) $('missions').href = '#' + key
  for (const a of document.querySelectorAll('nav a')) {
    a.setAttribute('aria-current', a.hash === (tour ? '#tour' : '#' + key) ? 'page' : 'false')
  }
  $('note').textContent = compare ?
    'Local MuJoCo replay of saved actions · State policy · Synthetic radio at 38 dB per wall. Amber marks links below −72 dBm.' :
    'Reconstructed from Cyberwave poses and camera images · State policy · Radio simulated locally. Amber marks links below −72 dBm.'
  $('player').hidden = $('story').hidden = true
  $('loading').hidden = false
  $('loading').textContent = 'Loading mission…'
  try {
    const res = await fetch('demo/data/' + key + '.json')
    if (!res.ok) throw Error(res.status)
    const data = await res.json()
    if (id !== request) return
    geometry = {...data.geometry, routes:{}}
    runs = compare ? [unpack(data.mobile), unpack(data.parked)] : [unpack(data)]
    last = Math.max(...runs.map(r => r.rows.length - 1))
    $('duration').textContent = seconds(last / hz)
    $('seek').max = last
    $('right').hidden = !compare
    $('delivery').hidden = compare
    $('views').classList.toggle('pair', compare)
    $('ticks').replaceChildren()
    panels.forEach((p, i) => {
      if (!compare) cards[i].querySelector('img').src = 'demo/data/' + key + '-' + p + '.jpg'
      const t = runs[0].events[p].capture
      const mark = document.createElement('button')
      mark.textContent = p
      mark.style.left = t * hz / last * 100 + '%'
      mark.title = 'Panel ' + p + ' · ' + seconds(t)
      mark.setAttribute('aria-label', 'Jump to ' + mark.title)
      mark.onclick = () => seek(t * hz)
      $('ticks').append(mark)
    })
    $('highlight').textContent = highlight
    $('explain').textContent = explanation
    $('jump').textContent = 'Watch from ' + moment + ' s →'
    $('jump').onclick = () => { seek(moment * hz); play(); $('player').scrollIntoView({block:'nearest'}) }
    $('loading').hidden = true
    $('player').hidden = $('story').hidden = false
    for (const view of ['left', 'right']) $(view + 'orbit').click()
    seek(tour && compare ? moment * hz : 0)
    if (tour && !document.hidden) play()
  } catch (error) {
    if (request === id) $('loading').textContent = 'Could not load this recording. Reload the page to retry.'
    console.error(error)
  }
}
window.addEventListener('hashchange', () => load())
load()
