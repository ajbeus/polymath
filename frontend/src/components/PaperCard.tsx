import type { Lens, Paper } from '../types'
import { useId, useState } from 'react'
import { authorLine, formatDate, pct, sourceLabel } from '../lib/format'
import { usePaperState } from '../hooks/usePaperState'
import { Tooltip } from './ui'

function ScoreRing({ score, lens, partial, sample, asked }: { score: number; lens: Lens; partial: boolean; sample: boolean; asked?: boolean }) {
  const r = 19
  const c = 2 * Math.PI * r
  const breakdown = lens.rubric.map((k) => `${k.label} ${Math.round(k.weight * 100)}%`).join(', ')
  return (
    <Tooltip
      align="end"
      content={
        <>
          <strong className="font-medium">Relevance score: {pct(score)}</strong>
          <br />
          {!sample && asked
            ? 'How relevant a local model judges this paper to your question. '
            : !sample && !partial
            ? 'Keyword-based score. The digest summary says how papers are ordered. Novelty, rigor and accessibility do not affect the order; numbers marked ~ are local-model estimates, unmarked ones are Claude’s. '
            : partial
            ? 'Stage-1 score from keyword rules and text matching. Novelty, rigor and accessibility have not been scored yet. '
            : `A weighted blend of the rubric scores below for this lens (${breakdown}). `}
          Higher means a closer fit to {asked && !sample ? 'the question' : 'the lens'}, not a verdict on whether the paper is correct.{sample ? ' Sample value.' : ''}
        </>
      }
    >
      <span className="relative grid size-12 place-items-center" aria-label={`Relevance ${pct(score)}`}>
        <svg viewBox="0 0 48 48" className="absolute inset-0 -rotate-90" aria-hidden>
          <circle cx="24" cy="24" r={r} fill="none" stroke="var(--rule)" strokeWidth="3" />
          <circle cx="24" cy="24" r={r} fill="none" stroke="var(--accent)" strokeWidth="3" strokeLinecap="round"
            strokeDasharray={c} strokeDashoffset={c * (1 - score)} />
        </svg>
        <span className="font-mono text-[13px] font-medium">{Math.round(score * 100)}<span className="text-[9px] text-muted">%</span></span>
      </span>
    </Tooltip>
  )
}

function RubricBars({ paper, lens }: { paper: Paper; lens: Lens }) {
  return (
    <dl className="grid grid-cols-2 gap-x-5 gap-y-2 sm:grid-cols-4">
      {lens.rubric.map((k) => {
        const v = paper.rubric[k.id]
        return (
          <div key={k.id}>
            <dt className="flex items-baseline justify-between text-[11px] text-muted">
              <Tooltip content={<><strong className="font-medium">{k.label}</strong> {paper.isSample && ` (${Math.round(k.weight * 100)}% of score)`}: {k.description}{paper.estimated?.includes(k.id)
                  ? ' Estimated by a small local model that imitates Claude; treat as rough.'
                  : !paper.isSample && k.id === 'rigor' && v !== undefined && ' Estimated by Claude from the abstract only.'}</>}>
                <span className="underline decoration-dotted underline-offset-2">{k.label}</span>
              </Tooltip>
              <span className="font-mono text-ink">{v === undefined ? 'n/a' : `${paper.estimated?.includes(k.id) ? '~' : ''}${Math.round(v * 100)}`}</span>
            </dt>
            <dd className="mt-1 h-1 overflow-hidden rounded-full bg-rule" role="img" aria-label={v === undefined ? `${k.label} not scored yet` : `${k.label} ${Math.round(v * 100)} out of 100`}>
              {v !== undefined && <div className="h-full rounded-full bg-accent" style={{ width: `${v * 100}%` }} />}
            </dd>
          </div>
        )
      })}
    </dl>
  )
}

interface Props {
  paper: Paper
  lens: Lens
  rank?: number
  /** True for question results, where the score is relevance to the question. */
  asked?: boolean
}

