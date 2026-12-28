import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {at, end, panels, unpack} from '../demo/mission.js'

const data = file => readFileSync(new URL('../demo/data/' + file, import.meta.url))
const load = name => JSON.parse(data(name + '.json'))

for (const [site, seconds] of Object.entries({warehouse:130.4, industrial:82.6, labyrinth:86})) {
  test(site + ' has complete trajectories and three confirmed images', () => {
    const source = load(site)
    assert.deepEqual(Object.keys(source.geometry).sort(), ['base','bounds','boxes','panels','perimeter'])
    assert.ok(source.samples.every(row => row.length === 9 && row.every(Number.isFinite)))
    const run = unpack(source)
    assert.equal(end(run), seconds)
    for (const p of panels) {
      const {capture, received, confirmed} = run.events[p]
      assert.ok(capture < received && received < confirmed && confirmed <= seconds)
      assert.equal(data(site + '-' + p + '.jpg').readUInt16BE(), 0xffd8)
    }
    assert.deepEqual(at(run, seconds * 10).acks, panels)
    assert.deepEqual(at(run, 0).acks, [])
  })
}

test('the last photo waits until the previous receipt returns', () => {
  const run = unpack(load('warehouse'))
  assert.deepEqual(at(run, 920).states, ['Confirmed','Sending','In queue'])
  assert.deepEqual(at(run, 1258).states, ['Confirmed','At base','In queue'])
  assert.deepEqual(at(run, 1260).states, ['Confirmed','Confirmed','Sending'])
})

test('the shared clock holds the mobile endpoint while the parked run times out', () => {
  const pair = load('comparison')
  const mobile = unpack(pair.mobile), parked = unpack(pair.parked)
  assert.deepEqual(at(mobile, 0).row, at(parked, 0).row)
  assert.equal(at(mobile, 1800).time, 179.2)
  assert.equal(at(mobile, 1791).acks.length, 2)
  assert.deepEqual(at(mobile, 1800).acks, panels)
  assert.deepEqual(at(parked, 1800).states, ['Confirmed','Timed out','Timed out'])
})
