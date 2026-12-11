// Shared domain types. The future Python backend should emit JSON matching these shapes.

export type SourceId = 'arxiv' | 'pubmed' | 'biorxiv'
export type BuildId = 'showcase' | 'full'

export interface RubricCriterion {
  /** Stable key, used as the key in Paper.rubric. */
  id: string
  label: string
  /** Weights within one lens should sum to 1. */
  weight: number
  /** Lens-specific plain-language definition, shown in tooltips. */
  description: string
}

export interface Lens {
  id: string
  name: string
  /** Short name for the toggle. */
  shortName: string
  description: string
  sources: SourceId[]
  keywords: string[]
  /** Example questions for the Ask box. */
  askExamples: string[]
  rubric: RubricCriterion[]
  /** Hex colour. Used for the page accent while this lens is active. */
  accent: string
  /** Which builds include this lens. */
  builds: BuildId[]
  order: number
}

export interface Paper {
  id: string
  lensId: string
  title: string
  authors: string[]
  source: SourceId
  /** ISO date (YYYY-MM-DD). */
  date: string
  /** 0..1 overall relevance, shown as a percentage. */
  score: number
  summary: string
  whyMatched: string
  /** criterion id -> 0..1. A criterion that has not been scored yet is absent (the real backend only scores relevance so far). */
  rubric: Record<string, number | undefined>
  /** Rubric ids estimated by the local model rather than by Claude. */
  estimated?: string[]
  /** Only set for real papers; sample papers never carry a URL. */
  url?: string
  /** True for placeholder papers. The UI surfaces this on the card. */
  isSample: boolean
}

export interface Digest {
  lensId: string
  /** ISO date of the Monday that starts the digest week. */
  weekOf: string
  generatedAt: string
  summary: string
  sinceLastVisit: { text: string; newPapers: number; reranked: number }
  recommended: Paper[]
  /** Everything else scored this week, highest first. */
  others: Paper[]
  isSample: boolean
}

export interface AskRequest {
  question: string
  /** null searches across every lens in the current build. */
  lensId: string | null
}

export interface AskResult {
  question: string
  lensId: string | null
  results: Paper[]
  tookMs: number
  note: string
  isSample: boolean
}

export interface CrossLensLink {
  id: string
  /** The shared method or idea. */
  method: string
  explanation: string
  lensIds: string[]
  papers: Array<Pick<Paper, 'id' | 'lensId' | 'title' | 'source' | 'date' | 'isSample' | 'url'>>
  strength: number
  isSample: boolean
}

export type FeedbackAction = 'read' | 'skip' | 'save'

export interface FeedbackEvent {
  paperId: string
  lensId: string
  action: FeedbackAction
  /** false means the action was undone. */
  active: boolean
  at: string
}

export interface SourceStatus {
  source: SourceId
  indexed: number
  addedLast24h: number
  lastIngestAt: string | null
  state: 'ok' | 'delayed' | 'error'
}

export interface SystemStatus {
  isSample: boolean
  lastIngestAt: string | null
  nextIngestAt: string | null
  sources: SourceStatus[]
  perLens: Array<{ lensId: string; indexed: number }>
  /** null until the evaluation harness exists. */
  evaluation: {
    k: number
    precisionAtK: number
    ndcg: number
    citationValidity: number
    coverage: { polymath: number; generalChatbot: number }
    labeledQueries: number
    lastRunAt: string
  } | null
  cost: {
    budgetUsdPerDay: number
    days: Array<{ date: string; usd: number; tokensIn: number; tokensOut: number }>
  }
}

export interface MapPoint {
  id: string
  /** -1..1 on both axes. Only distances between nearby points mean anything. */
  x: number
  y: number
  lensId: string
  title: string
  url?: string
  source: SourceId
  date: string
}

export interface PaperMap {
  builtAt: string
  quality: { k: number; tsneNeighboursKept: number; pcaNeighboursKept: number; sameLensNeighbours: number }
  points: MapPoint[]
}

export type AnswerWriter = 'local' | 'claude'

export interface AnswerRequest {
  question: string
  lensId: string | null
  writer: AnswerWriter
  /** Write again instead of using a saved answer (local writer only). */
  fresh?: boolean
}

export interface ExplainRequest {
  paperIds: string[]
  writer: AnswerWriter
  fresh?: boolean
}

export interface Explanation {
  text: string
  writer: AnswerWriter
  model: string
  tookMs: number
  saved: boolean
}

/** What arrives while a model is still writing. */
export type Progress =
  | { type: 'sources'; sources: Answer['sources'] }
  | { type: 'text'; text: string }
  | { type: 'retry' }

export interface Answer {
  question: string
  writer: AnswerWriter
  model: string
  /** `evidence` is empty for a sentence with no citation. */
  sentences: Array<{ text: string; evidence: Array<{ source: number; sentence: string }> }>
  sources: Array<{ n: number; id: string; lensId: string; title: string; url?: string; source: SourceId; date: string }>
  invalidCitations: number
  tookMs: number
  saved: boolean
}
