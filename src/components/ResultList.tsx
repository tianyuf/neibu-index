import type { SearchResult } from '../search'
import type { CatalogRecord, YearBucket } from '../types'
import { Highlight } from './Highlight'

interface Props {
  results: SearchResult[]
  visible: number
  onLoadMore: () => void
  selectedId: number | null
  onSelect: (record: CatalogRecord) => void
  categoryPath: (id: number) => string
  terms: string[]
  sort: 'relevance' | 'year-asc' | 'year-desc' | 'page'
  onSort: (sort: 'relevance' | 'year-asc' | 'year-desc' | 'page') => void
  onOpenScan: (record: CatalogRecord) => void
  sectionLabel: (record: CatalogRecord) => string | null
  chips: { label: string; onClear: () => void }[]
  years: YearBucket[]
  onYear: (year: number) => void
  yearFrom: number | null
  yearTo: number | null
}

const SORTS: { key: Props['sort']; label: string }[] = [
  { key: 'relevance', label: '相关度' },
  { key: 'year-asc', label: '年份 ↑' },
  { key: 'year-desc', label: '年份 ↓' },
  { key: 'page', label: '原书页码' },
]

export function ResultList({
  results, visible, onLoadMore, selectedId, onSelect, categoryPath, terms, sort, onSort,
  onOpenScan, sectionLabel, chips, years, onYear, yearFrom, yearTo,
}: Props) {
  const shown = results.slice(0, visible)
  const maxYear = Math.max(...years.map((y) => y.count), 1)

  return (
    <div className="results-wrap">
      {chips.length > 0 && (
        <div className="filter-chips">
          {chips.map((chip, index) => (
            <span className="filter-chip" key={`${chip.label}-${index}`}>
              {chip.label}
              <button type="button" onClick={chip.onClear} aria-label={`移除${chip.label}`}>×</button>
            </span>
          ))}
        </div>
      )}

      <div className="search-count">
        <span><b>{results.length.toLocaleString('zh-CN')}</b> 种图书</span>
        <span className="search-sort" role="group" aria-label="排序">
          <span className="search-sort__label">排序</span>
          {SORTS.map((item) => (
            <button
              key={item.key}
              type="button"
              className={sort === item.key ? 'is-current' : ''}
              onClick={() => onSort(item.key)}
              aria-pressed={sort === item.key}
            >
              {item.label}
            </button>
          ))}
        </span>
      </div>

      <details className="search-overview">
        <summary>1949—1986 · 按出版年份分布</summary>
        <div className="year-lane" role="group" aria-label="按年份筛选">
          {years.map((bucket) => {
            const active = (yearFrom == null || bucket.year >= yearFrom) && (yearTo == null || bucket.year <= yearTo)
            const exact = yearFrom === bucket.year && yearTo === bucket.year
            return (
              <button
                key={bucket.year}
                type="button"
                className={`year-lane__bar ${active ? 'in-range' : ''} ${exact ? 'is-exact' : ''}`}
                style={{ height: `${Math.max(2, (bucket.count / maxYear) * 100)}%` }}
                title={`${bucket.year} 年 · ${bucket.count.toLocaleString('zh-CN')} 种`}
                aria-label={`${bucket.year} 年，${bucket.count} 种`}
                onClick={() => onYear(bucket.year)}
              >
                {bucket.year % 5 === 0 && <span>{String(bucket.year).slice(2)}</span>}
              </button>
            )
          })}
        </div>
      </details>

      {results.length === 0 ? (
        <div className="no-results">
          <div className="empty-title">没有找到相合的书目</div>
          <p>可减少关键词，改用书名中的两三个字，或放宽左侧的年份、分类与出版机构条件。</p>
        </div>
      ) : (
        <>
          <div className="entry-list">
            {shown.map(({ record }) => {
              const extra = sectionLabel(record)
              const preview = record.notes
                ? record.notes
                : [record.place, record.extent, record.format, record.binding, record.price].filter(Boolean).join(' · ')
              return (
                <article key={record.id} className={`entry-card ${selectedId === record.id ? 'is-selected' : ''}`}>
                  <div className="entry-header">
                    <div className="entry-main">
                      <div className="entry-title">
                        <button type="button" className="link-plain" onClick={() => onSelect(record)}>
                          <Highlight text={record.title} terms={terms} />
                        </button>
                      </div>
                      {record.responsibility && (
                        <div className="entry-author">
                          <Highlight text={record.responsibility} terms={terms} />
                        </div>
                      )}
                      <div className="entry-date">
                        {[record.publisher, record.date].filter(Boolean).join(' · ') || `原书第 ${record.page} 页`}
                      </div>
                      <div className="entry-source">
                        {categoryPath(record.categoryId)} · 原书第 {record.page} 页
                      </div>
                    </div>
                    <div className="entry-actions">
                      <button
                        type="button"
                        className="btn btn-sm btn-outline"
                        onClick={() => onOpenScan(record)}
                        title={`查看原书第 ${record.page} 页`}
                      >
                        扫描
                      </button>
                      <button type="button" className="btn btn-sm btn-outline" onClick={() => onSelect(record)}>
                        详情
                      </button>
                    </div>
                  </div>
                  {preview && (
                    <div className="entry-content entry-preview">
                      <Highlight text={preview.length > 150 ? `${preview.slice(0, 150)}…` : preview} terms={terms} />
                    </div>
                  )}
                  <div className="entry-footer">
                    <span className="entry-badges">
                      {record.review && <span className="badge badge--review">待核</span>}
                      {extra && <span className="badge">{extra}</span>}
                      {!extra && <span>普通图书</span>}
                    </span>
                    <span>{[record.place, record.price].filter(Boolean).join(' · ')}</span>
                  </div>
                </article>
              )
            })}
          </div>
          {results.length > shown.length && (
            <div className="load-more">
              <button type="button" className="btn btn-outline" onClick={onLoadMore}>
                再显示 30 种 <span>已显示 {shown.length.toLocaleString('zh-CN')} / {results.length.toLocaleString('zh-CN')}</span>
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
