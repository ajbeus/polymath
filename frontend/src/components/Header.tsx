import type { Lens } from '../types'
import { APP_NAME } from '../config/app'
import { hrefFor, type Route } from '../hooks/useRoute'
import { usePaperState } from '../hooks/usePaperState'

interface Props {
  lenses: Lens[]
  activeLensId: string
  route: Route
  theme: 'light' | 'dark'
  onToggleTheme: () => void
  onSelectLens: (id: string) => void
}

function Mark() {
  return (
    <svg viewBox="0 0 32 32" className="size-7" aria-hidden>
      <rect width="32" height="32" rx="7" fill="var(--accent)" />
      <circle cx="16" cy="16" r="7" fill="none" stroke="var(--paper)" strokeWidth="2" />
      <circle cx="16" cy="16" r="2.5" fill="var(--paper)" />
    </svg>
  )
}

export function Header({ lenses, activeLensId, route, theme, onToggleTheme, onSelectLens }: Props) {
  const { savedCount } = usePaperState()
  const navLink = (r: Route, label: string, current: boolean) => (
    <a
      href={hrefFor(r)}
      aria-current={current ? 'page' : undefined}
      className={`rounded px-2.5 py-1 text-sm ${current ? 'bg-accent-soft font-medium text-accent-ink' : 'text-muted hover:text-ink'}`}
    >
      {label}
    </a>
  )

  return (
    <header className="sticky top-0 z-20 border-b border-rule bg-paper/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 sm:px-6">
        <a href="#/digest" className="flex items-center gap-2.5 rounded">
          <Mark />
          <span className="font-serif text-2xl font-medium tracking-tight">{APP_NAME}</span>
        </a>
        <nav aria-label="Primary" className="flex gap-1">
          {navLink({ view: 'digest', lensId: activeLensId }, 'Digest', route.view === 'digest')}
          {navLink({ view: 'map' }, 'Map', route.view === 'map')}
          {navLink({ view: 'saved' }, savedCount > 0 ? `Saved (${savedCount})` : 'Saved', route.view === 'saved')}
          {navLink({ view: 'system' }, 'System', route.view === 'system')}
        </nav>

        <div className="ml-auto flex items-center gap-2">
          <label htmlFor="lens-select" className="sr-only">Lens</label>
          <span aria-hidden className="size-2.5 rounded-full bg-accent" />
          <select
            id="lens-select"
            value={route.view === 'digest' ? activeLensId : ''}
            onChange={(e) => onSelectLens(e.target.value)}
            className="max-w-[16rem] rounded-md border border-rule bg-surface px-2 py-1 text-sm text-ink"
          >
            {route.view !== 'digest' && <option value="" disabled>Choose a lens</option>}
            {lenses.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            className="grid size-8 place-items-center rounded-md border border-rule text-muted hover:text-ink"
          >
            {theme === 'dark' ? (
              <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
                <circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
              </svg>
            )}
          </button>
        </div>
      </div>

    </header>
  )
}
