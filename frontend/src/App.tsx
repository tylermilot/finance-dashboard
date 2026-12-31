import { SourceToggle } from './components/SourceToggle'
import { ThemeToggle } from './components/ThemeToggle'
import { DataSourceProvider } from './context/DataSourceContext'
import { CreditPanel } from './panels/CreditPanel'
import { EarningsPanel } from './panels/EarningsPanel'
import { FirePanel } from './panels/FirePanel'
import { HoldingsPanel } from './panels/HoldingsPanel'
import { InvestmentsPanel } from './panels/InvestmentsPanel'
import { LiveAccountsPanel } from './panels/LiveAccountsPanel'
import { LoansPanel } from './panels/LoansPanel'
import { NetWorthPanel } from './panels/NetWorthPanel'
import { SpendingPanel } from './panels/SpendingPanel'
import { SubscriptionsPanel } from './panels/SubscriptionsPanel'

// New panels: create one in src/panels and add it to this list.
const PANELS = [
  NetWorthPanel, InvestmentsPanel, HoldingsPanel, FirePanel, EarningsPanel, SpendingPanel, SubscriptionsPanel, CreditPanel,
  LoansPanel, LiveAccountsPanel,
]

export default function App() {
  return (
    <DataSourceProvider>
      <header className="topbar">
        <h1>Finance Dashboard</h1>
        <div className="toggles">
          <ThemeToggle />
          <SourceToggle />
        </div>
      </header>
      <main className="panels">
        {PANELS.map((PanelComponent) => (
          <PanelComponent key={PanelComponent.name} />
        ))}
      </main>
    </DataSourceProvider>
  )
}
