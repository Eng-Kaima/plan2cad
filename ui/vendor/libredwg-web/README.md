# libredwg-web (vendored)

- Source: npm package `@mlightcad/libredwg-web` version 0.9.0 (https://github.com/mlightcad/libredwg-web), files `dist/libredwg-web.js`, `wasm/libredwg-web.js`, `wasm/libredwg-web.wasm`, unchanged.
- License: GPL-3.0 (the package's `license` field; the package ships no license file, so `LICENSE` here is the GPL-3.0 text from gnu.org).
- Use: the tool page (`ui/plan2cad.html`) loads it only when the client picks a DWG file as an edited drawing, and converts it to DXF in the browser (`dwg_write_dxf`). The files are published with the page (same origin): the page cannot load scripts from a CDN.
- Keep the layout: `dist/libredwg-web.js` imports `../wasm/libredwg-web.js`. Publish `wasm/libredwg-web.wasm` with content type `application/wasm`.
