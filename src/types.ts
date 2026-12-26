export interface CatalogMeta {
  title: string
  subtitle: string
  total: number
  catalogPages: number
  pdfPages: number
  generatedAt: string
  transcription: string
  referenceCount: number | null
  reviewed: boolean
  notes: string[]
}

export interface Category {
  id: number
  name: string
  parentId: number | null
  depth: number
  count: number
  directCount: number
  startPage: number | null
  endPage: number | null
}

export interface Facet {
  value: string
  count: number
}

export interface YearBucket {
  year: number
  count: number
}

export interface CatalogRecord {
  id: number
  title: string
  responsibility: string
  place: string
  publisher: string
  date: string
  year: number | null
  extent: string
  format: string
  binding: string
  price: string
  notes: string
  categoryId: number
  page: number
  pdfPage: number
  section: 'main' | 'minority' | 'braille'
  review: boolean
  raw: string
}

export interface CatalogData {
  meta: CatalogMeta
  categories: Category[]
  places: Facet[]
  publishers: Facet[]
  years: YearBucket[]
  records: CatalogRecord[]
}

export interface ParsedQuery {
  raw: string
  terms: string[]
  years: number[]
}
