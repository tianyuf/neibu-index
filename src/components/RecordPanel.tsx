import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Check, Copy, ExternalLink } from 'lucide-react'
import type { CatalogRecord } from '../types'

interface Props {
  record: CatalogRecord | null
  categoryPath: string
  position: number
  total: number
  onClose: () => void
  onPrev: () => void
  onNext: () => void
  onOpenScan: (record: CatalogRecord) => void
}

function sectionText(record: CatalogRecord): string | null {
  if (record.section === 'minority') return '少数民族文字'
  if (record.section === 'braille') return '盲文'
  return null
}

export function RecordPanel({ record, categoryPath, position, total, onClose, onPrev, onNext, onOpenScan }: Props) {
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    setCopied(false)
  }, [record?.id])

  useEffect(() => {
    if (!record) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [record, onClose])

  const citation = useMemo(() => {
    if (!record) return ''
    const parts = [
      record.responsibility ? `${record.responsibility}. ` : '',
      `${record.title}. `,
      record.place || record.publisher ? `${record.place}: ${record.publisher}, ` : '',
      record.date || (record.year ? String(record.year) : ''),
    ]
    return `${parts.join('').replace(/[,，]\s*$/, '')}.`.replace(/\.\.$/, '.')
  }, [record])

  if (!record) return null

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(citation)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  const fields: { label: string; value: string }[] = [
    { label: '出版地', value: record.place },
    { label: '出版社', value: record.publisher },
    { label: '出版时间', value: record.date },
    { label: '篇幅', value: record.extent },
    { label: '开本', value: record.format },
    { label: '装帧', value: record.binding },
    { label: '定价', value: record.price },
  ].filter((f) => f.value)

  const extra = sectionText(record)

  return (
    <article className="record-view">
      <div className="record-topbar">
        <button type="button" className="link-btn" onClick={onClose}>
          ‹ 返回书目列表
        </button>
        <div className="record-nav">
          <button type="button" className="btn btn-sm btn-outline" onClick={onPrev} disabled={position <= 0}>
            ‹ 上一条
          </button>
          <span>{position >= 0 ? `${(position + 1).toLocaleString('zh-CN')} / ${total.toLocaleString('zh-CN')}` : '—'}</span>
          <button type="button" className="btn btn-sm btn-outline" onClick={onNext} disabled={position < 0 || position >= total - 1}>
            下一条 ›
          </button>
        </div>
      </div>

      <nav className="record-crumb" aria-label="分类">
        {categoryPath}
      </nav>

      <h1 className="record-title">{record.title}</h1>
      {record.responsibility && <p className="record-resp">{record.responsibility}</p>}

      <div className="record-badges">
        {record.review && (
          <span className="badge badge--review"><AlertTriangle size={12} /> 转录待核</span>
        )}
        {extra ? <span className="badge">{extra}</span> : <span className="badge">普通图书</span>}
        <span className="badge badge--plain">原书第 {record.page} 页 · PDF {record.pdfPage}</span>
      </div>

      <div className="record-actions">
        <button type="button" className="btn btn-primary btn-sm" onClick={() => onOpenScan(record)}>
          查看原书第 {record.page} 页 <ExternalLink size={14} />
        </button>
        <button type="button" className="btn btn-outline btn-sm" onClick={copy}>
          {copied ? <Check size={14} /> : <Copy size={14} />}
          {copied ? '已复制引用' : '复制引用'}
        </button>
      </div>

      {record.review && (
        <div className="notice">
          <AlertTriangle size={16} />
          <p>本条转录含识别不确定的字词。检索时会同时匹配可能的写法，请对照右侧原书扫描页核实。</p>
        </div>
      )}

      {fields.length > 0 && (
        <section className="record-section">
          <h2>著录信息</h2>
          <dl className="record-fields">
            {fields.map((field) => (
              <div key={field.label}>
                <dt>{field.label}</dt>
                <dd>{field.value}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}

      {record.notes && (
        <section className="record-section">
          <h2>附注</h2>
          <p className="record-notes">{record.notes}</p>
        </section>
      )}

      <section className="record-section">
        <h2>引用格式</h2>
        <p className="citation-box">{citation}</p>
      </section>

      <section className="record-section">
        <h2>转录原文</h2>
        <pre className="raw-box">{record.raw}</pre>
        <p className="record-source">
          来源：《全国内部发行图书总目（1949—1986）》分类目录第 {record.page} 页。转录文本供检索使用，著录信息以原书为准。
        </p>
      </section>
    </article>
  )
}
