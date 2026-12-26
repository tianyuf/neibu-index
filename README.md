# 全国内部发行图书总目 · 1949—1986

A single-screen search interface for the scanned bibliography **《全国内部发行图书总目（1949—1986）》**: search titles and imprints, narrow by the original classification, year, publisher, place or script, expand a record for its full description, and open the source PDF at the catalog page.

Live site: [tianyuf.github.io/neibu-index](https://tianyuf.github.io/neibu-index/) · Source: [tianyuf/neibu-index](https://github.com/tianyuf/neibu-index)

## Corpus at a glance

- **17,749 records** from 875 classified catalog pages (plus the table of contents)
- **24 top-level classes**, 1,017 subcategories
- **17,420 ordinary books**, 320 minority-language books, 9 Braille books
- **16,189 records** with a recognised publication year between 1949 and 1986
- **776 publishers** and **50 publication places**

Published descriptions of the printed bibliography give 18,301 entries. The difference is mostly lines skipped by the layout model, particularly where a title and imprint share one line; the interface is therefore a discovery aid, with a link to the original scan page in every expanded record.

## What is in the interface

- **One search page:** a search field, compact filters, and a list of matching books — no separate catalog, record page or embedded document viewer.
- **Search** across title, responsibility statement (author/editor/translator), place, publisher, date, extent, format, binding, price, notes and category. Space-separated terms are ANDed; quoted phrases and years also work.
- **Original classification preserved:** choose a top-level class and then a subcategory from the transcribed table of contents; every result shows its full classification path.
- **Filters** for classification, publication year (1949–1986), publisher, place, and section (ordinary books, minority-language books, Braille), plus sorting.
- **Expandable records:** click a title to see the complete bibliographic fields, notes and raw transcription.
- **Original page link:** inside the expanded record, 「查看原书扫描」 opens the source PDF in a new tab at that page (`#page=N`). No PDF.js is bundled.
- **查找此书:** every record carries one-click title searches on WorldCat, Harvard HOLLIS, Internet Archive, Google Books, HathiTrust, the National Library of China OPAC and the CALIS union catalogue of Chinese university libraries.
- **Harvard HOLLIS holdings:** records that have been pre-scraped show matched Harvard catalog records, holding libraries, locations, call numbers and availability, plus a link to the exact HOLLIS record. A green **HOLLIS 馆藏** tag marks books with a matched Harvard holding. HOLLIS fields (title, creator, publisher, location, call number, status) are displayed in their original catalogue form, without translation or localisation.
- **HOLLIS ReCAP records:** records whose best match is an `HVD_RECAP` / `EXTERNAL-P` record are tagged **HOLLIS ReCAP** instead. These belong to the Offsite Shared Collection (ReCAP), which includes partner-library material (Columbia, Princeton, NYPL). HOLLIS shows them with “Check access options” for Harvard affiliates rather than a Harvard location and call number, so they are kept distinct from ordinary Harvard holdings.
- **Shareable URLs:** the query, filters and sort order are stored in the query string.

The interface is a small single-column React page styled in the restrained palette of [wenku-web](https://github.com/tianyuf/wenku-web): white surfaces, light green accent, thin borders and dense catalog typography. It uses system fonts and no UI framework. Catalog data and the source PDF are static assets.

## Data pipeline

The source file is a 1,000-page, 300-dpi scan. Its built-in OCR layer was not used as catalog data because it has a high error rate on names, titles and dates. The source pages were transcribed with [Transcriber](https://github.com/tianyuf/transcriber):

1. **Table of contents** — transcribed line-by-line with Qwen 3.7 Flash where output was not truncated. Missing or truncated contents pages were transcribed from column crops with PaddleOCR-VL. These names build an ordered classification taxonomy.
2. **Catalog body** — PDF pages 19–893 (printed pages 1–875) are two-column pages. Each page was rendered at 300 dpi, split at its vertical gutter, and the column images were transcribed with **PaddleOCR-VL** through Transcriber (`paddle:PaddleOCR-VL-1.6` and `1.8`).
3. **Structuring** — `pipeline/parse_catalog.py` removes running headers and page numbers, recognises category headings, groups fields into records, extracts bibliographic fields and cross-checks years/prices. Unclear text is kept and flagged for review.
4. **Static build** — `pipeline/build_data.py` computes category counts, facets and year buckets and writes `public/data/catalog.json`.

Scripts live in `pipeline/`:

| Script | Purpose |
|---|---|
| `prepare_crops.py` | Render pages externally at 300 dpi, find the two-column gutter and crop each column for transcription |
| `build_categories.py` | Merge the two transcriptions of the table of contents into the ordered category list |
| `parse_catalog.py` | Group transcribed lines into catalog records and parse fields |
| `build_data.py` | Build `public/data/catalog.json`, apply corrections/normalisation and aggregate facets |
| `corrections.json` | Curated fixes for known transcription errors |
| `scrape_hollis.py` | Resumable pre-scrape of Harvard HOLLIS catalog records and holdings |
| `enrich_hollis_holdings.py` | Fetch holding statements (`Holdings v. 1-12`) and availability statements (`from:10 until:11`) for held records |
| `build_hollis.py` | Turn the HOLLIS cache into the static `public/data/hollis.json` |

### Harvard HOLLIS pre-scrape

`pipeline/scrape_hollis.py` uses the public Primo VE endpoints behind `hollis.harvard.edu` (Library Catalog scope only). For each record it runs a title query, verifies candidate titles after traditional→simplified conversion, checks year/volume consistency, then fetches holdings only for accepted matches. Results are appended to `work/hollis_cache.jsonl`, so an interrupted run resumes where it stopped.

```sh
# pilot: every 35th record (about 500 records)
python3 pipeline/scrape_hollis.py --sample-every 35 --workers 4 --delay 0.15 --out work/hollis_cache.jsonl
# or a range / specific ids
python3 pipeline/scrape_hollis.py --start 1 --end 500 --workers 4
python3 pipeline/scrape_hollis.py --ids 38,39,354,9414
# add volume/availability statements to held records (resumable)
python3 pipeline/enrich_hollis_holdings.py --cache work/hollis_cache.jsonl --out work/hollis_enriched.jsonl
# turn the cache into the file read by the site
python3 pipeline/build_hollis.py --overlay work/hollis_enriched.jsonl
```

The holding-details pass uses HOLLIS's per-holding ILS service to record items such as `Holdings v. 1-12` and `from:10 until:11` alongside the library, location, call number and availability. These fields are shown verbatim in English.

The site loads `public/data/hollis.json`; records that have not been pre-scraped simply show the Harvard HOLLIS search link without a holdings badge. The footer reports how many records have been checked.

The pre-scrape distinguishes:

- `held` — a matched HOLLIS record with ordinary Harvard holdings (library, location, call number, status);
- `recap` — a matched `HVD_RECAP` / `EXTERNAL-P` record in the Offsite Shared Collection (ReCAP): no Harvard location is exposed to guests, only “Check access options” for Harvard affiliates;
- `listed` — a catalog record with no holdings and not ReCAP;
- `not_found` — no title match in the pre-scrape.

A full pass takes roughly half an hour at 12 polite concurrent requests and is resumable. Keep concurrency low and re-run only in bounded batches — this is a library catalogue, not a bulk download service.

To regenerate the data (requires Python 3.11 with Pillow and NumPy, `uv`, a Baidu AI Studio PaddleOCR token, and an OpenRouter key for the contents pages):

```sh
# 1. render pages 19–893 at 300 dpi and make column crops
python3 pipeline/prepare_crops.py --renders work/render_catalog --out work/catalog_feed --manifest work/catalog_manifest.json
# 2. transcribe the column crops with Transcriber (resumable)
uv run --project ../transcriber transcriber transcribe work/catalog_feed --model paddle:PaddleOCR-VL-1.8 --out work/catalog_transcript -w 8
# 3. structure the transcription into records
python3 pipeline/parse_catalog.py
# 4. build the JSON consumed by the interface
python3 pipeline/build_data.py
```

The `work/` directory is intentionally not committed; it contains intermediate renders, crops, transcriptions and logs.

## Development

```sh
npm install
npm run dev      # local development server
npm run build    # production build in dist/
npm run preview  # preview the production build
```

## Deployment

Pushes to `main` build and deploy the site through GitHub Actions to GitHub Pages (`tianyuf.github.io/neibu-index`). The workflow is in `.github/workflows/deploy.yml`.

## Limits and verification

- The catalog is machine-transcribed and machine-structured. It is a discovery aid, not a replacement for the printed bibliography.
- PaddleOCR-VL occasionally merges or omits a line, or misreads a digit. Records with missing imprint information or explicit doubt markers are marked **待核** in the interface; missing fields can be checked via the 原书 page link.
- The extraction contains 17,749 records against roughly 18,301 entries in published descriptions of the printed book. Some entries whose titles the model skipped are not recoverable without a second pass; a handful of malformed fragments were filtered out. `pipeline/corrections.json` holds curated fixes for known transcription slips, and `build_data.py` moves appended author/responsibility phrases back out of titles.
- **HOLLIS holdings are a point-in-time pre-scrape**, not a live feed. Matches are accepted only when title (traditional/simplified folded), year/volume and basic publication evidence agree, but a title can still have several editions; inspect the linked HOLLIS record before requesting a copy. Availability and call numbers change.
- Where a line cannot be assigned to a bibliographic field, it remains in the record's raw transcription. Nothing is silently discarded.
- Catalog page numbers are the printed page numbers of the classified catalog. PDF pages are offset by 18 (`PDF page = printed page + 18`).

Source: 《全国内部发行图书总目（1949—1986）》, 中国版本图书馆编, 中华书局, 1988.
