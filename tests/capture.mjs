import test from 'node:test'
import assert from 'node:assert/strict'
import {fit,clock} from '../relay_on_me/dashboard/static/capture.js'

test('both portrait and landscape tabs fit without losing screen content',()=>{
  assert.deepEqual(fit(1600,900,800,600),[0,75,800,450])
  assert.deepEqual(fit(600,1200,800,600),[250,0,300,600])
})
test('recording time crosses a minute without rounding up',()=>{
  assert.equal(clock(59999),'00:59')
  assert.equal(clock(114600),'01:54')
})
