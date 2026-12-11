import { useCallback, useEffect, useRef, useState } from 'react'
import { api, SAMPLE_MODE } from '../api'
import { ErrorNote, SampleBadge, Skeleton } from '../components/ui'
import { useAsync } from '../hooks/useAsync'
import { formatDate, sourceLabel } from '../lib/format'
import type { AskResult, Lens, MapPoint, PaperMap } from '../types'

const HEIGHT = 560

interface View { zoom: number; x: number; y: number }
const HOME: View = { zoom: 1, x: 0, y: 0 }

function Plot({ map, lenses, hidden, found, selected, onSelect }: {
  map: PaperMap
  lenses: Lens[]
  hidden: Set<string>
  /** Paper id -> position in the search results (1 = best). */
  found: Map<string, number>
  selected: MapPoint | null
  onSelect: (p: MapPoint | null) => void
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [width, setWidth] = useState(0)
  const [view, setView] = useState<View>(HOME)
  const [hover, setHover] = useState<MapPoint | null>(null)
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null)

  useEffect(() => {
    const el = canvas.current!
    const watch = new ResizeObserver(() => setWidth(el.clientWidth))
    watch.observe(el)
    return () => watch.disconnect()
  }, [])

  const place = useCallback((p: MapPoint) => {
    const half = (Math.min(width, HEIGHT) / 2 - 16) * view.zoom
    return [width / 2 + view.x + p.x * half, HEIGHT / 2 + view.y + p.y * half] as const
  }, [width, view])

  useEffect(() => {
    const el = canvas.current!
    const ratio = window.devicePixelRatio || 1
    el.width = width * ratio
    el.height = HEIGHT * ratio
    const g = el.getContext('2d')!
    g.scale(ratio, ratio)
    const ink = getComputedStyle(el).color
    const colour = new Map(lenses.map((l) => [l.id, l.accent]))
    const shown = map.points.filter((p) => !hidden.has(p.lensId))
    g.globalAlpha = found.size ? 0.22 : 0.8
    for (const p of shown) {
      const [x, y] = place(p)
      g.fillStyle = colour.get(p.lensId) ?? ink
      g.beginPath()
      g.arc(x, y, 2.6 * Math.sqrt(view.zoom), 0, 7)
      g.fill()
    }
    g.globalAlpha = 1
    const ring = (p: MapPoint, r: number) => {
      const [x, y] = place(p)
      g.fillStyle = colour.get(p.lensId) ?? ink
      g.strokeStyle = ink
      g.lineWidth = 2
      g.beginPath()
      g.arc(x, y, r, 0, 7)
      g.fill()
      g.stroke()
      return [x, y] as const
    }
    for (const p of shown) {
      const n = found.get(p.id)
      if (n === undefined) continue
      const [x, y] = ring(p, 8)
      g.fillStyle = ink
      g.font = '600 13px system-ui'
      g.fillText(String(n), x + 11, y + 4)
    }
    if (selected) ring(selected, 7)
    if (hover) ring(hover, 6)
  }, [map, lenses, hidden, found, selected, hover, width, view, place])

  const nearest = (e: { clientX: number; clientY: number }) => {
    const box = canvas.current!.getBoundingClientRect()
    let best: MapPoint | null = null
    let bestD = 100 // 10px
    for (const p of map.points) {
      if (hidden.has(p.lensId)) continue
      const [x, y] = place(p)
      const d = (x - e.clientX + box.left) ** 2 + (y - e.clientY + box.top) ** 2
      if (d < bestD) { best = p; bestD = d }
    }
    return best
  }

  const zoomAt = useCallback((factor: number, px: number, py: number) => {
    setView((v) => {
      const zoom = Math.min(20, Math.max(1, v.zoom * factor))
      const k = zoom / v.zoom
      return zoom === 1 ? HOME : { zoom, x: px - (px - v.x) * k, y: py - (py - v.y) * k }
    })
  }, [])

  // Added by hand because React's wheel listener cannot stop the page from scrolling.
  useEffect(() => {
    const el = canvas.current!
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const box = el.getBoundingClientRect()
      zoomAt(e.deltaY < 0 ? 1.2 : 1 / 1.2, e.clientX - box.left - box.width / 2, e.clientY - box.top - box.height / 2)
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [zoomAt])

  const control = 'grid size-8 place-items-center rounded-md border border-rule bg-surface text-ink hover:border-accent'

  return (
    <div className="relative overflow-hidden rounded-lg border border-rule bg-surface">
      <canvas
        ref={canvas}
        role="img"
        aria-label={`Map of ${map.points.length} papers. Similar papers are close together. Search above to list matches as text.`}
        className="block w-full cursor-grab touch-none text-ink active:cursor-grabbing"
        style={{ height: HEIGHT }}
        onPointerDown={(e) => { drag.current = { x: e.clientX, y: e.clientY, moved: false }; e.currentTarget.setPointerCapture(e.pointerId) }}
        onPointerMove={(e) => {
          const d = drag.current
          if (!d) { setHover(nearest(e)); return }
          const dx = e.clientX - d.x
          const dy = e.clientY - d.y
          if (!d.moved && Math.hypot(dx, dy) < 4) return
          drag.current = { x: e.clientX, y: e.clientY, moved: true }
          setView((v) => ({ ...v, x: v.x + dx, y: v.y + dy }))
        }}
        onPointerUp={(e) => { if (drag.current && !drag.current.moved) onSelect(nearest(e)); drag.current = null }}
        onPointerLeave={() => setHover(null)}
      />
      {hover && (
        <p className="pointer-events-none absolute bottom-2 left-2 right-28 rounded-md border border-rule bg-paper/95 px-3 py-1.5 text-[13px]">
          {hover.title}
        </p>
      )}
      <div className="absolute bottom-2 right-2 flex gap-1">
        <button type="button" className={control} aria-label="Zoom in" onClick={() => zoomAt(1.5, 0, 0)}>+</button>
        <button type="button" className={control} aria-label="Zoom out" onClick={() => zoomAt(1 / 1.5, 0, 0)}>−</button>
        <button type="button" className={control} aria-label="Reset view" onClick={() => setView(HOME)}>⟲</button>
      </div>
    </div>
  )
}

export function MapView({ lenses }: { lenses: Lens[] }) {
  const { data: map, error, loading, reload } = useAsync(() => api.getMap(), [])
  const [hidden, setHidden] = useState<Set<string>>(new Set())
  const [selected, setSelected] = useState<MapPoint | null>(null)
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState<AskResult | null>(null)
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState<Error | null>(null)

  async function search() {
    if (!question.trim() || searching) return
    setSearching(true)
    setSearchError(null)
    try {
      setResult(await api.ask({ question: question.trim(), lensId: null }))
      setHidden(new Set())
    } catch (e) {
      setSearchError(e as Error)
    } finally {
      setSearching(false)
    }
  }

  if (error) return <ErrorNote error={error} onRetry={reload} />
  if (loading) return <Skeleton className="h-[560px] w-full" />

  const lensName = (id: string) => lenses.find((l) => l.id === id)?.shortName ?? id
  const found = new Map((result?.results ?? []).map((p, i) => [p.id, i + 1]))
  const onMap = new Set(map?.points.map((p) => p.id))

  return (
    <section aria-labelledby="map-title">
      <h1 id="map-title" className="font-serif text-3xl font-medium">Paper map</h1>
      <SampleBadge className="mt-2" />
      {!map ? (
        <p className="mt-4 rounded-lg border border-rule bg-surface p-4 text-sm">
          {SAMPLE_MODE
            ? 'The map is drawn from real paper embeddings, so it needs the backend. There is no sample version.'
            : 'No map has been computed yet. Run python -m app.papermap in the backend folder.'}
        </p>
      ) : (
        <>
          <p className="mt-2 max-w-3xl text-sm text-muted">
            {map.points.length.toLocaleString()} papers, placed so that similar abstracts sit together. Each abstract is turned into a
            384-number vector by a local model, then flattened to two dimensions with t-SNE. Scroll to zoom, drag to move, click a dot.
          </p>

          <form className="mt-4 flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); void search() }}>
            <label htmlFor="map-q" className="sr-only">Find papers on the map</label>
            <input
              id="map-q"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              maxLength={500}
              placeholder="Where does your question land? e.g. magnetic fields and instabilities"
              className="min-w-0 flex-1 rounded-md border border-rule bg-surface px-3 py-2 text-[15px] placeholder:text-muted/70"
            />
            <button type="submit" disabled={!question.trim() || searching} className="rounded-md bg-accent-ink px-4 py-2 text-sm font-medium text-paper disabled:opacity-50">
              {searching ? 'Searching…' : 'Find on map'}
            </button>
            {result && (
              <button type="button" onClick={() => setResult(null)} className="px-2 text-sm text-muted underline underline-offset-2">Clear</button>
            )}
          </form>
          {searchError && <div className="mt-3"><ErrorNote error={searchError} /></div>}

          <div className="my-3 flex flex-wrap gap-2" role="group" aria-label="Fields shown">
            {lenses.map((l) => (
              <button
                key={l.id}
                type="button"
                aria-pressed={!hidden.has(l.id)}
                onClick={() => setHidden((h) => { const n = new Set(h); if (!n.delete(l.id)) n.add(l.id); return n })}
                className={`flex items-center gap-1.5 rounded-full border border-rule px-3 py-1 text-[13px] ${hidden.has(l.id) ? 'opacity-45' : ''}`}
              >
                <span aria-hidden className="size-2.5 rounded-full" style={{ background: l.accent }} />
                {l.shortName}
              </button>
            ))}
          </div>

          <Plot map={map} lenses={lenses} hidden={hidden} found={found} selected={selected} onSelect={setSelected} />

          {selected && (
            <div className="mt-3 rounded-lg border border-rule bg-surface p-3" aria-live="polite">
              <p className="font-medium">{selected.title}</p>
              <p className="mt-1 text-[13px] text-muted">
                {lensName(selected.lensId)} · {sourceLabel(selected.source)} · {formatDate(selected.date)}
                {selected.url && (
                  <a href={selected.url} target="_blank" rel="noreferrer" className="ml-3 font-medium text-accent-ink underline underline-offset-2">
                    Open paper<span className="sr-only"> (new tab)</span> ↗
                  </a>
                )}
              </p>
            </div>
          )}

          {result && (
            <ol className="mt-3 space-y-1 text-sm" aria-label="Search matches">
              {result.results.map((p, i) => (
                <li key={p.id}>
                  <span className="mr-2 font-mono text-muted">{i + 1}</span>
                  {p.url ? <a href={p.url} target="_blank" rel="noreferrer" className="underline-offset-2 hover:underline">{p.title}</a> : p.title}
                  <span className="text-muted"> · {lensName(p.lensId)}{!onMap.has(p.id) && ' · not on the map'}</span>
                </li>
              ))}
            </ol>
          )}

          <p className="mt-4 max-w-3xl text-xs text-muted">
            How much to trust it: on average {Math.round(map.quality.tsneNeighboursKept * 100)}% of a paper’s {map.quality.k} closest
            neighbours stay neighbours on this map (a straight-line projection, PCA, keeps {Math.round(map.quality.pcaNeighboursKept * 100)}%).
            Distances between far-apart groups mean little. {Math.round(map.quality.sameLensNeighbours * 100)}% of closest neighbours
            share a field.
          </p>
        </>
      )}
    </section>
  )
}
