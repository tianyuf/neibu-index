import { useEffect, useMemo, useState } from 'react'
import type { Category, Facet, YearBucket } from '../types'

interface Props {
  categories: Category[]
  selectedCategoryId: number | null
  onSelectCategory: (id: number | null) => void
  years: YearBucket[]
  yearFrom: number | null
  yearTo: number | null
  onYearRange: (from: number | null, to: number | null) => void
  places: Facet[]
  place: string | null
  onPlace: (value: string | null) => void
  publishers: Facet[]
  publisher: string | null
  onPublisher: (value: string | null) => void
  section: 'all' | 'main' | 'minority' | 'braille'
  onSection: (value: 'all' | 'main' | 'minority' | 'braille') => void
  onClearAll: () => void
  hasActiveFilters: boolean
}

interface CategoryNodeProps {
  category: Category
  childrenMap: Map<number | null, Category[]>
  selectedId: number | null
  expanded: Set<number>
  onToggle: (id: number) => void
  onSelect: (id: number) => void
}

function CategoryNode({ category, childrenMap, selectedId, expanded, onToggle, onSelect }: CategoryNodeProps) {
  const children = childrenMap.get(category.id) ?? []
  const open = expanded.has(category.id)
  const active = selectedId === category.id
  const isRoot = category.parentId == null
  return (
    <li>
      <div className={`cat-row ${isRoot ? 'cat-row--root' : ''} ${active ? 'is-active' : ''}`}>
        {children.length > 0 ? (
          <button
            type="button"
            className="cat-row__toggle"
            onClick={() => onToggle(category.id)}
            aria-label={open ? `收起${category.name}` : `展开${category.name}`}
            aria-expanded={open}
          >
            {open ? '▾' : '▸'}
          </button>
        ) : (
          <span className="cat-row__bullet" aria-hidden="true" />
        )}
        <button
          type="button"
          className="cat-row__label"
          onClick={() => onSelect(category.id)}
          aria-pressed={active}
          title={`${category.name} · ${category.count.toLocaleString('zh-CN')} 种`}
        >
          <span>{category.name}</span>
          <small>{category.count.toLocaleString('zh-CN')}</small>
        </button>
      </div>
      {open && children.length > 0 && (
        <ul className="cat-children">
          {children.map((child) => (
            <CategoryNode
              key={child.id}
              category={child}
              childrenMap={childrenMap}
              selectedId={selectedId}
              expanded={expanded}
              onToggle={onToggle}
              onSelect={onSelect}
            />
          ))}
        </ul>
      )}
    </li>
  )
}

