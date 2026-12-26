import type { ReactNode } from 'react'

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

interface Props {
  text: string
  terms: string[]
}

export function Highlight({ text, terms }: Props) {
  if (!text) return null
  const usable = terms.filter((t) => t.length > 0).map(escapeRegExp)
  if (usable.length === 0) return <>{text}</>
  const pattern = new RegExp(`(${usable.join('|')})`, 'gi')
  const parts = text.split(pattern)
  const nodes: ReactNode[] = []
  parts.forEach((part, index) => {
    if (!part) return
    if (index % 2 === 1) {
      nodes.push(
        <mark key={`${index}-${part}`} className="hl">
          {part}
        </mark>,
      )
    } else {
      nodes.push(<span key={`${index}-${part}`}>{part}</span>)
    }
  })
  return <>{nodes}</>
}
