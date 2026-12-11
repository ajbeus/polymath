import type { Progress } from '../types'
import type { PolymathApi } from './index'

/** PolymathApi backed by the FastAPI service. Same shapes as the mock; no UI changes needed. */
export function httpApi(baseUrl: string): PolymathApi {
  const base = baseUrl.replace(/\/$/, '')

  async function send(path: string, init?: RequestInit): Promise<Response> {
    let res: Response
    try {
      res = await fetch(base + path, init)
    } catch {
      throw new Error(`Cannot reach the backend at ${base}. Is it running?`)
    }
    if (!res.ok) {
      const detail = await res.json().then((b) => b.detail, () => null)
      throw new Error(typeof detail === 'string' ? detail : `Backend returned ${res.status} for ${path}`)
    }
    return res
  }
  async function req<T>(path: string, init?: RequestInit): Promise<T> {
    const res = await send(path, init)
    return res.status === 204 ? (undefined as T) : ((await res.json()) as T)
  }

  /** Reads JSON lines as they arrive and returns the `field` of the final "done" line. */
  async function streamed<T>(path: string, body: unknown, field: string, onProgress?: (p: Progress) => void): Promise<T> {
    const reader = (await send(path, post(body))).body!.pipeThrough(new TextDecoderStream()).getReader()
    let buffer = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += value
      const lines = buffer.split('\n')
      buffer = lines.pop()!
      for (const line of lines) {
        const event = JSON.parse(line)
        if (event.type === 'error') throw new Error(event.detail)
        if (event.type === 'done') return event[field] as T
        onProgress?.(event as Progress)
      }
    }
    throw new Error('The connection closed before the model finished.')
  }
  const post = (body: unknown): RequestInit => ({
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

  return {
    getLenses: () => req('/lenses'),
    getDigest: (lensId) => req(`/lenses/${encodeURIComponent(lensId)}/digest`),
    ask: (r) => req('/ask', post(r)),
    answer: (r, on) => streamed('/answer', r, 'answer', on),
    explainLink: (r, on) => streamed('/links/explain', r, 'explanation', on),
    sendFeedback: (e) => req('/feedback', post(e)),
    getLinks: (lensId, limit = 3) => req(`/links?lens=${encodeURIComponent(lensId)}&limit=${limit}`),
    getMap: () => req('/map'),
    getStatus: () => req('/status'),
  }
}
