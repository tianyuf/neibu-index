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

export interface HollisHolding {
  library: string
  location: string
  callNumber: string
  status: string
}

export interface HollisHoldingDetail {
  library: string
  location: string
  callNumber: string
  status: string
  availabilityStatement: string
  holdings: string[]
}

export interface HollisMatch {
  hollisId: string
  title: string
  chineseTitle: string
  creator: string
  publisher: string
  year: string
  url: string
  source?: string
  recap?: boolean
  deliveryCategory?: string
  availability?: string
  holdingDetails?: HollisHoldingDetail[]
  holdings: HollisHolding[]
}

export interface HollisRecord {
  status: 'held' | 'recap' | 'listed' | 'not_found' | 'error'
  query: string
  checkedAt: string
  error?: string
  matches: HollisMatch[]
}

export interface HollisData {
  meta: {
    source: string
    scrapedAt: string
    totalCatalogRecords: number
    checked: number
    held: number
    recap: number
    listed: number
    notFound: number
    errors: number
    complete: boolean
  }
  records: Record<string, HollisRecord>
}
