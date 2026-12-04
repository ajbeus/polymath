import { useState } from 'react'
import { api } from '../api'
import { AskPanel } from '../components/AskPanel'
import { LensAbout } from '../components/LensAbout'
import { LinksPanel } from '../components/LinksPanel'
import { PaperCard } from '../components/PaperCard'
import { ErrorNote, PaperSkeleton, SampleBadge } from '../components/ui'
import { useAsync } from '../hooks/useAsync'
import { formatDate, formatDateTime } from '../lib/format'
import type { Lens } from '../types'

const TABS = [['papers', 'Papers'], ['links', 'Related fields'], ['about', 'How scoring works']] as const
type Tab = (typeof TABS)[number][0]

export function DigestView({ lens, lenses }: { lens: Lens; lenses: Lens[] }) {
  const { data: digest, loading, error, reload } = useAsync(() => api.getDigest(lens.id), [lens.id])
  const [tab, setTab] = useState<Tab>('papers')

  return (
    <div className="mx-auto max-w-3xl">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="font-serif text-3xl font-medium leading-tight">{lens.name}</h1>
        <SampleBadge />
      </div>
      <p className="mt-1 text-sm text-muted">{lens.description}</p>

      <AskPanel key={lens.id} lens={lens} lenses={lenses} />

      <div className="mt-8 flex flex-wrap gap-1 border-b border-rule pb-2" role="group" aria-label="Digest sections">
        {TABS.map(([id, label]) => (
          <button
            key={id}
            type="button"
            aria-pressed={tab === id}
            onClick={() => setTab(id)}
            className={`rounded px-2.5 py-1 text-sm ${tab === id ? 'bg-accent-soft font-medium text-accent-ink' : 'text-muted hover:text-ink'}`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'links' && <div className="mt-4"><LinksPanel lens={lens} lenses={lenses} /></div>}
      {tab === 'about' && <div className="mt-4"><LensAbout lens={lens} /></div>}

      <div hidden={tab !== 'papers'} aria-busy={loading}>
        {error && <div className="mt-4"><ErrorNote error={error} onRetry={reload} /></div>}
        {loading && <div className="mt-4 space-y-4"><PaperSkeleton /><PaperSkeleton /></div>}
        {digest && (
          <div className="rise">
            <p className="mt-3 text-sm text-muted">Week of {formatDate(digest.weekOf)}. {digest.summary}</p>
            <p className="mt-1 text-sm text-muted">
              {digest.sinceLastVisit.text} New: {digest.sinceLastVisit.newPapers} · Re-ranked: {digest.sinceLastVisit.reranked} · Generated {formatDateTime(digest.generatedAt)}
            </p>

            <h2 className="mb-1 mt-6 text-sm font-medium text-accent-ink">Top picks</h2>
            {digest.recommended.map((p, i) => <PaperCard key={p.id} paper={p} lens={lens} rank={i + 1} />)}
            {digest.recommended.length === 0 && <p className="border-t border-rule py-3 text-sm text-muted">Nothing to recommend this week.</p>}

            {digest.others.length > 0 && (
              <>
                <h2 className="mb-1 mt-8 text-sm font-medium text-accent-ink">Also this week ({digest.others.length})</h2>
                {digest.others.map((p) => <PaperCard key={p.id} paper={p} lens={lens} />)}
              </>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
