import {
  useCallback, useDeferredValue, useEffect, useMemo, useRef, useState,
} from 'react'
import { LoaderCircle, X } from 'lucide-react'
import type { CatalogData, CatalogRecord } from './types'
import {
  buildSearchContexts, parseQuery, runSearch, splitTermsForHighlight, type SearchContext,
} from './search'
import { SearchBar } from './components/SearchBar'
import { FilterSidebar } from './components/FilterSidebar'
import { ResultList } from './components/ResultList'
import { Discover } from './components/Discover'
import { RecordPanel } from './components/RecordPanel'
import { ScanViewer } from './components/ScanViewer'
import { AboutDialog } from './components/AboutDialog'

type Section = 'all' | 'main' | 'minority' | 'braille'
type Sort = 'relevance' | 'year-asc' | 'year-desc' | 'page'

function readInitialParams() {
  const params = new URLSearchParams(window.location.search)
  const num = (key: string): number | null => {
    const raw = params.get(key)
    if (!raw) return null
    const value = Number(raw)
    return Number.isFinite(value) ? value : null
  }
  const section = params.get('sec')
  const sort = params.get('sort')
  return {
    q: params.get('q') ?? '',
    cat: num('cat'),
    from: num('from'),
    to: num('to'),
    place: params.get('place'),
    pub: params.get('pub'),
    sec: (['main', 'minority', 'braille'].includes(section ?? '') ? section : 'all') as Section,
    sort: (['relevance', 'year-asc', 'year-desc', 'page'].includes(sort ?? '') ? sort : 'relevance') as Sort,
    rec: num('rec'),
    all: params.get('all') === '1',
  }
}

function buildSubtreeMap(data: CatalogData): Map<number, Set<number>> {
  const children = new Map<number | null, number[]>()
  for (const c of data.categories) {
    const key = c.parentId ?? null
    const list = children.get(key) ?? []
    list.push(c.id)
    children.set(key, list)
  }
  const memo = new Map<number, Set<number>>()
  const collect = (id: number): Set<number> => {
    const hit = memo.get(id)
    if (hit) return hit
    const set = new Set<number>([id])
    for (const child of children.get(id) ?? []) {
      for (const descendant of collect(child)) set.add(descendant)
    }
    memo.set(id, set)
    return set
  }
  for (const c of data.categories) collect(c.id)
  return memo
}

