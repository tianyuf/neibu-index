import { useCallback, useDeferredValue, useEffect, useMemo, useState } from 'react'
import type { CatalogData, HollisData } from './types'
import { buildSearchContexts, parseQuery, runSearch, splitTermsForHighlight } from './search'
import { SearchBar } from './components/SearchBar'
import { FilterBar } from './components/FilterBar'
import { ResultList } from './components/ResultList'

type Section = 'all' | 'main' | 'minority' | 'braille'
type Sort = 'relevance' | 'year-asc' | 'year-desc' | 'page'

const PDF_URL = './neibu_index_1949-86.pdf'

function readInitialParams() {
  const params = new URLSearchParams(window.location.search)
  const int = (key: string): number | null => {
    const raw = params.get(key)
    if (!raw) return null
    const value = Number(raw)
    return Number.isFinite(value) ? value : null
  }
  const section = params.get('sec')
  const sort = params.get('sort')
  return {
    q: params.get('q') ?? '',
    cat: int('cat'),
    from: int('from'),
    to: int('to'),
    pub: params.get('pub') ?? '',
    place: params.get('place') ?? '',
    sec: (['main', 'minority', 'braille'].includes(section ?? '') ? section : 'all') as Section,
    sort: (['relevance', 'year-asc', 'year-desc', 'page'].includes(sort ?? '') ? sort : 'relevance') as Sort,
  }
}

