import assert from 'node:assert/strict'
import { test } from 'node:test'

import { addMonths, fireNumber, MAX_YEARS, milestones, project, yearEarlier, type Assumptions } from '../src/lib/fire.ts'

const base: Assumptions = { spending: 40_000, added: 12_000, growth: 0, withdrawal: 4, birthYear: null }
const start = { date: '2030-01-31', amount: 0 }

test('FIRE number is 25 times spending at a 4% withdrawal', () => {
  assert.equal(fireNumber(base), 1_000_000)
})

test('addMonths keeps to the end of short months and crosses years', () => {
  assert.equal(addMonths('2030-01-31', 1), '2030-02-28')
  assert.equal(addMonths('2030-01-31', 2), '2030-03-31')
  assert.equal(addMonths('2030-11-15', 2), '2031-01-15')
  assert.equal(addMonths('2030-03-31', -13), '2029-02-28')
})

test('without growth, only the money added counts', () => {
  const { points, reached } = project(start, base, 24_000)
  assert.equal(reached, '2032-01-31')
  assert.equal(points.length, 25)
})

test('growth is a yearly rate, so 12 months of it is one year of it', () => {
  const { points } = project({ ...start, amount: 1000 }, { ...base, added: 0, growth: 5 }, 1e9)
  assert.ok(Math.abs(points[12].amount - 1050) < 1e-6)
})

test('matches the closed formula for growth plus deposits', () => {
  const { points } = project({ ...start, amount: 1000 }, { ...base, growth: 7 }, 1e9)
  const r = 1.07 ** (1 / 12) - 1
  const want = 1000 * 1.07 ** 10 + 1000 * ((1.07 ** 10 - 1) / r)
  assert.ok(Math.abs(points[120].amount - want) < 0.01)
})

test('stops trying when the target is out of reach, and is done at once when past it', () => {
  const never = project(start, { ...base, added: 0 }, 100)
  assert.equal(never.reached, null)
  assert.equal(never.points.length, MAX_YEARS * 12 + 1)
  assert.equal(project({ ...start, amount: 100 }, base, 100).reached, start.date)
})

test('milestones: past ones come from the history, the rest from the projection', () => {
  const history = [{ date: '2029-06-30', amount: 260 }, { date: '2030-01-31', amount: 400 }]
  const projection = [history[1], { date: '2030-02-28', amount: 600 }]
  assert.deepEqual(milestones(history, projection, 1000).map((m) => [m.share, m.done, m.date]), [
    [0.25, true, '2029-06-30'], [0.5, false, '2030-02-28'], [0.75, false, null], [1, false, null],
  ])
})

test('yearEarlier needs a full year of history', () => {
  const history = [{ date: '2029-01-31', amount: 1 }, { date: '2029-02-28', amount: 2 }, { date: '2030-02-15', amount: 3 }]
  assert.equal(yearEarlier(history), 1)
  assert.equal(yearEarlier(history.slice(1)), null)
})
