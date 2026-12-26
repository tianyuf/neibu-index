export interface ExternalProvider {
  id: string
  name: string
  url: (query: string) => string
}

const enc = encodeURIComponent

export const EXTERNAL_PROVIDERS: ExternalProvider[] = [
  {
    id: 'worldcat',
    name: 'WorldCat',
    url: (q) => `https://search.worldcat.org/search?q=${enc(q)}`,
  },
  {
    id: 'archive',
    name: 'Internet Archive',
    url: (q) => `https://archive.org/search?query=${enc(q)}`,
  },
  {
    id: 'google',
    name: 'Google Books',
    url: (q) => `https://www.google.com/search?tbm=bks&q=${enc(q)}`,
  },
  {
    id: 'hathi',
    name: 'HathiTrust',
    url: (q) => `https://babel.hathitrust.org/cgi/ls?a=srchls&anyall1=all&field1=ocr&lmt=ft&q1=${enc(q)}`,
  },
  {
    id: 'nlc',
    name: '国家图书馆',
    url: (q) => `http://opac.nlc.cn/F?func=find-b&find_code=WRD&request=${enc(q)}`,
  },
  {
    id: 'calis',
    name: 'CALIS 联合目录',
    url: (q) => `https://opac2.calis.edu.cn/search?searchType=bibliography&searchField=cql.anywhere&searchWord=${enc(q)}`,
  },
]

/** A short, punctuation-light title query suitable for general catalogues. */
export function catalogueQuery(title: string): string {
  return title.replace(/[《》]/g, '').replace(/\s+/g, ' ').trim()
}
