import type { NetWorth, NetWorthGroup } from '../api/types'
import { useApi } from '../api/useApi'
import { Panel } from '../components/Panel'
import { formatDate, formatMoney } from '../lib/format'

export function NetWorthPanel() {
  const state = useApi<NetWorth>('/api/net-worth')

  return (
    <Panel title="Net worth" state={state}>
      {(data) =>
        data.groups.length === 0 ? (
          <p className="muted">No accounts loaded yet for this data source.</p>
        ) : (
          <>
            <div className="headline">
              <div>
                <div className="big">{formatMoney(data.net_worth)}</div>
                {data.as_of && <div className="muted">as of {formatDate(data.as_of)}</div>}
              </div>
              <dl className="totals">
                <dt>Assets</dt>
                <dd className="positive">{formatMoney(data.total_assets)}</dd>
                <dt>Debts</dt>
                <dd className="negative">−{formatMoney(data.total_liabilities)}</dd>
              </dl>
            </div>
            <div className="groups">
              {data.groups.map((group) => (
                <GroupCard key={group.type} group={group} />
              ))}
            </div>
          </>
        )
      }
    </Panel>
  )
}

function GroupCard({ group }: { group: NetWorthGroup }) {
  const sign = group.is_liability ? '−' : ''
  return (
    <div className={`group ${group.is_liability ? 'liability' : ''}`}>
      <div className="group-head">
        <span>{group.label}</span>
        <span>
          {sign}
          {formatMoney(group.total)}
        </span>
      </div>
      <ul>
        {group.accounts.map((a) => (
          <li key={a.id}>
            <span>
              {a.name} <span className="muted">· {a.institution}</span>
            </span>
            <span>
              {sign}
              {formatMoney(a.balance)}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
