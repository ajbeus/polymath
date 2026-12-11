import { useState } from 'react'
import { api, SAMPLE_MODE } from '../api'
import { useAsync } from '../hooks/useAsync'
import { hrefFor } from '../hooks/useRoute'
import { useWriting } from '../hooks/useWriting'
import type { AnswerWriter, Explanation, Lens } from '../types'
import { sourceLabel } from '../lib/format'
import { ErrorNote, SampleBadge, Skeleton } from './ui'

function Explain({ paperIds }: { paperIds: string[] }) {
  const [result, setResult] = useState<Explanation | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<Error | null>(null)
  const writing = useWriting()

  async function run(writer: AnswerWriter, fresh = false) {
    setBusy(true)
    setError(null)
    setResult(null)
    writing.start()
    try {
      setResult(await api.explainLink({ paperIds, writer, fresh }, writing.add))
    } catch (e) {
      setError(e as Error)
    } finally {
      writing.stop()
      setBusy(false)
    }
  }

  const button = 'rounded-md border border-accent px-3 py-1 text-[13px] font-medium text-accent-ink hover:bg-accent-soft'

  return (
    <div className="mt-3">
      {!busy && !result && (
        <div className="flex flex-wrap gap-2">
          <button type="button" className={button} onClick={() => void run('local')}>Why are these related? (local model)</button>
          <button type="button" className={button} onClick={() => void run('claude')}>Ask Claude</button>
        </div>
      )}
      {busy && (
        <div className="rounded-md border border-dashed border-accent p-3 text-[14px]">
          <p role="status" className="text-[13px] text-muted">Reading both abstracts… <span aria-hidden className="font-mono">{writing.seconds} s</span></p>
          {writing.text && <p aria-hidden className="mt-1 leading-relaxed">{writing.text}<span className="animate-pulse">▍</span></p>}
        </div>
      )}
      <div aria-live="polite">
        {error && <ErrorNote error={error} onRetry={() => void run('local')} />}
        {result && (
          <div className="rounded-md border border-rule p-3">
            <p className="text-[14px] leading-relaxed">{result.text}</p>
            <p className="mt-1 text-xs text-muted">
              {result.model}’s reading of the two abstracts · not checked{result.saved && ' · saved earlier'}
            </p>
            <div className="mt-1 flex gap-3 text-[13px] font-medium text-accent-ink">
              {result.writer === 'local' && result.saved && (
                <button type="button" className="underline underline-offset-2" onClick={() => void run('local', true)}>Watch it write this again</button>
              )}
              <button type="button" className="underline underline-offset-2" onClick={() => void run(result.writer === 'local' ? 'claude' : 'local')}>
                {result.writer === 'local' ? 'Compare with Claude' : 'Compare with the local model'}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

export function LinksPanel({ lens, lenses }: { lens: Lens; lenses: Lens[] }) {
  const { data, loading, error, reload } = useAsync(() => api.getLinks(lens.id, 5), [lens.id])
  const lensById = (id: string) => lenses.find((l) => l.id === id)

  return (
    <section aria-labelledby="links-h" className="rounded-lg border border-rule bg-surface p-4">
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-muted">Cross-lens</p>
          <h2 id="links-h" className="font-serif text-xl font-medium leading-tight">{SAMPLE_MODE ? 'Same method, different field' : 'Similar work in other fields'}</h2>
        </div>
        <SampleBadge />
      </div>

      {loading && <div className="space-y-3" aria-busy><Skeleton className="h-4 w-3/4" /><Skeleton className="h-12 w-full" /><Skeleton className="h-4 w-2/3" /></div>}
      {error && <ErrorNote error={error} onRetry={reload} />}
      {data && data.length === 0 && (
        <p className="text-sm text-muted">{SAMPLE_MODE ? 'No sample links involve this lens.' : 'No similar recent papers in other lenses.'}</p>
      )}
      {data && (
        <ul className="space-y-5">
          {data.map((link) => (
            <li key={link.id} className="rise border-t border-rule pt-4 first:border-t-0 first:pt-0">
              <div className="flex flex-wrap items-center gap-1.5">
                {link.lensIds.map((id, i) => {
                  const l = lensById(id)
                  return (
                    <span key={id} className="flex items-center gap-1.5">
                      {i > 0 && <span aria-hidden className="text-muted">↔</span>}
                      <a href={hrefFor({ view: 'digest', lensId: id })} className="flex items-center gap-1 rounded-full border border-rule px-2 py-0.5 text-xs hover:bg-accent-soft">
                        <span aria-hidden className="size-2 rounded-full" style={{ background: l?.accent }} />
                        {l?.shortName ?? id}
                      </a>
                    </span>
                  )
                })}
              </div>
              <h3 className="mt-2 font-serif text-[17px] font-medium leading-snug">{link.method}</h3>
              <p className="mt-1 text-[13px] leading-relaxed text-muted">{link.explanation}</p>
              <ul className="mt-2 space-y-1.5">
                {link.papers.map((p) => (
                  <li key={p.id} className="text-[13px] leading-snug">
                    <span className="font-mono text-[10px] uppercase tracking-wider text-accent-ink">{sourceLabel(p.source)}</span>{' '}
                    {p.url && !p.isSample ? (
                      <a href={p.url} target="_blank" rel="noreferrer" className="text-accent-ink underline underline-offset-2 hover:bg-accent-soft">
                        {p.title}<span className="sr-only"> (new tab)</span> ↗
                      </a>
                    ) : p.title}
                  </li>
                ))}
              </ul>
              {!link.isSample && <Explain paperIds={link.papers.map((p) => p.id)} />}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
