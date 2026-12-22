# Product page fixtures

Real marketplace product pages, trimmed to what the parsers in
`backend/app/parsers/` read, so tests run without the network.

- `lcsc_<code>.html`: `https://www.lcsc.com/product-detail/<code>.html`, downloaded
  2026-12-22. Only the `<title>` and the `__NEXT_DATA__` script remain, and in
  it only `props.pageProps.webData` without `alternatePartList` (the full page
  is about 400 KB, mostly LCSC's category menu).

When a site changes its pages, download a fresh page, trim it the same way,
and update the parser and its tests together.
