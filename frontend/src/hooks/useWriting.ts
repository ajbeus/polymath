import { useEffect, useState } from 'react'
import type { Progress } from '../types'

/** The text a model has written so far, and how long it has been going. */
export function useWriting() {
  const [text, setText] = useState('')
  const [since, setSince] = useState<number | null>(null)
  const [seconds, setSeconds] = useState(0)

  useEffect(() => {
    if (since === null) return
    const timer = setInterval(() => setSeconds(Math.round((Date.now() - since) / 1000)), 500)
    return () => clearInterval(timer)
  }, [since])

  return {
    text,
    seconds,
    start() { setText(''); setSeconds(0); setSince(Date.now()) },
    stop() { setSince(null) },
    add(p: Progress) {
      if (p.type === 'text') setText((t) => t + p.text)
      if (p.type === 'retry') setText('')
    },
  }
}
