import { useCallback, useEffect, useRef, useState } from 'react'
import { LoaderCircle } from 'lucide-react'
import * as pdfjsLib from 'pdfjs-dist/legacy/build/pdf.mjs'
import workerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'

pdfjsLib.GlobalWorkerOptions.workerSrc = workerUrl

let documentPromise: Promise<pdfjsLib.PDFDocumentProxy> | null = null
function loadDocument(url: string) {
  if (!documentPromise) {
    documentPromise = pdfjsLib.getDocument({ url }).promise.catch((error) => {
      documentPromise = null
      throw error
    })
  }
  return documentPromise
}

interface Props {
  open: boolean
  pdfPage: number | null
  printedPage: number | null
  totalPages: number
  onClose: () => void
}

export function ScanViewer({ open, pdfPage, printedPage, totalPages, onClose }: Props) {
  const [pageNumber, setPageNumber] = useState(pdfPage ?? 1)
  const [zoom, setZoom] = useState(1)
  const [status, setStatus] = useState<'idle' | 'loading' | 'ready' | 'error'>('idle')
  const [error, setError] = useState('')
  const [doc, setDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null)
  const [retry, setRetry] = useState(0)
  const [widthTick, setWidthTick] = useState(0)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const panelRef = useRef<HTMLElement>(null)
  const pdfUrl = `${import.meta.env.BASE_URL}neibu_index_1949-86.pdf`

  useEffect(() => {
    if (!open) return
    setPageNumber(pdfPage ?? 1)
    setZoom(1)
    setRetry((n) => n + 1)
  }, [open, pdfPage])

  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null
      const typing = target?.tagName === 'INPUT'
      if (event.key === 'Escape') onClose()
      if (!typing && event.key === 'ArrowLeft') setPageNumber((n) => Math.max(1, n - 1))
      if (!typing && event.key === 'ArrowRight') setPageNumber((n) => Math.min(totalPages, n + 1))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose, totalPages])

  useEffect(() => {
    if (!open) return
    const onResize = () => setWidthTick((n) => n + 1)
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [open])

  useEffect(() => {
    if (!open) return
    let cancelled = false
    setStatus('loading')
    setError('')
    loadDocument(pdfUrl)
      .then((loaded) => {
        if (cancelled) return
        setDoc(loaded)
        setStatus('ready')
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setError(err instanceof Error ? err.message : '无法载入原书 PDF')
        setStatus('error')
      })
    return () => {
      cancelled = true
    }
  }, [open, pdfUrl, retry])

  const renderPage = useCallback(async () => {
    if (!doc || !open) return
    let task: pdfjsLib.RenderTask | null = null
    try {
      const page = await doc.getPage(pageNumber)
      if (!open) return
      const canvas = canvasRef.current
      if (!canvas) return
      const base = page.getViewport({ scale: 1 })
      const panelWidth = panelRef.current?.clientWidth ?? 560
      const available = Math.max(300, panelWidth - 26)
      const fitScale = available / base.width
      const viewport = page.getViewport({ scale: fitScale * zoom })
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const context = canvas.getContext('2d')
      if (!context) return
      canvas.width = Math.floor(viewport.width * dpr)
      canvas.height = Math.floor(viewport.height * dpr)
      canvas.style.width = `${Math.floor(viewport.width)}px`
      canvas.style.height = `${Math.floor(viewport.height)}px`
      task = page.render({
        canvasContext: context,
        viewport,
        transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined,
      })
      await task.promise
    } catch (err) {
      const name = (err as { name?: string })?.name
      if (name !== 'RenderingCancelledException') {
        setError(err instanceof Error ? err.message : '页面渲染失败')
      }
    }
  }, [doc, pageNumber, zoom, open, widthTick])

  useEffect(() => {
    if (!open || status !== 'ready') return
    void renderPage()
  }, [open, status, renderPage])

  useEffect(() => {
    if (open) scrollRef.current?.scrollTo({ top: 0, left: 0 })
  }, [pageNumber, open])

  if (!open) return null

  const recordDiff = pdfPage != null ? pageNumber - pdfPage : 0
  const pageLabel =
    pageNumber <= 893
      ? `原书第 ${pageNumber - 18} 页`
      : pageNumber === 894
        ? '书名索引说明'
        : '书名索引'

  return (
    <aside className="sidebar-right pdf-panel" ref={panelRef} aria-label="原书扫描">
      <div className="pdf-toolbar">
        <div className="pdf-toolbar-title">
          <span>原书扫描</span>
          <span className="pdf-page-label">{pageLabel}</span>
        </div>
        <div className="pdf-toolbar-controls">
          <button type="button" className="pdf-btn" onClick={() => setPageNumber((n) => Math.max(1, n - 1))} disabled={pageNumber <= 1} aria-label="上一页" title="上一页">‹</button>
          <input
            type="number"
            className="pdf-page-input"
            min={1}
            max={totalPages}
            value={pageNumber}
            onChange={(event) => {
              const value = Number(event.target.value)
              if (Number.isFinite(value) && value >= 1 && value <= totalPages) setPageNumber(Math.trunc(value))
            }}
            aria-label="PDF 页码"
          />
          <span className="pdf-total">/ {totalPages}</span>
          <button type="button" className="pdf-btn" onClick={() => setPageNumber((n) => Math.min(totalPages, n + 1))} disabled={pageNumber >= totalPages} aria-label="下一页" title="下一页">›</button>
          <span className="pdf-divider" />
          <button type="button" className="pdf-btn" onClick={() => setZoom((z) => Math.max(0.7, Number((z - 0.15).toFixed(2))))} aria-label="缩小" title="缩小">−</button>
          <span className="pdf-zoom">{Math.round(zoom * 100)}%</span>
          <button type="button" className="pdf-btn" onClick={() => setZoom((z) => Math.min(2.5, Number((z + 0.15).toFixed(2))))} aria-label="放大" title="放大">+</button>
          <button type="button" className="pdf-btn pdf-close" onClick={onClose} aria-label="关闭扫描" title="关闭扫描">×</button>
        </div>
      </div>

      {recordDiff !== 0 && pdfPage != null && (
        <div className="pdf-return">
          <button type="button" className="link-btn" onClick={() => setPageNumber(pdfPage)}>
            回到书目著录页（第 {printedPage} 页）
          </button>
        </div>
      )}

      <div className="pdf-viewer" ref={scrollRef}>
        {(status === 'loading' || status === 'idle') && (
          <div className="pdf-loading">
            <LoaderCircle className="spin" size={22} />
            <span>正在载入原书扫描件……</span>
          </div>
        )}
        {status === 'error' && (
          <div className="pdf-placeholder">
            <p className="placeholder-title">原书扫描件未能载入</p>
            <p>{error}</p>
            <button type="button" className="btn btn-sm btn-outline" onClick={() => setRetry((n) => n + 1)}>重试</button>
          </div>
        )}
        <canvas ref={canvasRef} className={status === 'ready' ? 'is-ready' : ''} aria-label={`${pageLabel}扫描图`} />
      </div>
    </aside>
  )
}
