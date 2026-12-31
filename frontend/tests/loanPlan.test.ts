import assert from 'node:assert/strict'
import { test } from 'node:test'

import { leastPayment, plan, type PlannedLoan } from '../src/lib/loanPlan.ts'

const big: PlannedLoan = { id: 'big', balance: 10_000, rate: 9, payment: 200 }
const small: PlannedLoan = { id: 'small', balance: 2_000, rate: 3, payment: 100 }
const close = (a: number, b: number, by = 0.01) => assert.ok(Math.abs(a - b) < by, `${a} is not ${b}`)

test('the extra goes to the highest rate, or to the smallest balance', () => {
  const split = (s: 'interest' | 'balance') => plan([small, big], s, 500)!.loans.map((l) => [l.id, l.pay, l.extra])
  assert.deepEqual(split('interest'), [['big', 400, 200], ['small', 100, 0]])
  assert.deepEqual(split('balance'), [['small', 300, 200], ['big', 200, 0]])
})

test('highest rate first costs the least interest; smallest first closes a loan sooner', () => {
  const [rate, size, now] = [plan([small, big], 'interest', 500)!, plan([small, big], 'balance', 500)!, plan([small, big], 'interest', null)!]
  assert.ok(rate.interest < size.interest && size.interest < now.interest)
  const first = (p: typeof rate) => Math.min(...p.loans.map((l) => l.months))
  assert.ok(first(size) < first(rate))
})

test('matches the textbook: 1,000 at 12%, 340.03 a month', () => {
  const p = plan([{ id: 'a', balance: 1000, rate: 12, payment: 340.03 }], 'interest', null)!
  assert.equal(p.months, 3)
  close(p.interest, 20.07, 0.02)
})

test('a finished loan frees its payment for the next one', () => {
  const free: PlannedLoan[] = [{ id: 'a', balance: 100, rate: 0, payment: 50 }, { id: 'b', balance: 400, rate: 0, payment: 50 }]
  // 100 a month over 500 owed is five months; without moving the payment on, b alone would take eight.
  assert.equal(plan(free, 'balance', 100)!.months, 5)
  assert.equal(plan(free, 'balance', null)!.months, 8)
})

test('everything paid is what was owed plus interest, and no more than is owed is asked for', () => {
  const p = plan([small, big], 'interest', 50_000)!
  assert.equal(p.months, 1)
  close(p.loans.reduce((s, l) => s + l.pay, 0), 12_000 + p.interest)
})

test('no plan when the budget is under the expected payments', () => {
  assert.equal(leastPayment([small, big]), 300)
  assert.equal(plan([small, big], 'interest', 299), null)
  assert.ok(plan([small, big], 'interest', 300))
})

test('no plan when the interest outgrows the payment', () => {
  assert.equal(plan([{ id: 'a', balance: 100_000, rate: 12, payment: 500 }], 'interest', null), null)
})
