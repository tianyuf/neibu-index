export interface ExternalProvider {
  id: string
  name: string
  url: (title: string) => string
}

const enc = encodeURIComponent

/** A short, punctuation-light title query suitable for general catalogues. */
export function catalogueQuery(title: string): string {
  return title.replace(/[《》]/g, '').replace(/\s+/g, ' ').trim()
}

/** HOLLIS title query: strip trailing responsibility and bracket qualifiers. */
export function hollisQuery(title: string): string {
  let t = title.trim()
  const trailingResponsibility = /^(.+?[）)])\s*[\u4e00-\u9fff·]{2,18}(?:编著|主编|等译|等编|著|译|编|整理|注释)$/u
  const m = t.match(trailingResponsibility)
  if (m) t = m[1]
  t = t
    .replace(/（[^）]*）|\([^)]*\)|【[^】]*】|\[[^\]]*\]/g, ' ')
    .replace(/[《》]/g, '')
    .replace(/\s+/g, ' ')
    .replace(/^[\s，,。；;：:]+|[\s，,。；;：:]+$/g, '')
  return t || title.trim()
}

export const EXTERNAL_PROVIDERS: ExternalProvider[] = [
  {
    id: 'worldcat',
    name: 'WorldCat',
    url: (title) => `https://search.worldcat.org/search?q=${enc(catalogueQuery(title))}`,
  },
  {
    id: 'hollis',
    name: 'Harvard HOLLIS',
    url: (title) =>
      `https://hollis.harvard.edu/discovery/search?query=title,contains,${enc(hollisQuery(title))}` +
      '&tab=LibraryCatalog&search_scope=MyInstitution&vid=01HVD_INST:HVD2&offset=0',
  },
  {
    id: 'archive',
    name: 'Internet Archive',
    url: (title) => `https://archive.org/search?query=${enc(catalogueQuery(title))}`,
  },
  {
    id: 'google',
    name: 'Google Books',
    url: (title) => `https://www.google.com/search?tbm=bks&q=${enc(catalogueQuery(title))}`,
  },
  {
    id: 'hathi',
    name: 'HathiTrust',
    url: (title) =>
      `https://babel.hathitrust.org/cgi/ls?a=srchls&anyall1=all&field1=ocr&lmt=ft&q1=${enc(catalogueQuery(title))}`,
  },
  {
    id: 'nlc',
    name: '国家图书馆',
    url: (title) => `http://opac.nlc.cn/F?func=find-b&find_code=WRD&request=${enc(catalogueQuery(title))}`,
  },
  {
    id: 'calis',
    name: 'CALIS 联合目录',
    url: (title) =>
      `https://opac2.calis.edu.cn/search?searchType=bibliography&searchField=cql.anywhere&searchWord=${enc(catalogueQuery(title))}`,
  },
]
