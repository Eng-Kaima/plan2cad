// A stand-in for the artifact runtime (window.claude) for browser tests of ui/plan2cad.html — only what the page calls.
// Configured before the page's script runs through window.__fakeInit:
//   {docs: {"plan2cad/job": {...}, "cmds/170…": {...}},   documents the store holds
//    cache: {"plan2cad/job": {...}},                       a copy kept from an earlier visit: delivered first, fromCache:true
//    delays: {db: 50, assets: 0, comments: 0},             ms until use(name) answers; "never" = no answer
//    missing: ["db"],                                      capabilities that answer null
//    latency: 30,                                          ms until the store confirms a subscription
//    sess: "available", sendFail: false, uploadFail: false}
// The test drives it through window.__fake: write(path, data) / merge(path, patch) / remove(path) act as the session does.
(() => {
  const cfg = Object.assign({docs: {}, cache: null, delays: {}, missing: [], latency: 30, sess: "available"}, window.__fakeInit || {});
  const docs = new Map(Object.entries(cfg.docs || {}));
  const docL = new Map(), colL = new Map();
  const parent = p => p.split("/").slice(0, -1).join("/"), last = p => p.split("/").pop();
  const clone = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  const dsnap = (path, src, fromCache) => { const v = src.get(path); return Object.freeze({id: last(path), exists: v !== undefined,
    data: () => (v === undefined ? undefined : Object.freeze(clone(v))), metadata: {fromCache: !!fromCache, hasPendingWrites: false}}); };
  const qsnap = (col, src, fromCache) => { const ds = [...src.keys()].filter(p => parent(p) === col).sort().map(p => dsnap(p, src, fromCache));
    return {docs: ds, size: ds.length, empty: !ds.length, docChanges: () => [], metadata: {fromCache: !!fromCache, hasPendingWrites: false}}; };
  const notify = path => {
    (docL.get(path) || []).forEach(fn => setTimeout(() => fn(dsnap(path, docs, false)), 0));
    (colL.get(parent(path)) || []).forEach(fn => setTimeout(() => fn(qsnap(parent(path), docs, false)), 0));
  };
  const sub = (map, key, fn, make) => {
    if (!map.has(key)) map.set(key, new Set());
    let on = true; const call = (src, fc) => { if (on) fn(make(src, fc)); };
    if (cfg.cache) setTimeout(() => call(new Map(Object.entries(cfg.cache)), true), 0);
    setTimeout(() => { map.get(key).add(fn); call(docs, false); }, cfg.latency);
    return () => { on = false; map.get(key)?.delete(fn); };
  };
  const docRef = path => ({
    get: async () => dsnap(path, docs, false),
    set: async v => { docs.set(path, clone(v)); notify(path); },
    update: async v => { docs.set(path, Object.assign({}, docs.get(path) || {}, clone(v))); notify(path); },
    delete: async () => { docs.delete(path); notify(path); },
    onSnapshot: (fn) => sub(docL, path, fn, (src, fc) => dsnap(path, src, fc)),
    collection: c => colRef(path + "/" + c),
  });
  const colRef = col => ({ path: col, doc: id => docRef(col + "/" + id), get: async () => qsnap(col, docs, false),
    onSnapshot: (fn) => sub(colL, col, fn, (src, fc) => qsnap(col, src, fc)) });
  const fake = window.__fake = {sent: [], uploads: 0, sess: cfg.sess, sendFail: !!cfg.sendFail, uploadFail: !!cfg.uploadFail, docs,
    write: (p, v) => { docs.set(p, clone(v)); notify(p); }, merge: (p, v) => { docs.set(p, Object.assign({}, docs.get(p) || {}, clone(v))); notify(p); },
    remove: p => { docs.delete(p); notify(p); }, read: p => clone(docs.get(p)),
    list: col => [...docs.keys()].filter(p => parent(p) === col).sort().map(p => Object.assign({id: last(p)}, clone(docs.get(p))))};
  const ns = {
    db: {doc: docRef, collection: colRef},
    assets: {upload: async f => { if (fake.uploadFail) throw {code: "unavailable", message: "upload failed"}; fake.uploads++; return {id: "asset" + fake.uploads, url: "data:,", sizeBytes: f.size, contentType: f.type}; }},
    comments: {canSendToClaude: async () => fake.sess, anchorFor: async () => ({path: "act", x: 0, y: 0}),
      sendToClaude: async ({text}) => { if (fake.sendFail) throw {code: "consent_required", message: "no gesture"}; fake.sent.push(text); return {threadId: "t" + fake.sent.length, commentId: "c" + fake.sent.length}; }},
  };
  window.claude = {use: name => new Promise(res => { const d = (cfg.delays || {})[name] ?? 20; if (d === "never") return;
    setTimeout(() => res((cfg.missing || []).includes(name) ? null : (ns[name] || null)), d); })};
})();
