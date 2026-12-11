import { useEffect, useState } from 'react'
import { api } from '../api'
import { useWriting } from '../hooks/useWriting'
import type { Answer, AnswerWriter } from '../types'
import { ErrorNote } from './ui'

const WRITERS: Array<{ id: AnswerWriter; label: string; wait: string }> = [
  { id: 'local', label: 'Answer with the local model', wait: 'An open model on this laptop is reading the five abstracts; words appear after about half a minute.' },
  { id: 'claude', label: 'Answer with Claude', wait: 'Claude is reading the five abstracts…' },
]

function Cited({ answer, onRewrite }: { answer: Answer; onRewrite?: () => void }) {
  const [open, setOpen] = useState<number | null>(null)
  return (
    <div className="rounded-lg border border-rule bg-surface p-4">
      <p className="font-mono text-[11px] uppercase tracking-wider text-muted">
        Written by {answer.model} · {answer.saved ? 'saved earlier' : `${Math.round(answer.tookMs / 1000)} s`} · experimental
      </p>
      <div className="mt-2 space-y-1.5 text-[15px] leading-relaxed">
        {answer.sentences.map((s, i) => (
          <div key={i}>
            <p>
              {s.text}{' '}
              {s.evidence.length === 0 ? (
                <span className="rounded border border-dashed border-warn px-1.5 text-xs text-warn">no citation</span>
              ) : (
                <button
                  type="button"
                  aria-expanded={open === i}
                  onClick={() => setOpen(open === i ? null : i)}
                  className="rounded font-mono text-[13px] font-medium text-accent-ink underline underline-offset-2"
                >
                  [{s.evidence.map((e) => e.source).join(', ')}]<span className="sr-only"> show where this comes from</span>
                </button>
              )}
            </p>
            {open === i && s.evidence.map((e) => (
              <blockquote key={e.source} className="my-1 border-l-2 border-accent pl-3 text-[13.5px] text-muted">
                <span className="font-mono">[{e.source}]</span> closest sentence in that abstract: “{e.sentence}”
              </blockquote>
            ))}
          </div>
        ))}
      </div>
      <ol className="mt-3 space-y-0.5 border-t border-rule pt-2 text-[13px] text-muted">
        {answer.sources.map((s) => (
          <li key={s.id}>
            <span className="mr-1.5 font-mono">[{s.n}]</span>
            {s.url ? <a href={s.url} target="_blank" rel="noreferrer" className="underline-offset-2 hover:underline">{s.title}</a> : s.title}
          </li>
        ))}
      </ol>
      <p className="mt-2 text-xs text-muted">
        Citations can only point at these retrieved papers
        {answer.invalidCitations > 0 && ` (${answer.invalidCitations} that did not were removed)`}. Click a number to check the claim:
        a citation does not guarantee the model read the paper correctly.
      </p>
      {onRewrite && answer.saved && (
        <button type="button" onClick={onRewrite} className="mt-2 text-[13px] font-medium text-accent-ink underline underline-offset-2">
          Watch it write this again
        </button>
      )}
    </div>
  )
}

export function AnswerPanel({ question, lensId }: { question: string; lensId: string | null }) {
  const [answers, setAnswers] = useState<Partial<Record<AnswerWriter, Answer>>>({})
  const [busy, setBusy] = useState<AnswerWriter | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [reading, setReading] = useState<Answer['sources']>([])
  const writing = useWriting()

  useEffect(() => { setAnswers({}); setError(null) }, [question, lensId])

  async function write(writer: AnswerWriter, fresh = false) {
    setBusy(writer)
    setError(null)
    setReading([])
    writing.start()
    if (fresh) setAnswers((all) => ({ ...all, [writer]: undefined }))
    try {
      const a = await api.answer({ question, lensId, writer, fresh }, (p) => {
        if (p.type === 'sources') setReading(p.sources)
        else writing.add(p)
      })
      setAnswers((all) => ({ ...all, [writer]: a }))
    } catch (e) {
      setError(e as Error)
    } finally {
      writing.stop()
      setBusy(null)
    }
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {WRITERS.filter((w) => !answers[w.id] && busy !== w.id).map((w) => (
          <button
            key={w.id}
            type="button"
            disabled={busy !== null}
            onClick={() => void write(w.id)}
            className="rounded-md border border-accent px-3 py-1.5 text-sm font-medium text-accent-ink hover:bg-accent-soft disabled:opacity-50"
          >
            {w.label}
          </button>
        ))}
      </div>
      {busy && (
        <div className="rounded-lg border border-dashed border-accent bg-surface p-4">
          <p role="status" className="text-sm text-muted">{WRITERS.find((w) => w.id === busy)!.wait}</p>
          <p aria-hidden className="mt-1 font-mono text-[11px] text-muted">{writing.seconds} s</p>
          {writing.text
            ? <p aria-hidden className="mt-2 text-[15px] leading-relaxed">{writing.text}<span className="animate-pulse">▍</span></p>
            : (
              <ol className="mt-2 space-y-0.5 text-[13px] text-muted">
                {reading.map((s) => <li key={s.id}><span className="mr-1.5 font-mono">[{s.n}]</span>{s.title}</li>)}
              </ol>
            )}
        </div>
      )}
      <div aria-live="polite" className="space-y-3">
        {error && <ErrorNote error={error} />}
        {WRITERS.map((w) => answers[w.id] && (
          <Cited key={w.id} answer={answers[w.id]!} onRewrite={w.id === 'local' && !busy ? () => void write('local', true) : undefined} />
        ))}
      </div>
    </div>
  )
}