function App() {
  const initial = useMemo(readInitialParams, [])
  const [data, setData] = useState<CatalogData | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [query, setQuery] = useState(initial.q)
  const [categoryId, setCategoryId] = useState<number | null>(initial.cat)
  const [yearFrom, setYearFrom] = useState<number | null>(initial.from)
  const [yearTo, setYearTo] = useState<number | null>(initial.to)
  const [place, setPlace] = useState<string | null>(initial.place)
  const [publisher, setPublisher] = useState<string | null>(initial.pub)
  const [section, setSection] = useState<Section>(initial.sec)
  const [sort, setSort] = useState<Sort>(initial.sort)
  const [showAll, setShowAll] = useState(initial.all)
  const [selectedId, setSelectedId] = useState<number | null>(initial.rec)
  const [scanTarget, setScanTarget] = useState<{ pdfPage: number; printedPage: number } | null>(null)
  const [aboutOpen, setAboutOpen] = useState(false)
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [visible, setVisible] = useState(30)
  const firstFilterRun = useRef(true)
  const contentRef = useRef<HTMLDivElement>(null)
  const deferredQuery = useDeferredValue(query)

  useEffect(() => {
    let cancelled = false
    fetch(`${import.meta.env.BASE_URL}data/catalog.json`)
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        return response.json() as Promise<CatalogData>
      })
      .then((json) => {
        if (!cancelled) setData(json)
      })
      .catch((error: unknown) => {
        if (!cancelled) setLoadError(error instanceof Error ? error.message : '载入失败')
      })
    return () => {
      cancelled = true
    }
  }, [])

  const contexts: SearchContext[] = useMemo(() => (data ? buildSearchContexts(data) : []), [data])
  const subtreeMap = useMemo(() => (data ? buildSubtreeMap(data) : new Map<number, Set<number>>()), [data])
  const categoryById = useMemo(() => new Map((data?.categories ?? []).map((c) => [c.id, c])), [data])
  const recordById = useMemo(() => new Map((data?.records ?? []).map((r) => [r.id, r])), [data])

  const categoryPath = useCallback(
    (id: number): string => {
      const parts: string[] = []
      let current = categoryById.get(id)
      while (current) {
        parts.unshift(current.name)
        current = current.parentId != null ? categoryById.get(current.parentId) : undefined
      }
      return parts.join(' / ')
    },
    [categoryById],
  )

  const parsed = useMemo(() => parseQuery(deferredQuery), [deferredQuery])
  const highlightTerms = useMemo(() => splitTermsForHighlight(query), [query])

  const results = useMemo(() => {
    if (!data) return []
    return runSearch(contexts, {
      query: parsed,
      categoryIds: categoryId != null ? (subtreeMap.get(categoryId) ?? new Set([categoryId])) : null,
      yearFrom,
      yearTo,
      place,
      publisher,
      section,
      sort,
    })
  }, [data, contexts, parsed, categoryId, subtreeMap, yearFrom, yearTo, place, publisher, section, sort])

  const hasFilters =
    categoryId != null || yearFrom != null || yearTo != null || place != null || publisher != null || section !== 'all'
  const hasSearch = parsed.raw.length > 0 || parsed.terms.length > 0 || parsed.years.length > 0
  const isLanding = !hasSearch && !hasFilters && !showAll

  useEffect(() => {
    const params = new URLSearchParams()
    if (query.trim()) params.set('q', query.trim())
    if (categoryId != null) params.set('cat', String(categoryId))
    if (yearFrom != null) params.set('from', String(yearFrom))
    if (yearTo != null) params.set('to', String(yearTo))
    if (place) params.set('place', place)
    if (publisher) params.set('pub', publisher)
    if (section !== 'all') params.set('sec', section)
    if (sort !== 'relevance') params.set('sort', sort)
    if (showAll) params.set('all', '1')
    if (selectedId != null) params.set('rec', String(selectedId))
    const queryString = params.toString()
    window.history.replaceState(null, '', `${window.location.pathname}${queryString ? `?${queryString}` : ''}${window.location.hash}`)
  }, [query, categoryId, yearFrom, yearTo, place, publisher, section, sort, showAll, selectedId])

  useEffect(() => {
    if (firstFilterRun.current) {
      firstFilterRun.current = false
      return
    }
    setVisible(30)
    setSelectedId(null)
  }, [categoryId, yearFrom, yearTo, place, publisher, section, sort, showAll])

  useEffect(() => {
    contentRef.current?.scrollTo({ top: 0 })
  }, [selectedId, isLanding])

  const clearFilters = () => {
    setCategoryId(null)
    setYearFrom(null)
    setYearTo(null)
    setPlace(null)
    setPublisher(null)
    setSection('all')
    setShowAll(false)
  }
  const clearEverything = () => {
    setQuery('')
    clearFilters()
    setSort('relevance')
    setSelectedId(null)
  }

  const selectRecord = (record: CatalogRecord) => {
    setSelectedId(record.id)
    setScanTarget((prev) => (prev ? { pdfPage: record.pdfPage, printedPage: record.page } : null))
    setFiltersOpen(false)
  }

  const selectedRecord = selectedId != null ? (recordById.get(selectedId) ?? null) : null
  const selectedPosition = selectedRecord ? results.findIndex((r) => r.record.id === selectedRecord.id) : -1

  const stepRecord = (delta: number) => {
    if (selectedPosition < 0) return
    const next = results[selectedPosition + delta]
    if (!next) return
    const record = next.record
    setSelectedId(record.id)
    setScanTarget((prev) => (prev ? { pdfPage: record.pdfPage, printedPage: record.page } : null))
  }

  const openScan = (record: CatalogRecord) => {
    setScanTarget({ pdfPage: record.pdfPage, printedPage: record.page })
  }

  const sectionBadge = (record: CatalogRecord): string | null => {
    if (record.section === 'minority') return '少数民族文字'
    if (record.section === 'braille') return '盲文'
    return null
  }

  const chips: { label: string; onClear: () => void }[] = []
  if (query.trim()) chips.push({ label: `关键词：${query.trim()}`, onClear: () => setQuery('') })
  if (categoryId != null) chips.push({ label: categoryPath(categoryId), onClear: () => setCategoryId(null) })
  if (yearFrom != null || yearTo != null) {
    const lastYear = data?.years[data.years.length - 1]?.year ?? 1986
    chips.push({
      label: `${yearFrom ?? 1949}–${yearTo ?? lastYear} 年`,
      onClear: () => { setYearFrom(null); setYearTo(null) },
    })
  }
  if (place) chips.push({ label: `出版地：${place}`, onClear: () => setPlace(null) })
  if (publisher) chips.push({ label: `出版社：${publisher}`, onClear: () => setPublisher(null) })
  if (section !== 'all') {
    chips.push({
      label: section === 'main' ? '普通图书' : section === 'minority' ? '少数民族文字' : '盲文',
      onClear: () => setSection('all'),
    })
  }

  if (loadError) {
    return (
      <div className="load-screen">
        <div className="load-title">书目数据未能载入</div>
        <p>{loadError}</p>
        <button type="button" className="btn btn-outline" onClick={() => window.location.reload()}>重新载入</button>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="load-screen">
        <LoaderCircle className="spin" size={22} />
        <p>正在载入书目……</p>
      </div>
    )
  }

  const allActive = showAll && !hasSearch && !hasFilters && !selectedRecord
  const landingActive = !allActive

  return (
    <div className="app-wrapper">
      <header className="app-header">
        <button
          type="button"
          className="logo"
          onClick={() => {
            clearEverything()
            setScanTarget(null)
          }}
        >
          内部书目 <span className="logo-year">1949—1986</span>
        </button>
        <nav className="nav" aria-label="主导航">
          <button
            type="button"
            className={`nav-link ${landingActive ? 'active' : ''}`}
            onClick={() => {
              clearEverything()
              setScanTarget(null)
            }}
          >
            书目
          </button>
          <button
            type="button"
            className={`nav-link ${allActive ? 'active' : ''}`}
            onClick={() => {
              clearEverything()
              setShowAll(true)
            }}
          >
            全部书目
          </button>
          <button type="button" className="nav-link" onClick={() => setAboutOpen(true)}>
            数据说明
          </button>
        </nav>
        <div className="nav-right">
          <span className="nav-count">{data.meta.total.toLocaleString('zh-CN')} 种</span>
          <button type="button" className="btn btn-sm btn-outline mobile-filter-btn" onClick={() => setFiltersOpen(true)}>
            筛选
          </button>
        </div>
      </header>

      <div className="app-main">
        <div
          className={`sidebar-scrim ${filtersOpen ? 'is-open' : ''}`}
          onClick={() => setFiltersOpen(false)}
          aria-hidden="true"
        />
        <aside className={`sidebar-left search-panel ${filtersOpen ? 'is-open' : ''}`} aria-label="检索与筛选">
          <div className="sidebar-mobile-head">
            <strong>检索与筛选</strong>
            <button type="button" className="icon-btn" onClick={() => setFiltersOpen(false)} aria-label="关闭筛选">
              <X size={18} />
            </button>
          </div>
          <SearchBar value={query} onChange={setQuery} />
          <FilterSidebar
            categories={data.categories}
            selectedCategoryId={categoryId}
            onSelectCategory={(id) => {
              setCategoryId(id)
              setShowAll(false)
              setFiltersOpen(false)
            }}
            years={data.years}
            yearFrom={yearFrom}
            yearTo={yearTo}
            onYearRange={(from, to) => {
              setYearFrom(from)
              setYearTo(to)
              setShowAll(false)
            }}
            places={data.places}
            place={place}
            onPlace={(value) => {
              setPlace(value)
              setShowAll(false)
              setFiltersOpen(false)
            }}
            publishers={data.publishers}
            publisher={publisher}
            onPublisher={(value) => {
              setPublisher(value)
              setShowAll(false)
              setFiltersOpen(false)
            }}
            section={section}
            onSection={(value) => {
              setSection(value)
              setShowAll(false)
            }}
            onClearAll={clearFilters}
            hasActiveFilters={hasFilters}
          />
        </aside>

        <div className="content-center" ref={contentRef} id="main">
          {selectedRecord ? (
            <RecordPanel
              record={selectedRecord}
              categoryPath={categoryPath(selectedRecord.categoryId)}
              position={selectedPosition}
              total={results.length}
              onClose={() => setSelectedId(null)}
              onPrev={() => stepRecord(-1)}
              onNext={() => stepRecord(1)}
              onOpenScan={openScan}
            />
          ) : isLanding ? (
            <Discover
              data={data}
              onCategory={(id) => setCategoryId(id)}
              onShowAll={() => setShowAll(true)}
            />
          ) : (
            <ResultList
              results={results}
              visible={visible}
              onLoadMore={() => setVisible((v) => v + 30)}
              selectedId={selectedId}
              onSelect={selectRecord}
              categoryPath={categoryPath}
              terms={highlightTerms}
              sort={sort}
              onSort={setSort}
              onOpenScan={openScan}
              sectionLabel={sectionBadge}
              chips={chips}
              years={data.years}
              onYear={(year) => {
                if (yearFrom === year && yearTo === year) {
                  setYearFrom(null)
                  setYearTo(null)
                } else {
                  setYearFrom(year)
                  setYearTo(year)
                }
              }}
              yearFrom={yearFrom}
              yearTo={yearTo}
            />
          )}
        </div>

        <ScanViewer
          open={scanTarget != null}
          pdfPage={scanTarget?.pdfPage ?? null}
          printedPage={scanTarget?.printedPage ?? null}
          totalPages={data.meta.pdfPages}
          onClose={() => setScanTarget(null)}
        />
      </div>

      <AboutDialog open={aboutOpen} meta={data.meta} onClose={() => setAboutOpen(false)} />
    </div>
  )
}

export default App