function buildSubtreeMap(data: CatalogData): Map<number, Set<number>> {
  const children = new Map<number | null, number[]>()
  for (const c of data.categories) {
    const list = children.get(c.parentId ?? null) ?? []
    list.push(c.id)
    children.set(c.parentId ?? null, list)
  }
  const memo = new Map<number, Set<number>>()
  const collect = (id: number): Set<number> => {
    const cached = memo.get(id)
    if (cached) return cached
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
  const [hollis, setHollis] = useState<HollisData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState(initial.q)
  const [categoryId, setCategoryId] = useState<number | null>(initial.cat)
  const [yearFrom, setYearFrom] = useState<number | null>(initial.from)
  const [yearTo, setYearTo] = useState<number | null>(initial.to)
  const [publisher, setPublisher] = useState(initial.pub)
  const [place, setPlace] = useState(initial.place)
  const [section, setSection] = useState<Section>(initial.sec)
  const [sort, setSort] = useState<Sort>(initial.sort)
  const [visible, setVisible] = useState(40)
  const deferredQuery = useDeferredValue(query)

  useEffect(() => {
    let cancelled = false
    fetch('./data/catalog.json', { cache: 'no-cache' })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        return response.json() as Promise<CatalogData>
      })
      .then((json) => {
        if (!cancelled) setData(json)
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : '载入失败')
      })
    // HOLLIS holdings are an optional enrichment; the catalog works without them.
    fetch('./data/hollis.json', { cache: 'no-cache' })
      .then((response) => (response.ok ? response.json() as Promise<HollisData> : null))
      .then((json) => {
        if (!cancelled && json) setHollis(json)
      })
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [])

  const contexts = useMemo(() => (data ? buildSearchContexts(data) : []), [data])
  const subtreeMap = useMemo(() => (data ? buildSubtreeMap(data) : new Map<number, Set<number>>()), [data])
  const categoryById = useMemo(() => new Map((data?.categories ?? []).map((c) => [c.id, c])), [data])
  const parsed = useMemo(() => parseQuery(deferredQuery), [deferredQuery])
  const terms = useMemo(() => splitTermsForHighlight(query), [query])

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

  useEffect(() => {
    const params = new URLSearchParams()
    if (query.trim()) params.set('q', query.trim())
    if (categoryId != null) params.set('cat', String(categoryId))
    if (yearFrom != null) params.set('from', String(yearFrom))
    if (yearTo != null) params.set('to', String(yearTo))
    if (publisher.trim()) params.set('pub', publisher.trim())
    if (place.trim()) params.set('place', place.trim())
    if (section !== 'all') params.set('sec', section)
    if (sort !== 'relevance') params.set('sort', sort)
    const qs = params.toString()
    window.history.replaceState(null, '', `${window.location.pathname}${qs ? `?${qs}` : ''}`)
  }, [query, categoryId, yearFrom, yearTo, publisher, place, section, sort])

  useEffect(() => {
    setVisible(40)
  }, [deferredQuery, categoryId, yearFrom, yearTo, publisher, place, section, sort])

  const hasFilters =
    categoryId != null || yearFrom != null || yearTo != null || publisher.trim() !== '' ||
    place.trim() !== '' || section !== 'all'

  const resetFilters = () => {
    setCategoryId(null)
    setYearFrom(null)
    setYearTo(null)
    setPublisher('')
    setPlace('')
    setSection('all')
  }

  if (error) {
    return (
      <div className="load-screen">
        <p className="load-screen__title">书目数据未能载入</p>
        <p>{error}</p>
        <button type="button" className="btn" onClick={() => window.location.reload()}>重新载入</button>
      </div>
    )
  }

  if (!data) {
    return <div className="load-screen"><p>正在载入书目……</p></div>
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar__inner">
          <h1 className="brand">内部发行图书总目 <span>1949—1986</span></h1>
          <span className="topbar__count">{data.meta.total.toLocaleString('zh-CN')} 种</span>
        </div>
      </header>

      <main className="page">
        <section className="search-panel" aria-label="检索与筛选">
          <SearchBar value={query} onChange={setQuery} />
          <FilterBar
            categories={data.categories}
            categoryId={categoryId}
            onCategory={setCategoryId}
            years={data.years}
            yearFrom={yearFrom}
            yearTo={yearTo}
            onYearRange={(from, to) => { setYearFrom(from); setYearTo(to) }}
            places={data.places}
            place={place}
            onPlace={setPlace}
            publishers={data.publishers}
            publisher={publisher}
            onPublisher={setPublisher}
            section={section}
            onSection={setSection}
            onReset={resetFilters}
            hasFilters={hasFilters}
          />
        </section>

        <div className="result-bar">
          <div className="result-bar__count">
            <strong>{results.length.toLocaleString('zh-CN')}</strong> 种图书
            {categoryId != null && <span>· {categoryPath(categoryId)}</span>}
            {results.length === data.meta.total && <span className="result-bar__hint">按原书分类顺序排列</span>}
          </div>
          <label className="sort">
            排序
            <select value={sort} onChange={(event) => setSort(event.target.value as Sort)} aria-label="排序方式">
              <option value="relevance">相关度</option>
              <option value="year-asc">年份（早→晚）</option>
              <option value="year-desc">年份（晚→早）</option>
              <option value="page">原书页码</option>
            </select>
          </label>
        </div>

        <ResultList
          results={results}
          visible={visible}
          onLoadMore={() => setVisible((v) => v + 40)}
          terms={terms}
          categoryPath={categoryPath}
          sectionLabel={(record) => (record.section === 'minority' ? '少数民族文字' : record.section === 'braille' ? '盲文' : null)}
          pdfUrl={PDF_URL}
          hollis={hollis?.records}
        />

        <footer className="footer">
          <p>
            据《全国内部发行图书总目（1949—1986）》（中国版本图书馆编，中华书局，1988）扫描本整理。
            检索结果供查阅线索之用，著录信息请以原书为准。
            「查找此书」会把题名带入 WorldCat、Harvard HOLLIS、Internet Archive、Google Books、HathiTrust、
            中国国家图书馆与 CALIS 联合目录，检索结果由各站提供。
            {hollis && (
              <>
                {' '}HOLLIS 馆藏为预抓取结果：已核查 {hollis.meta.checked.toLocaleString('zh-CN')} /{' '}
                {hollis.meta.totalCatalogRecords.toLocaleString('zh-CN')} 条，其中 {hollis.meta.held.toLocaleString('zh-CN')} 条查到实体馆藏、
                {(hollis.meta.recap ?? 0).toLocaleString('zh-CN')} 条为 ReCAP 共享馆藏。
              </>
            )}
          </p>
          <details className="about-data">
            <summary>关于数据与转录</summary>
            <p>{data.meta.transcription}</p>
            <ul>
              {data.meta.notes.map((note) => <li key={note}>{note}</li>)}
            </ul>
            <p>共整理 {data.meta.total.toLocaleString('zh-CN')} 条书目，数据生成于 {data.meta.generatedAt}。</p>
          </details>
        </footer>
      </main>
    </div>
  )
}

export default App
