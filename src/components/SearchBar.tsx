import { useEffect, useRef } from 'react'

interface Props {
  value: string
  onChange: (value: string) => void
}

export function SearchBar({ value, onChange }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null
      const typing = target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        inputRef.current?.focus()
        inputRef.current?.select()
      } else if (event.key === '/' && !typing) {
        event.preventDefault()
        inputRef.current?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="keyword-box">
      <label htmlFor="search-input">关键词</label>
      <input
        ref={inputRef}
        id="search-input"
        type="search"
        className="form-control search-input"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="检索书名、著者、出版社……"
        autoComplete="off"
        spellCheck={false}
      />
      <details className="search-syntax">
        <summary>如何检索</summary>
        <dl>
          <dt>人民出版社 1978</dt>
          <dd>同时含两项（空格分隔）</dd>
          <dt>“正确处理人民内部矛盾”</dt>
          <dd>完整词组</dd>
          <dt>蒙古文</dt>
          <dd>可检索书名、著者、出版信息与附注</dd>
          <dt>1978</dt>
          <dd>按出版年份匹配</dd>
        </dl>
      </details>
    </div>
  )
}
