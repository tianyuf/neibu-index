import { useState } from 'react'
import type { SearchResult } from '../search'
import type { CatalogRecord, HollisHolding, HollisHoldingDetail, HollisRecord } from '../types'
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

function HoldingList({ holdings }: { holdings: HollisHolding[] }) {
  return (
    <ul className="hollis-holdings">
      {holdings.map((h, index) => {
        const line = [
          h.library,
          h.location,
          h.callNumber ? `Call Number ${h.callNumber}` : '',
        ].filter(Boolean).join(' · ')
        return (
          <li key={`${h.library}-${h.callNumber}-${index}`}>
            <span>{line}</span>
            {h.status && <em title={h.status}>{h.status}</em>}
          </li>
        )
      })}
    </ul>
  )
}

function HoldingDetailList({ details }: { details: HollisHoldingDetail[] }) {
  return (
    <ul className="hollis-holdings hollis-holdings--detailed">
      {details.map((h, index) => {
        const line = [
          h.library,
          h.location,
          h.callNumber ? `Call Number ${h.callNumber}` : '',
        ].filter(Boolean).join(' · ')
        return (
          <li key={`${h.library}-${h.location}-${h.callNumber}-${index}`}>
            <div className="hollis-holding__row">
              <span>{line}</span>
              {h.status && <em title={h.status}>{h.status}</em>}
            </div>
            {h.availabilityStatement && <div className="hollis-holding__stmt">{h.availabilityStatement}</div>}
            {h.holdings.length > 0 && <div className="hollis-holding__stmt">Holdings {h.holdings.join(' ; ')}</div>}
          </li>
        )
      })}
    </ul>
  )
}

export function ResultList({ results, visible, onLoadMore, terms, categoryPath, sectionLabel, pdfUrl, hollis }: Props) {
  const [openId, setOpenId] = useState<number | null>(null)
  const shown = results.slice(0, visible)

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
                  {hollisRecord?.status === 'recap' && <span className="tag tag--recap">HOLLIS ReCAP</span>}
                </span>
                <span className="book__more">{open ? '收起 ▴' : '著录详情 ▾'}</span>
              </button>
              <div className="book__side">
                <span className="book__year">{record.year ?? '—'}</span>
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
                <div className="hollis-box">
                  <div className="hollis-box__head">
                    <span className="detail-label">Harvard HOLLIS holdings</span>
                    {hollisRecord && (
                      <span className="hollis-box__meta">Pre-scraped {hollisRecord.checkedAt} · verify on HOLLIS</span>
                    )}
                  </div>
                  {hollisRecord ? (
                    (hollisRecord.status === 'held' || hollisRecord.status === 'recap' || hollisRecord.status === 'listed') && matches.length > 0 ? (
                      <div className="hollis-matches">
                        {matches.map((m, index) => (
                          <div className="hollis-match" key={`${m.hollisId}-${index}`}>
                            <div className="hollis-match__title">
                              {m.title || m.chineseTitle}
                              {m.year && <span> · {m.year}</span>}
                            </div>
                            {m.creator && <div className="hollis-match__meta">{m.creator}</div>}
                            {m.publisher && <div className="hollis-match__meta">{m.publisher}</div>}
                            {m.holdings.length > 0 ? (
                              m.holdingDetails && m.holdingDetails.length > 0
                                ? <HoldingDetailList details={m.holdingDetails} />
                                : <HoldingList holdings={m.holdings} />
                            ) : m.recap ? (
                              <>
                                <div className="hollis-match__recap">Offsite Shared Collection (ReCAP) · Check access options</div>
                                <div className="hollis-match__meta">
                                  Harvard affiliates: sign in to request pick-up, Interlibrary Loan, or Scan &amp; Deliver.
                                </div>
                              </>
                            ) : (
                              <div className="hollis-match__none">Catalog record only; no physical holdings returned.</div>
                            )}
                            {m.url && (
                              <a className="hollis-match__link" href={m.url} target="_blank" rel="noreferrer">
                                HOLLIS record ↗
                              </a>
                            )}
                          </div>
                        ))}
                      </div>
                    ) : hollisRecord.status === 'not_found' ? (
                      <p className="hollis-empty">No matching HOLLIS record was found in the pre-scrape; use the link below to search live.</p>
                    ) : hollisRecord.status === 'error' ? (
                      <p className="hollis-empty">Pre-scrape did not complete for this record; use the link below to search live.</p>
                    ) : (
                      <p className="hollis-empty">Catalog record found, but no holdings were returned.</p>
                    )
                  ) : (
                    <p className="hollis-empty">No pre-scraped HOLLIS data is loaded for this record yet; use the link below to search live. If you have visited before, refresh the page to load the latest data.</p>
                  )}
                </div>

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
