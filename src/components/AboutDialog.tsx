import { useEffect } from 'react'
import { X } from 'lucide-react'
import type { CatalogMeta } from '../types'

interface Props {
  open: boolean
  meta: CatalogMeta | null
  onClose: () => void
}

export function AboutDialog({ open, meta, onClose }: Props) {
  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open || !meta) return null

  return (
    <div className="modal" role="dialog" aria-modal="true" aria-label="数据说明" onClick={onClose}>
      <div className="modal__card" onClick={(event) => event.stopPropagation()}>
        <header className="modal__head">
          <div>
            <span className="kicker">关于本目录</span>
            <h2>数据与转录说明</h2>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="关闭">
            <X size={20} />
          </button>
        </header>
        <div className="modal__body">
          <p>
            本界面据《全国内部发行图书总目（1949—1986）》扫描本整理，收录
            <strong> {meta.total.toLocaleString('zh-CN')} </strong>
            条分类书目，起讫年份为 1949—1986 年。
          </p>
          <h3>整理方式</h3>
          <p>{meta.transcription}</p>
          {meta.referenceCount != null && (
            <p>
              书名索引中可对读的条目共 <strong>{meta.referenceCount.toLocaleString('zh-CN')}</strong> 条，用于核对分类书目。
            </p>
          )}
          <h3>使用提示</h3>
          <ul>
            {meta.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
          <h3>原书页码</h3>
          <p>
            「原书 N 页」指分类目录的印刷页码。PDF 文件在正文前另有 18 页，所以 PDF 页码为原书页码加 18。
          </p>
          <p className="modal__fine">数据生成于 {meta.generatedAt}。本工具为检索入口，不替代原书著录。</p>
        </div>
      </div>
    </div>
  )
}