export function PaperCard({ paper, lens, rank, asked }: Props) {
  const { flags, toggle } = usePaperState()
  const f = flags(paper.id)

  const btn = (action: 'read' | 'skip' | 'save', label: string, pressedLabel: string) => (
    <button
      type="button"
      aria-pressed={f[action]}
      onClick={() => toggle(paper, action)}
      className={`rounded-md border px-3 py-1 text-[13px] font-medium transition-colors ${
        f[action]
          ? 'border-accent bg-accent-soft text-accent-ink'
          : 'border-rule text-ink hover:border-accent hover:bg-accent-soft'
      }`}
    >
      {f[action] ? pressedLabel : label}
    </button>
  )

  const [open, setOpen] = useState(false)
  const bodyId = useId()
  const SHORT: Record<string, string> = { relevance: 'Relevance', novelty: 'Novelty', rigor: 'Rigor', accessibility: 'Access' }

  return (
    <article
      aria-labelledby={`t-${paper.id}`}
      className={`border-t border-rule py-3 transition-opacity ${f.skip ? 'opacity-55' : ''}`}
    >
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <h3 id={`t-${paper.id}`} className="text-[15.5px] font-medium leading-snug">
            <button type="button" aria-expanded={open} aria-controls={bodyId} onClick={() => setOpen(!open)} className="rounded text-left hover:text-accent-ink">
              {rank !== undefined && <span className="mr-2 font-mono text-xs text-muted">{rank}</span>}
              {paper.title}
              <span aria-hidden className="ml-2 text-muted">{open ? '▴' : '▾'}</span>
            </button>
          </h3>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-muted">
            <span>{sourceLabel(paper.source)} · <time dateTime={paper.date}>{formatDate(paper.date)}</time></span>
            {paper.isSample && <span className="rounded border border-dashed border-warn px-1.5 text-warn">Sample</span>}
            {f.save && <span className="text-accent-ink">Saved</span>}
            {f.read && <span>Read</span>}
            {f.skip && <span>Skipped</span>}
            {lens.rubric.map((k) => {
              const v = paper.rubric[k.id]
              return (
                <span key={k.id}>
                  {SHORT[k.id] ?? k.label} <span className="font-mono text-ink">{v === undefined ? '–' : `${paper.estimated?.includes(k.id) ? '~' : ''}${Math.round(v * 100)}`}</span>
                  {paper.estimated?.includes(k.id) && <span className="sr-only"> local estimate</span>}
                  {v === undefined && <span className="sr-only"> not scored yet</span>}
                </span>
              )
            })}
          </p>
        </div>
        <ScoreRing asked={asked} score={paper.score} lens={lens} sample={paper.isSample} partial={lens.rubric.some((k) => paper.rubric[k.id] === undefined)} />
      </div>

      <div id={bodyId} hidden={!open} className="rise mt-3">
        <p className="text-[13px] text-muted">
          {authorLine(paper.authors)} · <span className="font-mono text-[11px]">{paper.id}</span>
        </p>
        <p className="mt-2 text-[14.5px] leading-relaxed">{paper.summary}</p>
        <p className="mt-2 text-[13px] text-muted">
          <span className="font-medium text-ink">Why this matched: </span>{paper.whyMatched}
        </p>
        <div className="mt-4">
          <RubricBars paper={paper} lens={lens} />
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2" role="group" aria-label={`Actions for ${paper.title}`}>
          {btn('read', 'Read', 'Marked read')}
          {btn('save', 'Save', 'Saved')}
          {btn('skip', 'Skip', 'Skipped')}
          {paper.isSample && <span className="ml-auto text-xs text-muted">No link: this paper does not exist.</span>}
          {paper.url && (
            <a
              href={paper.url}
              target="_blank"
              rel="noreferrer"
              className="ml-auto rounded-md px-2 py-1 text-[13px] font-medium text-accent-ink underline underline-offset-2 hover:bg-accent-soft"
            >
              Open on {sourceLabel(paper.source)}<span className="sr-only"> (new tab)</span> ↗
            </a>
          )}
        </div>
      </div>
    </article>
  )
}
