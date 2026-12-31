// Mirrors backend/app/services/networth.py

export type AccountType =
  | 'checking'
  | 'savings'
  | 'credit_card'
  | 'brokerage'
  | 'retirement'
  | 'crypto'
  | 'loan'

export interface AccountBalance {
  id: string
  name: string
  institution: string
  balance: number
  as_of: string
}

export interface NetWorthGroup {
  type: AccountType
  label: string
  is_liability: boolean
  total: number
  accounts: AccountBalance[]
}

export interface NetWorth {
  as_of: string | null
  net_worth: number
  total_assets: number
  total_liabilities: number
  groups: NetWorthGroup[]
}

// Mirrors backend/app/services/spending.py

export interface Amount {
  name: string
  amount: number
}

export interface CategorySpend extends Amount {
  subcategories: Amount[]
}

export interface Spending {
  period: { year: number | null; month: number | null }
  years: number[]
  months: Record<string, number[]>
  total: number
  uncategorized: number
  categories: CategorySpend[]
  color_order: string[]
  flow: Flow
}

// Mirrors backend/app/services/cashflow.py

export interface FlowNode {
  id: string
  name: string
  column: number
  amount: number
  /** A spending category's name, "Other", or income | other_income | savings | deduction | take_home | unspent. */
  color: string
  label: string
}

export interface FlowLink {
  source: string
  target: string
  amount: number
}

export interface Flow {
  nodes: FlowNode[]
  links: FlowLink[]
}

// Mirrors backend/app/services/earnings.py

export interface EarningsPeriod {
  year: number
  month: number | null
  regular: number
  bonus: number
  employer_match: number
  /** regular + bonus */
  gross: number
  take_home: number
  /** Part of gross that comes from salary estimates rather than paystubs. */
  estimated: number
  /** Part of gross that comes from a W-2: exact for the year, worked out for each month. */
  from_w2: number
}

export interface Earnings {
  year: number | null
  years: number[]
  periods: EarningsPeriod[]
  total: EarningsPeriod | null
}

// Mirrors backend/app/services/investments.py

export interface DatedAmount {
  date: string
  amount: number
}

export interface InvestmentAccount {
  id: string
  name: string
  institution: string
  as_of: string
  value: number
  /** null when no money going in is on record, so a gain can't be worked out. */
  put_in: number | null
  from_you: number
  from_employer: number
  gain: number | null
  /** Every balance on record. */
  values: DatedAmount[]
  /** Running total put in, on each day it changed. */
  put_in_history: DatedAmount[]
}

export interface Investments {
  value: number
  put_in: number
  gain: number
  /** All accounts together at each month's end, worked out from the balances on record. */
  values: DatedAmount[]
  put_in_history: DatedAmount[]
  accounts: InvestmentAccount[]
}

// Mirrors backend/app/services/subscriptions.py

export interface Subscription {
  name: string
  every: 'month' | 'year'
  /** The latest charge, or your part of it when shared. */
  price: number
  shared: boolean
  per_month: number
  paid: number
  charges: number
  /** When it was running; more than one if it was dropped and picked up again. */
  periods: { first: string; last: string }[]
  current: boolean
  next_due: string | null
  /** Due by now, but the statement that would show it isn't loaded. */
  awaiting_statement: boolean
}

export interface Subscriptions {
  per_month: number
  per_year: number
  current: Subscription[]
  previous: Subscription[]
  /** On the list, but no charge was found. */
  not_found: string[]
  /** Same amount three months running, and not on the list. */
  possible: { description: string; price: number; last: string }[]
}

// Mirrors backend/app/services/fire.py

export interface Fire {
  as_of: string | null
  invested: number
  /** The last 12 full months, which the yearly amounts cover. */
  year_from: string | null
  year_to: string | null
  yearly_spending: number
  added_by_you: number
  added_by_employer: number
  /** What all investments were worth at each month's end, then on as_of. */
  history: DatedAmount[]
}

// Mirrors backend/app/services/holdings.py

export interface HeldNow {
  symbol: string
  name: string
  kind: 'stock' | 'etf' | 'fund' | 'crypto' | 'cash' | 'other'
  quantity: number
  price: number
  value: number
  /** Part of the account's value, 0 to 1. */
  share: number
  /** null when the statement gives no cost, as for cash. */
  cost: number | null
  gain: number | null
  yearly_income: number
  /** From every statement that lists it; empty for cash. */
  values: DatedAmount[]
  costs: DatedAmount[]
}

export interface AccountHoldings {
  id: string
  name: string
  institution: string
  as_of: string
  type: AccountType
  /** Cash included. */
  value: number
  /** What cost, gain and costs are about: the holdings, or the money put into the account when they have no costs. */
  basis: 'cost' | 'put_in'
  cost: number | null
  gain: number | null
  yearly_income: number
  holdings: HeldNow[]
  values: DatedAmount[]
  costs: DatedAmount[]
}

export interface Holdings {
  accounts: AccountHoldings[]
}

export interface CardStatus {
  id: string
  name: string
  institution: string
  last_used: string | null
  last_purchase: string | null
  last_amount: number | null
  days_since: number | null
  /** A year after the last purchase. */
  use_by: string | null
  days_left: number | null
  level: 'ok' | 'soon' | 'urgent' | 'overdue' | 'unknown' | 'not_yours'
  /** The newest statement loaded; later purchases can't be seen. */
  known_until: string | null
  balance: number | null
  limit: number | null
  since: string | null
  since_known: boolean
}

export interface CreditFactor {
  name: string
  /** Percent of a FICO score. */
  weight: number
  rating: 'good' | 'okay' | 'improve' | 'unknown'
  finding: string
  action: string
}

export interface CreditScore {
  date: string
  score: number
  model: string
  source: string | null
  /** The scale this kind of score is on. */
  low: number
  high: number
  band: string | null
  /** From the last score of the same kind. */
  change: number | null
}

export interface Credit {
  score: CreditScore | null
  /** Newest first. */
  history: CreditScore[]
  /** Over the cards whose statements print a limit. */
  used: number
  limit: number
  cards: CardStatus[]
  factors: CreditFactor[]
}

export interface Loan {
  id: string
  name: string
  lender: string
  /** unknown: payments were found, but no balance has been typed in. */
  state: 'open' | 'paid_off' | 'unknown'
  balance: number | null
  as_of: string | null
  original: number | null
  rate: number | null
  payment: number | null
  paid: number
  payments: number
  last_payment: string | null
  payoff: string | null
  interest_left: number | null
}

export interface Loans {
  total: number
  monthly: number
  loans: Loan[]
  found: { description: string; paid: number; payments: number; last: string }[]
}

export interface LiveAccount {
  id: string
  name: string
  mask: string | null
  balance: number | null
  /** A statement account's id, 'new', 'skip', or null until you choose. */
  use_as: string | null
  could_be: string[]
  statements_until: string | null
}

export interface LiveConnection {
  id: string
  institution: string
  last_sync: string | null
  history_ready: boolean
  error: string | null
  needs_login: boolean
  /** The login has investment accounts that aren't allowed yet. */
  lists_investments: boolean
  accounts: LiveAccount[]
}

export interface LiveStatus {
  /** null until the Plaid keys are set up. */
  environment: 'sandbox' | 'production' | null
  logins_used: number
  logins_allowed: number
  stale: boolean
  /** Sign-in pages opened and not finished. */
  pending: string[]
  connections: LiveConnection[]
  statement_accounts: { id: string; name: string; institution: string }[]
}
