import { useState } from 'react'
import type { SearchResult } from '../search'
import type { CatalogRecord, HollisHolding, HollisRecord } from '../types'
import { Highlight } from './Highlight'
import { EXTERNAL_PROVIDERS } from '../providers'

interface Props {
  results: SearchResult[]
  visible: number
  onLoadMore: () => void
  terms: string[]
  categoryPath: (id: number) => string
  sectionLabel: (record: CatalogRecord) => string | null
  pdfUrl: string
  hollis?: Record<string, HollisRecord>
}

function citationOf(record: CatalogRecord): string {
  const parts = [
    record.responsibility ? `${record.responsibility}. ` : '',
    `${record.title}. `,
    record.place || record.publisher ? `${record.place}: ${record.publisher}, ` : '',
    record.date || (record.year ? String(record.year) : ''),
  ]
  return `${parts.join('').replace(/[,，]\s*$/, '')}.`.replace(/\.\.$/, '.')
}

function locationLabel(value: string): string {
  const labels: Record<string, string> = {
    'Harvard Yenching Library': '哈佛燕京图书馆',
    'Offsite Storage': '馆外储存',
  }
  return labels[value] ?? value
}

function publisherLabel(value: string): string {
  if (!value) return ''
  const parts = value.split(' / ').map((part) => part.trim()).filter(Boolean)
  const chinese = parts.find((part) => /[\u3400-\u9fff]/.test(part))
  return chinese ?? parts[0] ?? ''
}

function statusLabel(value: string): string {
  const labels: Record<string, string> = {
    available: '可借',
    unavailable: '不可借',
    check_holdings: '请查馆藏',
    'check holdings': '请查馆藏',
  }
  return labels[value.toLowerCase()] ?? value
}

function HoldingList({ holdings }: { holdings: HollisHolding[] }) {
  return (
    <ul className="hollis-holdings">
      {holdings.map((h, index) => {
        const line = [
          locationLabel(h.library),
          locationLabel(h.location),
          h.callNumber ? `索书号 ${h.callNumber}` : '',
        ].filter(Boolean).join(' · ')
        return (
          <li key={`${h.library}-${h.callNumber}-${index}`}>
            <span>{line}</span>
            {h.status && <em title={h.status}>{statusLabel(h.status)}</em>}
          </li>
        )
      })}
    </ul>
  )
}

