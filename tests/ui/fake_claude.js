// A stand-in for the artifact runtime (window.claude) for browser tests of ui/plan2cad.html — only what the page calls.
// Configured before the page's script runs through window.__fakeInit:
//   {docs: {"plan2cad/job": {...}, "plan2cad/job/floors/p1": {...}, "plan2cad/job/floors/p1/stages/wall_ext": {...}, "cmds/170…": {...}},
//    cache: {"plan2cad/job": {...}},                       a copy kept from an earlier visit: delivered first, fromCache:true
//    delays: {db: 50, assets: 0, comments: 0},             ms until use(name) answers; "never" = no answer
//    missing: ["db"],                                      capabilities that answer null
//    latency: 30,                                          ms until the store confirms a subscription; or per path:
//             {"plan2cad/job": 30, cmds: 30, default: 3000}  (a document's path, a collection's path)
//    sess: "available", sendFail: false, uploadFail: false, uploadMs: 0}       uploadMs: how long an upload takes
//    lateActivation: true — the page reads the click as over (navigator.userActivation.isActive false): a send that took too long
// assets.upload(blob, {type}) keeps what was uploaded as text (window.__fake.texts[id]) and, like the real store, takes text as
// UTF-8 only — a file in another encoding is rejected.
// The test drives it through window.__fake: write(path, data) / merge(path, patch) / remove(path) act as the session does.
// update() behaves as the real store does: it needs the document to exist, merges nested objects recursively, and replaces
// arrays, plain values and null whole (a nested field written by hand is never removed by a later update); a field written as
// {"__delete__": true} is removed. set() never takes that marker.
// The asset store serves JSON the session uploaded: window.__fake.blobs[id] = {...} is what fetch("/_blob/<id>") returns
// (blobFail: true — the fetch answers 404).
// A DWG the client picks is read by libredwg-web in the page; here window.__plan2cadDwg stands in for loading it (cfg.dwg):
//   "ok" (default) — dwg_write_dxf takes a "DWG" that is "AC1032" + a DXF and gives back the DXF; "convertFail" — it gives null;
//   "loadFail" — the library does not load. window.__fake.dwgLoads counts the loads.
(() => {
  const cfg = Object.assign({docs: {}, cache: null, delays: {}, missing: [], latency: 30, sess: "available"}, window.__fakeInit || {});
  if (cfg.lateActivation) Object.defineProperty(navigator, "userActivation", {configurable: true, get: () => ({isActive: false, hasBeenActive: true})});
  const docs = new Map(Object.entries(cfg.docs || {}));
  const docL = new Map(), colL = new Map();
  const parent = p => p.split("/").slice(0, -1).join("/"), last = p => p.split("/").pop();
  const clone = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  const isObj = v => v !== null && typeof v === "object" && !Array.isArray(v);
  const deep = (a, b) => { const o = Object.assign({}, isObj(a) ? a : {}); for (const k of Object.keys(b)) {
    if (isObj(b[k]) && b[k].__delete__ === true) delete o[k]; else o[k] = isObj(b[k]) ? deep(o[k], b[k]) : b[k]; } return o; };
  const dsnap = (path, src, fromCache) => { const v = src.get(path); return Object.freeze({id: last(path), exists: v !== undefined,
    data: () => (v === undefined ? undefined : Object.freeze(clone(v))), metadata: {fromCache: !!fromCache, hasPendingWrites: false}}); };
  const qsnap = (col, src, fromCache) => { const ds = [...src.keys()].filter(p => parent(p) === col).sort().map(p => dsnap(p, src, fromCache));
    return {docs: ds, size: ds.length, empty: !ds.length, docChanges: () => [], metadata: {fromCache: !!fromCache, hasPendingWrites: false}}; };
  const notify = path => {
    const mute = cfg.mute || [], cached = cfg.cachedCol || [];   // a listener that goes quiet / a collection whose docs come fromCache
    if (!mute.includes(path)) (docL.get(path) || []).forEach(fn => setTimeout(() => fn(dsnap(path, docs, false)), 0));
    if (!mute.includes(parent(path))) (colL.get(parent(path)) || []).forEach(fn => setTimeout(() => fn(qsnap(parent(path), docs, cached.includes(parent(path)))), 0));
  };
  const sub = (map, key, fn, make) => {
    if (!map.has(key)) map.set(key, new Set());
    let on = true; const call = (src, fc) => { if (on) fn(make(src, fc)); };
    if (cfg.cache) setTimeout(() => call(new Map(Object.entries(cfg.cache)), true), 0);
    const wait = typeof cfg.latency === "object" ? (cfg.latency[key] ?? cfg.latency.default ?? 30) : cfg.latency;
    if (wait !== "never") setTimeout(() => { map.get(key).add(fn); call(docs, false); }, wait);
    return () => { on = false; map.get(key)?.delete(fn); };
  };
  const docRef = path => ({
    get: async () => dsnap(path, docs, false),
    set: async v => { if (JSON.stringify(v).includes('"__delete__"')) throw {code: "invalid_argument", message: "set takes no __delete__"};
      fake.writes.push(["set", path]); docs.set(path, clone(v)); notify(path); },
    update: async v => { if (!docs.has(path)) throw {code: "invalid_argument", message: "update needs an existing document"};
      fake.writes.push(["update", path]); docs.set(path, deep(docs.get(path), clone(v))); notify(path); },
    delete: async () => { docs.delete(path); notify(path); },
    onSnapshot: (fn) => sub(docL, path, fn, (src, fc) => dsnap(path, src, fc)),
    collection: c => colRef(path + "/" + c),
  });
  const colRef = col => ({ path: col, doc: id => docRef(col + "/" + id), get: async () => qsnap(col, docs, false),
    onSnapshot: (fn) => sub(colL, col, fn, (src, fc) => qsnap(col, src, fc)) });
  const fake = window.__fake = {sent: [], writes: [], uploads: 0, texts: {}, blobs: Object.assign({}, cfg.blobs || {}), blobFail: !!cfg.blobFail, sess: cfg.sess, sendFail: !!cfg.sendFail, uploadFail: !!cfg.uploadFail, docs,
    write: (p, v) => { docs.set(p, clone(v)); notify(p); }, merge: (p, v) => { docs.set(p, deep(docs.get(p) || {}, clone(v))); notify(p); },
    remove: p => { docs.delete(p); notify(p); }, read: p => clone(docs.get(p)),
    list: col => [...docs.keys()].filter(p => parent(p) === col).sort().map(p => Object.assign({id: last(p)}, clone(docs.get(p))))};
  const ns = {
    db: {doc: docRef, collection: colRef},
    assets: {upload: async (f, o) => { if (cfg.uploadMs) await new Promise(r => setTimeout(r, cfg.uploadMs));
      if (fake.uploadFail) throw {code: "unavailable", message: "upload failed"};
      const type = (o && o.type) || f.type; let text = null;
      if (type === "text/plain") { try { text = new TextDecoder("utf-8", {fatal: true}).decode(new Uint8Array(await f.arrayBuffer())); }
        catch (e) { throw {code: "invalid_request", message: "text must be valid UTF-8"}; } }
      fake.uploads++; if (text !== null) fake.texts["asset" + fake.uploads] = text;
      return {id: "asset" + fake.uploads, url: "data:,", sizeBytes: f.size, contentType: type}; }},
    comments: {canSendToClaude: async () => fake.sess, anchorFor: async () => ({path: "act", x: 0, y: 0}),
      sendToClaude: async ({text}) => { if (fake.sendFail) throw {code: "consent_required", message: "no gesture"}; fake.sent.push(text); return {threadId: "t" + fake.sent.length, commentId: "c" + fake.sent.length}; }},
  };
  window.__plan2cadDwg = async () => { fake.dwgLoads = (fake.dwgLoads || 0) + 1;
    if (cfg.dwg === "loadFail") throw new Error("libredwg-web did not load");
    return {dwg_write_dxf: buf => { const b = new Uint8Array(buf); if (cfg.dwg === "convertFail" || String.fromCharCode(...b.subarray(0, 6)) !== "AC1032") return null;
      return b.slice(6); }}; };
  const realFetch = window.fetch.bind(window);
  window.fetch = async (u, o) => { const m = /\/_blob\/([\w.-]+)$/.exec(String(u)); if (!m) return realFetch(u, o);
    const b = fake.blobs[m[1]]; if (fake.blobFail || b === undefined) return new Response("not found", {status: 404});
    return new Response(JSON.stringify(b), {status: 200, headers: {"Content-Type": "application/json"}}); };
  window.claude = {use: name => new Promise(res => { const d = (cfg.delays || {})[name] ?? 20; if (d === "never") return;
    setTimeout(() => res((cfg.missing || []).includes(name) ? null : (ns[name] || null)), d); })};
})();