export function FilterSidebar(props: Props) {
  const {
    categories, selectedCategoryId, onSelectCategory, years, yearFrom, yearTo, onYearRange,
    places, place, onPlace, publishers, publisher, onPublisher, section, onSection,
    onClearAll, hasActiveFilters,
  } = props

  const childrenMap = useMemo(() => {
    const map = new Map<number | null, Category[]>()
    for (const c of categories) {
      const key = c.parentId ?? null
      const list = map.get(key) ?? []
      list.push(c)
      map.set(key, list)
    }
    for (const list of map.values()) list.sort((a, b) => a.id - b.id)
    return map
  }, [categories])

  const roots = childrenMap.get(null) ?? []
  const [expanded, setExpanded] = useState<Set<number>>(() => new Set())
  const [showAllPlaces, setShowAllPlaces] = useState(false)
  const [showAllPublishers, setShowAllPublishers] = useState(false)

  useEffect(() => {
    if (selectedCategoryId == null) return
    const byId = new Map(categories.map((c) => [c.id, c]))
    const toOpen: number[] = []
    let current = byId.get(selectedCategoryId)
    while (current?.parentId != null) {
      toOpen.push(current.parentId)
      current = byId.get(current.parentId)
    }
    if (toOpen.length) {
      setExpanded((prev) => {
        const next = new Set(prev)
        for (const id of toOpen) next.add(id)
        return next
      })
    }
  }, [selectedCategoryId, categories])

  const toggle = (id: number) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const yearValues = years.map((y) => y.year)

  return (
    <form className="search-form" onSubmit={(event) => event.preventDefault()}>
      <details className="more-filters" open>
        <summary>筛选</summary>
        <div className="filters-body">
          <div className="filter-group">
            <label>出版年份</label>
            <div className="range-row">
              <select
                className="form-select form-select-sm"
                value={yearFrom ?? ''}
                onChange={(event) => {
                  const value = event.target.value ? Number(event.target.value) : null
                  onYearRange(value, yearTo != null && value != null && value > yearTo ? value : yearTo)
                }}
                aria-label="起始年份"
              >
                <option value="">起始</option>
                {yearValues.map((y) => (
                  <option key={y} value={y}>{y}</option>
                ))}
              </select>
              <span>—</span>
              <select
                className="form-select form-select-sm"
                value={yearTo ?? ''}
                onChange={(event) => {
                  const value = event.target.value ? Number(event.target.value) : null
                  onYearRange(yearFrom != null && value != null && value < yearFrom ? value : yearFrom, value)
                }}
                aria-label="结束年份"
              >
                <option value="">结束</option>
                {yearValues.map((y) => (
                  <option key={y} value={y}>{y}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="filter-group">
            <label>图书类别</label>
            <div className="seg-choice" role="group" aria-label="图书类别">
              {(
                [
                  ['all', '全部'],
                  ['main', '普通图书'],
                  ['minority', '少数民族文字'],
                  ['braille', '盲文'],
                ] as const
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={section === value ? 'is-active' : ''}
                  onClick={() => onSection(value)}
                  aria-pressed={section === value}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="filter-group">
            <label>分类目录 {selectedCategoryId != null && (
              <button type="button" className="label-clear" onClick={() => onSelectCategory(null)}>清除</button>
            )}</label>
            <ul className="cat-tree">
              <li>
                <div className={`cat-row cat-row--root ${selectedCategoryId == null ? 'is-active' : ''}`}>
                  <span className="cat-row__bullet" aria-hidden="true" />
                  <button type="button" className="cat-row__label" onClick={() => onSelectCategory(null)}>
                    <span>全部分类</span>
                    <small>{categories.filter((c) => c.parentId == null).reduce((sum, c) => sum + c.count, 0).toLocaleString('zh-CN')}</small>
                  </button>
                </div>
              </li>
              {roots.map((root) => (
                <CategoryNode
                  key={root.id}
                  category={root}
                  childrenMap={childrenMap}
                  selectedId={selectedCategoryId}
                  expanded={expanded}
                  onToggle={toggle}
                  onSelect={onSelectCategory}
                />
              ))}
            </ul>
          </div>

          <FacetGroup
            title="出版地"
            items={places}
            value={place}
            onChange={onPlace}
            expanded={showAllPlaces}
            onToggle={() => setShowAllPlaces((v) => !v)}
            limit={8}
          />
          <FacetGroup
            title="出版社"
            items={publishers}
            value={publisher}
            onChange={onPublisher}
            expanded={showAllPublishers}
            onToggle={() => setShowAllPublishers((v) => !v)}
            limit={8}
          />

          {hasActiveFilters && (
            <div className="filter-actions">
              <button type="button" className="btn btn-sm btn-outline" onClick={onClearAll}>
                清除全部筛选
              </button>
            </div>
          )}
        </div>
      </details>
    </form>
  )
}

interface FacetGroupProps {
  title: string
  items: Facet[]
  value: string | null
  onChange: (value: string | null) => void
  expanded: boolean
  onToggle: () => void
  limit?: number
}

function FacetGroup({ title, items, value, onChange, expanded, onToggle, limit = 8 }: FacetGroupProps) {
  if (items.length === 0) return null
  const visible = expanded ? items : items.slice(0, limit)
  return (
    <div className="filter-group source-picker">
      <label>
        {title}
        {value && (
          <button type="button" className="label-clear" onClick={() => onChange(null)}>清除</button>
        )}
      </label>
      <div className="choice-list">
        {visible.map((item) => {
          const active = value === item.value
          return (
            <label key={item.value} className={`choice-row ${active ? 'is-active' : ''}`}>
              <input
                type="checkbox"
                checked={active}
                onChange={() => onChange(active ? null : item.value)}
              />
              <span>{item.value}</span>
              <small>{item.count.toLocaleString('zh-CN')}</small>
            </label>
          )
        })}
      </div>
      {items.length > limit && (
        <button type="button" className="link-btn facet-more" onClick={onToggle}>
          {expanded ? '收起' : `显示全部（${items.length}）`}
        </button>
      )}
    </div>
  )
}
