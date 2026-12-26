import type { Category, Facet, YearBucket } from '../types'

interface Props {
  categories: Category[]
  categoryId: number | null
  onCategory: (id: number | null) => void
  years: YearBucket[]
  yearFrom: number | null
  yearTo: number | null
  onYearRange: (from: number | null, to: number | null) => void
  places: Facet[]
  place: string
  onPlace: (value: string) => void
  publishers: Facet[]
  publisher: string
  onPublisher: (value: string) => void
  section: 'all' | 'main' | 'minority' | 'braille'
  onSection: (value: 'all' | 'main' | 'minority' | 'braille') => void
  onReset: () => void
  hasFilters: boolean
}

const SECTIONS: { value: Props['section']; label: string }[] = [
  { value: 'all', label: '全部' },
  { value: 'main', label: '普通图书' },
  { value: 'minority', label: '少数民族文字' },
  { value: 'braille', label: '盲文' },
]

export function FilterBar({
  categories, categoryId, onCategory, years, yearFrom, yearTo, onYearRange,
  places, place, onPlace, publishers, publisher, onPublisher, section, onSection, onReset, hasFilters,
}: Props) {
  const roots = categories.filter((c) => c.parentId == null).sort((a, b) => a.id - b.id)
  const current = categoryId != null ? categories.find((c) => c.id === categoryId) : undefined
  const rootId = current ? (current.parentId ?? current.id) : null
  const children = rootId != null ? categories.filter((c) => c.parentId === rootId) : []
  const yearValues = years.map((y) => y.year)

  return (
    <div className="filters">
      <div className="filter-field">
        <label htmlFor="filter-cat">分类</label>
        <select
          id="filter-cat"
          value={rootId ?? ''}
          onChange={(event) => onCategory(event.target.value ? Number(event.target.value) : null)}
        >
          <option value="">全部分类</option>
          {roots.map((root) => (
            <option key={root.id} value={root.id}>
              {root.name}（{root.count.toLocaleString('zh-CN')}）
            </option>
          ))}
        </select>
      </div>

      <div className="filter-field">
        <label htmlFor="filter-subcat">子目</label>
        <select
          id="filter-subcat"
          value={current?.parentId != null ? current.id : ''}
          disabled={rootId == null || children.length === 0}
          onChange={(event) => onCategory(event.target.value ? Number(event.target.value) : rootId)}
        >
          <option value="">全部子目</option>
          {children.map((child) => (
            <option key={child.id} value={child.id}>
              {child.name}（{child.count.toLocaleString('zh-CN')}）
            </option>
          ))}
        </select>
      </div>

      <div className="filter-field filter-field--year">
        <label htmlFor="filter-from">出版年</label>
        <div className="year-range">
          <select
            id="filter-from"
            value={yearFrom ?? ''}
            onChange={(event) => {
              const value = event.target.value ? Number(event.target.value) : null
              onYearRange(value, yearTo != null && value != null && value > yearTo ? value : yearTo)
            }}
          >
            <option value="">不限</option>
            {yearValues.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
          <span>—</span>
          <select
            value={yearTo ?? ''}
            aria-label="结束年份"
            onChange={(event) => {
              const value = event.target.value ? Number(event.target.value) : null
              onYearRange(yearFrom != null && value != null && value < yearFrom ? value : yearFrom, value)
            }}
          >
            <option value="">不限</option>
            {yearValues.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </div>
      </div>

      <div className="filter-field">
        <label htmlFor="filter-publisher">出版社</label>
        <input
          id="filter-publisher"
          type="search"
          list="publisher-options"
          value={publisher}
          onChange={(event) => onPublisher(event.target.value)}
          placeholder="全部出版社"
          autoComplete="off"
        />
        <datalist id="publisher-options">
          {publishers.map((p) => <option key={p.value} value={p.value}>{p.count} 种</option>)}
        </datalist>
      </div>

      <div className="filter-field">
        <label htmlFor="filter-place">出版地</label>
        <input
          id="filter-place"
          type="search"
          list="place-options"
          value={place}
          onChange={(event) => onPlace(event.target.value)}
          placeholder="全部出版地"
          autoComplete="off"
        />
        <datalist id="place-options">
          {places.map((p) => <option key={p.value} value={p.value}>{p.count} 种</option>)}
        </datalist>
      </div>

      <div className="filter-foot">
        <div className="section-choice" role="group" aria-label="图书类别">
          <span>类别</span>
          {SECTIONS.map((item) => (
            <button
              key={item.value}
              type="button"
              className={section === item.value ? 'is-active' : ''}
              onClick={() => onSection(item.value)}
              aria-pressed={section === item.value}
            >
              {item.label}
            </button>
          ))}
        </div>
        {hasFilters && (
          <button type="button" className="reset-btn" onClick={onReset}>重置筛选</button>
        )}
      </div>
    </div>
  )
}
