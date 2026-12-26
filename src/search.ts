import type { CatalogData, CatalogRecord, ParsedQuery } from './types'

/** Normalize text for matching: width, case, whitespace and punctuation. */
export function normalizeText(input: string): string {
  return input
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[\s\u3000]+/g, '')
    .replace(/[\p{P}\p{S}]+/gu, '')
}

export function parseQuery(raw: string): ParsedQuery {
  const cleaned = raw.trim()
  if (!cleaned) return { raw: '', terms: [], years: [] }

  const terms: string[] = []
  const phrasePattern = /"([^"]+)"|“([^”]+)”/g
  let rest = cleaned
  let match: RegExpExecArray | null
  while ((match = phrasePattern.exec(cleaned))) {
    const term = normalizeText(match[1] ?? match[2] ?? '')
    if (term) terms.push(term)
  }
  rest = cleaned.replace(phrasePattern, ' ')

  for (const token of rest.split(/\s+/)) {
    const term = normalizeText(token)
    if (term) terms.push(term)
  }

  const years = Array.from(cleaned.matchAll(/(?:19[4-8]\d)(?!\d)/g))
    .map((m) => Number(m[0]))
    .filter((y) => y >= 1949 && y <= 1986)

  return { raw: cleaned, terms: Array.from(new Set(terms)), years: Array.from(new Set(years)) }
}

export function buildHaystack(record: CatalogRecord, categoryText: string): string {
  return normalizeText(
    [
      record.title,
      record.responsibility,
      record.place,
      record.publisher,
      record.date,
      record.extent,
      record.format,
      record.binding,
      record.price,
      record.notes,
      categoryText,
      String(record.year ?? ''),
    ].join(' '),
  )
}

export interface SearchContext {
  record: CatalogRecord
  categoryText: string
  haystack: string
  titleNorm: string
  responsibilityNorm: string
  publisherNorm: string
  categoryNorm: string
  notesNorm: string
  titleLength: number
}

export function buildSearchContexts(data: CatalogData): SearchContext[] {
  const byId = new Map(data.categories.map((c) => [c.id, c]))
  const pathCache = new Map<number, string>()
  const pathOf = (id: number): string => {
    const hit = pathCache.get(id)
    if (hit !== undefined) return hit
    const parts: string[] = []
    let current = byId.get(id)
    while (current) {
      parts.unshift(current.name)
      current = current.parentId != null ? byId.get(current.parentId) : undefined
    }
    const text = parts.join(' / ')
    pathCache.set(id, text)
    return text
  }

  return data.records.map((record) => {
    const categoryText = pathOf(record.categoryId)
    return {
      record,
      categoryText,
      haystack: buildHaystack(record, categoryText),
      titleNorm: normalizeText(record.title),
      responsibilityNorm: normalizeText(record.responsibility),
      publisherNorm: normalizeText(record.publisher),
      categoryNorm: normalizeText(categoryText),
      notesNorm: normalizeText(record.notes),
      titleLength: normalizeText(record.title).length,
    }
  })
}

export interface SearchOptions {
  query: ParsedQuery
  categoryIds: Set<number> | null
  yearFrom: number | null
  yearTo: number | null
  place: string | null
  publisher: string | null
  section: 'all' | 'main' | 'minority' | 'braille'
  sort: 'relevance' | 'year-asc' | 'year-desc' | 'page'
}

export interface SearchResult {
  record: CatalogRecord
  score: number
}

export function runSearch(contexts: SearchContext[], options: SearchOptions): SearchResult[] {
  const { query, categoryIds, yearFrom, yearTo, place, publisher, section, sort } = options
  const terms = query.terms
  const joined = terms.join('')
  const out: SearchResult[] = []

  for (const ctx of contexts) {
    const r = ctx.record
    if (categoryIds && !categoryIds.has(r.categoryId)) continue
    if (yearFrom != null && (r.year == null || r.year < yearFrom)) continue
    if (yearTo != null && (r.year == null || r.year > yearTo)) continue
    if (place && !normalizeText(r.place).includes(normalizeText(place))) continue
    if (publisher && !normalizeText(r.publisher).includes(normalizeText(publisher))) continue
    if (section !== 'all' && r.section !== section) continue

    let score = 0
    let matched = true
    for (const term of terms) {
      if (!ctx.haystack.includes(term)) {
        matched = false
        break
      }
      if (ctx.titleNorm === term) score += 120
      else if (ctx.titleNorm.startsWith(term)) score += 32
      else if (ctx.titleNorm.includes(term)) score += 18
      if (ctx.responsibilityNorm.includes(term)) score += 5
      if (ctx.publisherNorm.includes(term)) score += 3
      if (ctx.categoryNorm.includes(term)) score += 2
      if (ctx.notesNorm.includes(term)) score += 1
    }
    if (!matched) continue

    if (joined && ctx.titleNorm === joined) score += 80
    for (const y of query.years) {
      if (r.year === y) score += 8
    }
    if (terms.length > 0) {
      score -= Math.min(ctx.titleLength, 80) * 0.02
    } else {
      // Unfiltered browsing order: stable catalog order.
      score = -r.id
    }
    out.push({ record: r, score })
  }

  const cmp = (a: SearchResult, b: SearchResult): number => {
    switch (sort) {
      case 'year-asc':
        return (a.record.year ?? 9999) - (b.record.year ?? 9999) || a.record.id - b.record.id
      case 'year-desc':
        return (b.record.year ?? 0) - (a.record.year ?? 0) || a.record.id - b.record.id
      case 'page':
        return a.record.pdfPage - b.record.pdfPage || a.record.id - b.record.id
      default:
        if (terms.length === 0) return a.record.id - b.record.id
        return b.score - a.score || a.record.id - b.record.id
    }
  }
  out.sort(cmp)
  return out
}

export function splitTermsForHighlight(raw: string): string[] {
  const terms: string[] = []
  const cleaned = raw.replace(/["“”]/g, ' ').trim()
  for (const token of cleaned.split(/\s+/)) {
    const t = token.trim()
    if (t.length >= 1) terms.push(t)
  }
  return terms.sort((a, b) => b.length - a.length)
}
