import test from 'node:test'
import assert from 'node:assert/strict'
import {advance, currentLeg} from './src/playback.js'

test('the first frame establishes the clock and never moves backwards', () => {
  assert.equal(advance(0, null, 140, 1, 18), 0)
  assert.equal(advance(0, 155, 140, 1, 18), 0)
  assert.equal(advance(5, null, 165, 4, 18), 5)
  assert.equal(advance(5, 170, 165, 4, 18), 5)
  assert.equal(advance(5, 140, 157, 2, 18), 5.01)
  assert.equal(advance(0, 100, 18100, 1, 18), 100/3400)
})
test('seeking to a stop never selects the previous stop through rounding', () => {
  for (let count=1; count<=36; count++) {
    for (let i=0; i<count; i++) assert.deepEqual(currentLeg(i,count),{index:i,fraction:0})
    assert.deepEqual(currentLeg(count,count),{index:count-1,fraction:1})
    assert.equal(advance(count-0.001,0,20,4,count),count)
  }
})
test('an empty trip and invalid positions cannot select a missing stop', () => {
  assert.equal(currentLeg(0,0),null)
  for(const n of [-0.001, NaN, undefined]) assert.deepEqual(currentLeg(n,18),{index:0,fraction:0})
  assert.deepEqual(currentLeg(21,18),{index:17,fraction:1})
})
