import { SourceToggle } from './components/SourceToggle'
import { DataSourceProvider } from './context/DataSourceContext'
import { NetWorthPanel } from './panels/NetWorthPanel'

// New panels: create one in src/panels and add it to this list.
const PANELS = [NetWorthPanel]

export default function App() {
  return (
    <DataSourceProvider>
      <header className="topbar">
        <h1>Finance Dashboard</h1>
        <SourceToggle />
      </header>
      <main className="panels">
        {PANELS.map((PanelComponent) => (
          <PanelComponent key={PanelComponent.name} />
        ))}
      </main>
    </DataSourceProvider>
  )
}
