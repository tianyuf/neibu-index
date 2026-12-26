import { useMemo, useState } from 'react'
import type { CatalogData } from '../types'

interface Props {
  data: CatalogData
  onCategory: (id: number) => void
  onShowAll: () => void
}

export function Discover({ data, onCategory, onShowAll }: Props) {
  const roots = useMemo(
    () => data.categories.filter((c) => c.parentId == null).sort((a, b) => a.id - b.id),
    [data.categories],
  )
  const childrenByRoot = useMemo(() => {
    const map = new Map<number, typeof data.categories>()
    for (const c of data.categories) {
      if (c.parentId != null) {
        const list = map.get(c.parentId) ?? []
        list.push(c)
        map.set(c.parentId, list)
      }
    }
    return map
  }, [data.categories])

  const [expanded, setExpanded] = useState<Set<number>>(() => new Set(roots.slice(0, 1).map((r) => r.id)))
  const [filter, setFilter] = useState('')
  const needle = filter.trim().toLowerCase()

  const toggle = (id: number) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const allExpanded = expanded.size >= roots.length

  return (
    <div className="catalog">
      <header className="cat-head">
        <h4 className="cat-title">全国内部发行图书总目</h4>
        <dl className="cat-stats">
          <div><dt>书目</dt><dd>{data.meta.total.toLocaleString('zh-CN')}</dd></div>
          <div><dt>门类</dt><dd>{roots.length}</dd></div>
          <div><dt>出版社</dt><dd>{data.publishers.length.toLocaleString('zh-CN')}</dd></div>
          <div><dt>年份</dt><dd>1949–1986</dd></div>
        </dl>
      </header>

      <p className="cat-more">
        中国版本图书馆编 · 中华书局，1988 ·
        <button type="button" className="link-btn" onClick={onShowAll}>浏览全部书目 →</button>
        <span>按原书分类编排，选择门类或子目开始检索</span>
      </p>

      <div className="cat-tools">
        <input
          type="search"
          className="form-control form-control-sm"
          placeholder="筛选分类或子目……"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
          aria-label="筛选分类"
        />
        <button
          type="button"
          className="btn btn-sm btn-outline"
          onClick={() => setExpanded(allExpanded ? new Set() : new Set(roots.map((r) => r.id)))}
        >
          {allExpanded ? '全部收起' : '展开全部'}
        </button>
      </div>

      <table className="cat-table">
        <thead>
          <tr><th>子目</th><th>原书页码</th><th className="num">书目</th></tr>
        </thead>
        {roots.map((root) => {
          const kids = childrenByRoot.get(root.id) ?? []
          const rootMatches = !needle || root.name.toLowerCase().includes(needle)
          const visibleKids = needle
            ? kids.filter((k) => k.name.toLowerCase().includes(needle))
            : kids
          if (needle && !rootMatches && visibleKids.length === 0) return null
          const open = needle ? true : expanded.has(root.id)
          return (
            <tbody key={root.id}>
              <tr className="cat-group">
                <th colSpan={3} scope="rowgroup">
                  <button
                    type="button"
                    className="cat-group-toggle"
                    onClick={() => {
                      if (needle) return
                      toggle(root.id)
                    }}
                    aria-expanded={open}
                  >
                    <span className="caret">{open ? '▾' : '▸'}</span>
                    <span className="cat-group-name">{root.name}</span>
                    <span className="cat-group-n">
                      {kids.length > 0 ? `${kids.length} 子目 · ` : ''}{root.count.toLocaleString('zh-CN')} 种
                    </span>
                  </button>
                </th>
              </tr>
              {open && (
                <tr className="cat-root-row">
                  <td colSpan={3}>
                    <button type="button" className="link-btn cat-all-link" onClick={() => onCategory(root.id)}>
                      全部「{root.name}」 →
                    </button>
                  </td>
                </tr>
              )}
              {open && visibleKids.map((child) => (
                <tr key={child.id} className="cat-item-row">
                  <td>
                    <button type="button" className="cat-item-link" onClick={() => onCategory(child.id)}>
                      {child.name}
                    </button>
                  </td>
                  <td className="cat-pages">
                    {child.startPage != null ? (child.startPage === child.endPage ? child.startPage : `${child.startPage}–${child.endPage}`) : '—'}
                  </td>
                  <td className="num">{child.count.toLocaleString('zh-CN')}</td>
                </tr>
              ))}
            </tbody>
          )
        })}
      </table>
    </div>
  )
}