export function ResultList({ results, visible, onLoadMore, terms, categoryPath, sectionLabel, pdfUrl, hollis }: Props) {
  const [openId, setOpenId] = useState<number | null>(null)
  const [copiedId, setCopiedId] = useState<number | null>(null)
  const shown = results.slice(0, visible)

  const copy = async (record: CatalogRecord) => {
    try {
      await navigator.clipboard.writeText(citationOf(record))
      setCopiedId(record.id)
      window.setTimeout(() => setCopiedId((current) => (current === record.id ? null : current)), 1600)
    } catch {
      setCopiedId(null)
    }
  }

  if (results.length === 0) {
    return (
      <div className="no-results">
        <p className="no-results__title">没有找到相合的书目</p>
        <p>试试减少关键词、换用书名中的两三个字，或重置分类、年份与出版机构筛选。</p>
      </div>
    )
  }

  return (
    <div className="book-list">
      {shown.map(({ record }) => {
        const open = openId === record.id
        const extra = sectionLabel(record)
        const hollisRecord = hollis?.[String(record.id)]
        const fields = [
          ['出版地', record.place],
          ['出版社', record.publisher],
          ['出版时间', record.date],
          ['篇幅', record.extent],
          ['开本', record.format],
          ['装帧', record.binding],
          ['定价', record.price],
        ].filter(([, value]) => value)
        const citation = citationOf(record)
        const matches = hollisRecord?.matches.slice().sort((a, b) => Number(b.holdings.length > 0) - Number(a.holdings.length > 0)) ?? []

        return (
          <article key={record.id} className={`book ${open ? 'is-open' : ''}`}>
            <div className="book__row">
              <button
                type="button"
                className="book__toggle"
                onClick={() => setOpenId(open ? null : record.id)}
                aria-expanded={open}
              >
                <span className="book__title"><Highlight text={record.title} terms={terms} /></span>
                {(record.responsibility || record.publisher || record.date) && (
                  <span className="book__meta">
                    {record.responsibility && <Highlight text={record.responsibility} terms={terms} />}
                    {record.responsibility && (record.publisher || record.date) && <span className="book__dot">·</span>}
                    {record.publisher && <Highlight text={record.publisher} terms={terms} />}
                    {record.date && <span className="book__date">{record.date}</span>}
                  </span>
                )}
                <span className="book__sub">
                  {categoryPath(record.categoryId)}
                  {record.review && <span className="tag tag--review">待核</span>}
                  {extra && <span className="tag">{extra}</span>}
                  {hollisRecord?.status === 'held' && <span className="tag tag--hollis">HOLLIS 馆藏</span>}
                </span>
                <span className="book__more">{open ? '收起 ▴' : '著录详情 ▾'}</span>
              </button>
              <div className="book__side">
                <span className="book__year">{record.year ?? '—'}</span>
                <a
                  className="book__scan"
                  href={`${pdfUrl}#page=${record.pdfPage}`}
                  target="_blank"
                  rel="noreferrer"
                  title={`在新标签页打开原书 PDF 第 ${record.pdfPage} 页`}
                >
                  原书第 {record.page} 页 ↗
                </a>
                <button
                  type="button"
                  className="book__find"
                  onClick={() => setOpenId(record.id)}
                  aria-label={`在外部目录查找《${record.title}》`}
                >
                  查找此书
                </button>
              </div>
            </div>

            {open && (
              <div className="book__detail">
                {hollisRecord && (
                  <div className="hollis-box">
                    <div className="hollis-box__head">
                      <span className="detail-label">Harvard HOLLIS 馆藏核查</span>
                      <span className="hollis-box__meta">预抓取 {hollisRecord.checkedAt} · 以 HOLLIS 实时页面为准</span>
                    </div>
                    {(hollisRecord.status === 'held' || hollisRecord.status === 'listed') && matches.length > 0 ? (
                      <div className="hollis-matches">
                        {matches.map((m, index) => (
                          <div className="hollis-match" key={`${m.hollisId}-${index}`}>
                            <div className="hollis-match__title">
                              {m.chineseTitle || m.title}
                              {m.year && <span> · {m.year}</span>}
                            </div>
                            {publisherLabel(m.publisher) && (
                              <div className="hollis-match__meta">{publisherLabel(m.publisher)}</div>
                            )}
                            {m.holdings.length > 0 ? (
                              <HoldingList holdings={m.holdings} />
                            ) : (
                              <div className="hollis-match__none">有目录记录，暂无实体馆藏</div>
                            )}
                            {m.url && (
                              <a className="hollis-match__link" href={m.url} target="_blank" rel="noreferrer">
                                HOLLIS 记录 ↗
                              </a>
                            )}
                          </div>
                        ))}
                      </div>
                    ) : hollisRecord.status === 'not_found' ? (
                      <p className="hollis-empty">预抓取未在 HOLLIS 检到匹配馆藏；可直接用下方链接实时检索。</p>
                    ) : hollisRecord.status === 'error' ? (
                      <p className="hollis-empty">本次预抓取未完成；可直接用下方链接实时检索。</p>
                    ) : (
                      <p className="hollis-empty">有目录记录，但未解析到实体馆藏。</p>
                    )}
                  </div>
                )}

                <div className="find-copy">
                  <span className="detail-label">在其他目录查找此书</span>
                  <div className="find-copy__links">
                    {EXTERNAL_PROVIDERS.map((provider) => (
                      <a
                        key={provider.id}
                        href={provider.url(record.title)}
                        target="_blank"
                        rel="noreferrer"
                        title={`在 ${provider.name} 检索《${record.title}》`}
                      >
                        {provider.name} ↗
                      </a>
                    ))}
                  </div>
                </div>

                {record.review && (
                  <p className="review-note">本条转录缺少完整出版信息或含有不确定字词，请对照原书页面核实。</p>
                )}
                {fields.length > 0 && (
                  <dl className="detail-grid">
                    {fields.map(([label, value]) => (
                      <div key={label}>
                        <dt>{label}</dt>
                        <dd>{value}</dd>
                      </div>
                    ))}
                  </dl>
                )}
                {record.notes && (
                  <div className="detail-notes">
                    <span className="detail-label">附注</span>
                    <p>{record.notes}</p>
                  </div>
                )}
                <div className="detail-cite">
                  <span className="detail-label">引用格式</span>
                  <p>{citation}</p>
                  <button type="button" className="text-btn" onClick={() => copy(record)}>
                    {copiedId === record.id ? '已复制' : '复制'}
                  </button>
                </div>
                <details className="detail-raw">
                  <summary>查看转录原文</summary>
                  <pre>{record.raw}</pre>
                </details>
                <p className="detail-source">
                  《全国内部发行图书总目（1949—1986）》分类目录第 {record.page} 页。
                  <a href={`${pdfUrl}#page=${record.pdfPage}`} target="_blank" rel="noreferrer">
                    查看原书扫描 ↗
                  </a>
                </p>
              </div>
            )}
          </article>
        )
      })}

      {results.length > shown.length && (
        <div className="load-more">
          <button type="button" className="btn" onClick={onLoadMore}>
            加载更多（已显示 {shown.length.toLocaleString('zh-CN')} / {results.length.toLocaleString('zh-CN')}）
          </button>
        </div>
      )}
    </div>
  )
}
