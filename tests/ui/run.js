// Browser checks of ui/plan2cad.html against a stand-in for the artifact runtime (fake_claude.js).
// Developer tool — needs Node with Playwright and Chromium; the client's run uses tests/test_engine.py only.
// usage: node tests/ui/run.js [--shots=<dir>] [--page=<html>] [--only=<name>] [--width=<px>] [--observe]
//   --shots    save a screenshot per scenario        --page     another copy of the page (e.g. an older version)
//   --width    the window's width (1280); 794 is the tool beside the chat in the desktop app
//   --observe  print what the page shows, check nothing (to see how an older version behaves in the same states)
// Every state that the store can be in is also given to engine/tool_state.py: the page and the script must agree on
// whether "מאשר" is open and on the text the client sees.
let {chromium} = (() => { try { return require("playwright"); } catch(e) { return require("playwright-core"); } })();   // PW_CHROME=<path> → a Chrome already on the computer
const path = require("path"), fs = require("fs"), os = require("os"), cp = require("child_process");

const arg = k => { const a = process.argv.find(x => x.startsWith("--" + k)); return a ? (a.includes("=") ? a.split("=").slice(1).join("=") : true) : null; };
const ROOT = path.resolve(__dirname, "..", ".."), PAGE = path.resolve(arg("page") || path.join(ROOT, "ui", "plan2cad.html"));
const PY = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
const FAKE = path.join(__dirname, "fake_claude.js"), SHOTS = arg("shots"), ONLY = arg("only"), OBSERVE = !!arg("observe"), WIDTH = +arg("width") || 1280;
const T0 = Date.UTC(2026, 11, 9, 12, 0, 0), ago = s => new Date(T0 - s * 1000).toISOString(), id = s => String(T0 - s * 1000);

// the store: one job, a floor per marked plan, 15 categories per floor
const V = [[0, 0], [1240, 0], [1240, 520], [1050, 710], [600, 712], [560, 980], [0, 980]];
const JOB = {id: "20261209-1200", jobName: "20261209-1200", provider: "gdrive", folder_id: "F", files: {}, step: "upload", autopilot: false, dwgReader: {checkedAt: "2026-12-09T12:00:00Z"}};   // the switch off: a stop after every stage (the autopilot runs are their own scenarios)
const SRC = {assetId: "a0", name: "sheet_A1.pdf", type: "application/pdf", at: ago(60), sentAt: ago(60)};   // sentAt: Claude was told about the file
const plan = (n, name, px) => ({id: "p" + n, kind: "plan", name, page: 1, px, n});
const SEC = {id: "s1", kind: "section", name: "חתך A-A", page: 1, px: [160, 1000, 1100, 1500]};
const SHEET3 = {status: "ready", rev: 1, pages: [{n: 1, w: 2400, h: 1680}], note: "", selected: null, confirmedAt: null,
  items: [plan(1, "קומת קרקע", [160, 120, 820, 900]), plan(2, "קומה א׳", [880, 120, 1540, 900]), plan(3, "גג", [1600, 120, 2260, 900]),
    SEC, {id: "e1", kind: "elevation", name: "חזית דרומית", page: 1, px: [1300, 1000, 2260, 1500]}]};
const SHEET1 = {...SHEET3, items: [plan(1, "קומת קרקע", [500, 200, 1900, 1400])]};
const UP3 = {...JOB, source: SRC, sheet: SHEET3, sheetViews: ["v1"]};
const DRAW = (sheet = SHEET1, sel = null) => ({...JOB, step: "draw", source: SRC,
  sheet: {...sheet, status: "confirmed", selected: sel || sheet.items.filter(i => i.kind === "plan").map(i => i.id), confirmedAt: ago(50)}});
const FLOOR = (extra = {}) => ({n: 1, name: "קומת קרקע", step: "trace", startedAt: ago(50), ...extra});
const OUTLINE = {rev: 1, vertices: V, note: ""};
const FINAL = FLOOR({step: "draw", outline: {...OUTLINE, status: "final"}});
const working = {cmd: "plans:confirmed", t0: T0 - 50000, status: "sent", local: {status: "working"}};
const docs = (job, floors = {}, stages = {}, cmds = {}) => { const d = {"plan2cad/job": job};
  for (const [f, v] of Object.entries(floors)) d["plan2cad/job/floors/" + f] = v;
  for (const [f, S] of Object.entries(stages)) for (const [k, v] of Object.entries(S)) d[`plan2cad/job/floors/${f}/stages/${k}`] = v;
  for (const [k, v] of Object.entries(cmds)) d["cmds/" + k] = v; return d; };
const KEYS = ["wall_ext", "slab", "column", "window", "door_ext", "wall_view", "wall_int", "door_int", "stairs", "sanitary", "furniture", "kitchen", "dims", "text", "sections"];
const approvedTo = n => Object.fromEntries(KEYS.slice(0, n).map(k => [k, {status: "approved", history: []}]));
const LAYERS = () => docs({...DRAW(SHEET3, ["p1", "p3"]), step: "layers"}, {p1: FINAL, p3: {...FINAL, n: 3, name: "גג"}}, {p1: approvedTo(15), p3: approvedTo(15)});   // every floor approved, the layers screen before the press
const W = v => ({v, file_id: "ID" + v, title: "work_1_v" + v + ".dxf", sha: "s" + v, t: T0});   // a version of floor 1's working file in the drive
const U = id => "https://drive.google.com/uc?export=download&id=" + id;                            // the drive's own download link
const AUTO = n => Object.fromEntries(KEYS.slice(0, n).map(k => [k, {status: "auto_done", note: "", history: []}]));   // stages the autopilot finished
const auto = j => { const {autopilot, ...r} = j; return r; };                                                     // a job with no switch field: the autopilot is on
const NOTES = (sel = ["p1"]) => ({...auto(DRAW(SHEET3, sel)), step: "notes"});                                   // the notes step after an autopilot run
const NFL = {p1: FINAL, p2: {...FINAL, n: 2, name: "קומה א׳"}, p3: {...FINAL, n: 3, name: "גג"}};
const at = (path, page) => fake(page, "read", path);
const WIN = {...approvedTo(3), window: {status: "ready", note: "רוחב החלון במטבח נמדד מהתמונה.", history: []}};   // the mock-up's moment: stage 5 of 16 waits

let failed = 0, n = 0;
const errors = [], opened = [];   // opened: the pages of the scenario that runs now
function check(name, cond, detail) { n++; if (!cond) { failed++; console.log("  FAIL", name, detail === undefined ? "" : JSON.stringify(detail)); } }

async function open(browser, init, size, opt) {   // opt: more of the context, e.g. {hasTouch: true, isMobile: true} for a phone
  const ctx = await browser.newContext({viewport: size || {width: WIDTH, height: 900}, deviceScaleFactor: SHOTS ? 2 : 1, locale: "he-IL", ...(opt || {})});
  const page = await ctx.newPage();
  await page.clock.install({time: T0});
  if (init) { await page.addInitScript(i => { window.__fakeInit = i; }, init); await page.addInitScript({path: FAKE}); }
  page.on("pageerror", e => errors.push(String(e)));
  await page.goto("file://" + PAGE);
  await page.clock.runFor(300);
  opened.push(page);
  return page;
}
// what the client sees: the screen, its one line of state ("act"), and whether "מאשר" can be pressed
// the tags on the uploaded sheet, as they lie on the screen
const TAGS = () => { const box = document.getElementById("cfSheet"), R = e => e.getBoundingClientRect(), bx = R(box), sv = R(box.querySelector("svg"));
  const tags = [...box.querySelectorAll(".sh-item")].map(g => { const t = R(g.querySelector(".sh-tagbg")), x = R(g.querySelector(".sh-tagtx")), f = R(g.frame);
    return {id: g.dataset.plan || g.querySelector(".sh-tagtx").textContent, l: t.left, r: t.right, t: t.top, b: t.bottom, w: Math.round(t.width), h: Math.round(t.height),
      fits: x.left >= t.left - 1 && x.right <= t.right + 1, seen: t.left >= bx.left && t.right <= bx.right, frameSeen: f.left >= bx.left && f.right <= bx.right}; });
  return {page: document.documentElement.scrollWidth, win: innerWidth, h: Math.round(sv.height), inner: box.scrollWidth > box.clientWidth, tags,
    apart: tags.every((a, i) => tags.every((c, j) => i >= j || a.r <= c.l || c.r <= a.l || a.b <= c.t || c.b <= a.t)),
    inside: tags.every(a => a.l >= sv.left - 1 && a.r <= sv.right + 1 && a.t >= sv.top - 1 && a.b <= sv.bottom + 1), fits: tags.every(a => a.fits)}; };
const ui = page => page.evaluate(() => { const $ = i => document.getElementById(i), shown = e => !!e && !e.closest("[hidden]");
  const screen = !$("s-upload").hidden ? "upload" : !$("s-draw").hidden ? ($("r3").classList.contains("on") ? "notes" : "draw") : "layers", conf = screen === "upload" && !$("cfZone").hidden, dr = screen === "draw" || screen === "notes";
  const li0 = document.querySelector("#catList li.cat"), cur = document.querySelector("#catList li.cat.cur");
  return {screen, conf, badge: $("modeBadge").textContent,
    act: screen === "upload" ? (conf ? $("cfQ").textContent : $("upTitle").textContent) : dr ? $("bnTitle").textContent : $("lyStatus").textContent,
    approve: screen === "upload" ? (conf && !$("cfApprove").disabled) : dr ? (shown($("oApprove")) && !$("oApprove").disabled && $("oMainT").textContent === "מאשר") : false,
    main: $("oMainT").textContent + "|" + $("oMainS").textContent, mainOn: !$("oApprove").disabled, sub: $("cfSub").textContent,
    stage0: li0 ? li0.className : "", cur: cur ? cur.querySelector(".nm").textContent : "", curCls: cur ? cur.className : "",
    cover: $("cover").hidden ? null : $("cover").textContent.trim(), upload: screen === "upload" && shown($("upWrap")), file: $("upFile").hidden ? "" : $("upFile").textContent,
    drawn: $("dsvg").childElementCount, stuck: screen === "upload" ? !$("upStuck").hidden : !$("stuckBtn").hidden,
    note: screen === "upload" ? ($("upNote").hidden ? "" : $("upNote").textContent) : ($("actNote").hidden ? "" : $("actNote").textContent),
    retry: shown($(screen === "upload" ? (conf ? "cfRetry" : "upRetry") : "retry")) ? $(screen === "upload" ? (conf ? "cfRetryTxt" : "upRetryTxt") : "retryTxt").textContent : "",
    bar: screen === "upload" ? document.querySelector("#upBar i").style.width : $("bnFill").style.width, meta: $("bnMeta").textContent,
    moving: (screen === "upload" ? $("upBar") : $("bnFill").parentElement).classList.contains("moving"),   // work with no known length: the bar moves, it does not fill
    times: /נותרו|דק׳|דקות/.test(document.body.innerText),                                                   // no time is promised anywhere
    tabs: $("tabs").hidden ? [] : [...document.querySelectorAll("#tabs .tab")].map(t => [...t.children].map(c => c.textContent).join("/") + (t.classList.contains("on") ? " on" : "") + (t.disabled ? " x" : "")),
    btns: [!$("oComments").disabled, $("oEdit").hidden ? !$("oFix").disabled : $("oEdit").hasAttribute("href"), !$("oChat").disabled],
    edit: $("oEdit").hidden ? "upload" : "download", sure: !$("sure").hidden, fix: $("fixNote").hidden ? "" : $("fixNote").textContent,   // editing in AutoCAD: which button, the question, why a file was not taken
    dl: {off: $("dlBtn").classList.contains("off"), href: $("dlBtn").getAttribute("href"), menu: $("dlMenu").hidden ? null : [...$("dlMenu").querySelectorAll("a")].map(a => a.textContent + " -> " + a.getAttribute("href"))},
    ask: $("oChat").classList.contains("ask"), chatLine: !$("chatLine").hidden, cm: !$("cm").hidden,
    rail: [...document.querySelectorAll(".rail button")].map(b => b.querySelector(".t").textContent + ":" + (b.classList.contains("on") ? "on" : b.classList.contains("done") ? "done" : "-") + (b.disabled ? ":x" : "")),
    conn: (screen === "upload" ? (conf ? $("cfConn") : $("upConn")) : $("connTxt")).textContent, title: $("viewTitle").textContent + $("viewSub").textContent,
    sw: (b => !shown(b) ? "" : (b.getAttribute("aria-checked") === "true" ? "on" : "off") + (b.disabled ? ":x" : "") + "|" + b.querySelector(".swt span").textContent)($(conf ? "cfSw" : "sw")),   // the autopilot switch on screen: on/off, :x = locked, and its line
    demoBar: !$("demoBar").hidden,
    // the notes step: the stage picked, the two fixes (pressable?), the note box and its "✓ נשמר"
    sel: (e => e ? e.querySelector(".nm").textContent : "")(document.querySelector("#catList li.cat.sel")),
    nfix: shown($("nMain")) ? [!$("nFix").disabled, !$("nAll").disabled] : null, saved: shown($("cmSaved")), cmText: $("cmText").value, cmOff: $("cmText").disabled,
    cls: Object.fromEntries([...document.querySelectorAll("#catList li.cat")].map(li => [li.querySelector(".nm").textContent, (li.className.match(/\bs-(\w+)/) || [])[1]]))}; });
const fake = (page, f, ...a) => page.evaluate(([f, a]) => window.__fake[f](...a), [f, a]);
// the layers screen: what is open, which tags were moved off their default layer, and how a tag answers a finger
const lay = page => page.evaluate(() => { const $ = i => document.getElementById(i), job = window.__fake.read("plan2cad/job") || {};
  return {next: $("layersNext").disabled, sug: $("sugOnly").disabled, after: !!$("lyAfter") && !$("lyAfter").hidden, msg: !$("layersMsg").hidden, status: $("lyStatus").textContent,
    locked: document.querySelector("table.layers").classList.contains("locked"), sel: [...document.querySelectorAll("#layerRows .chip.sel")].map(c => c.dataset.role),
    moved: (job.layers || []).filter(l => JSON.stringify(l.roles) !== JSON.stringify(l.sugRoles)).map(l => l.name + ":" + (l.roles || []).join("+")).join(" "),
    ls: job.layersStatus ?? null, touch: getComputedStyle(document.querySelector("#layerRows .chip")).touchAction,
    // a tap must not leave a word selected: Chrome on a phone opens its search bar on it and the tap is lost (1000-009)
    selText: String(window.getSelection() || ""), noSel: [...document.querySelectorAll("#layerRows .lname, #layerRows .chip .tx")].every(e => getComputedStyle(e).userSelect === "none"),
    callout: getComputedStyle(document.querySelector("#layerRows td")).webkitTouchCallout ?? "none", chipRole: document.querySelector("#layerRows .chip").getAttribute("role"),
    done: !document.getElementById("lyDone").hidden, table: !document.getElementById("lyTbl").hidden,
    doneT: document.getElementById("lyDoneT").textContent, doneDl: [...document.querySelectorAll("#lyDoneDl a")].map(a => a.textContent + " -> " + a.getAttribute("href")),
    sw: Math.round(document.querySelector("#layerRows .sw").getBoundingClientRect().width)}; });
const cell = (page, row, sel) => page.evaluate(([r, s]) => { const e = document.querySelector(`#layerRows tr:nth-child(${r}) ${s}`); e.scrollIntoView({block: "center"});
  const R = e.getBoundingClientRect(); return [R.left + R.width / 2, R.top + R.height / 2]; }, [row, sel]);
const dragTag = async (page, from, to) => { await page.mouse.move(...await cell(page, from, ".chip")); await page.mouse.down();
  await page.mouse.move(...await cell(page, to, "td"), {steps: 6}); await page.mouse.up(); await page.clock.runFor(100); };
// a finger that goes down on a tag and slides to another row, as the page hears it when the browser does not scroll (touch-action: none)
const fingerSwipe = (page, from, to) => page.evaluate(([a, b]) => { const c = document.querySelector(`#layerRows tr:nth-child(${a}) .chip`); c.scrollIntoView({block: "center"});
  const R = e => e.getBoundingClientRect(), p0 = R(c), t = R(document.querySelector(`#layerRows tr:nth-child(${b}) td`)), x0 = p0.left + p0.width / 2, y0 = p0.top + p0.height / 2, x1 = t.left + t.width / 2, y1 = t.top + t.height / 2;
  const ev = (type, x, y) => new PointerEvent(type, {pointerType: "touch", pointerId: 7, isPrimary: true, bubbles: true, cancelable: true, clientX: x, clientY: y});
  c.dispatchEvent(ev("pointerdown", x0, y0)); for (let i = 1; i <= 5; i++) window.dispatchEvent(ev("pointermove", x0 + (x1 - x0) * i / 5, y0 + (y1 - y0) * i / 5));
  window.dispatchEvent(ev("pointerup", x1, y1)); }, [from, to]);
const sent = page => page.evaluate(() => window.__fake.sent);
async function shot(page, name) { if (SHOTS) { fs.mkdirSync(SHOTS, {recursive: true}); await page.screenshot({path: path.join(SHOTS, name + ".png"), fullPage: true}); } }
const zero = w => ["0px", "0", "0%", ""].includes(w);

const scenarios = {
  // ---- connecting: no plan of any kind before the store answered ----
  async connecting(b) {
    const p = await open(b, {delays: {db: "never"}}); let s = await ui(p); await shot(p, "01-connecting");
    check("badge", s.badge === "מתחבר…", s); check("text", s.screen === "upload" && s.act === "מתחבר…", s);
    check("nothing to press", s.drawn === 0 && !s.upload && !s.approve && !s.stuck, s);
    await p.clock.runFor(10500); s = await ui(p);
    check("says the data is late", s.act === "החיבור מתעכב — ממתין לנתונים" && !s.upload, s); return s;
  },
  async cached_old_plan(b) { // a copy of an earlier work kept by the browser must not flash before the store's answer
    const p = await open(b, {latency: 3000, cache: docs(DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated"}})}), docs: docs(JOB)});
    let s = await ui(p); await shot(p, "02-cached-copy-not-shown");
    check("cached copy not shown", s.screen === "upload" && s.drawn === 0 && s.act === "מתחבר…" && !s.approve, s);
    await p.clock.runFor(3200); s = await ui(p);
    check("then the real state", s.badge === JOB.jobName && s.act === "העלה תמונה או PDF של התוכנית" && s.upload, s); return s;
  },
  // ---- an update the session left as an asset: the page writes it (a write from a file asks the client every time) ----
  async patch_from_asset(b) {
    const fl = FLOOR({outline: {...OUTLINE, status: "comments", stale: [1]}, patch: {asset: "j1", at: ago(1)}});
    const blob = {outline: {rev: 2, status: "updated", vertices: V, note: "", stale: {__delete__: true}}};
    const p = await open(b, {docs: docs(DRAW(), {p1: fl}), blobs: {j1: blob}}); await p.clock.runFor(500);
    const f = await p.evaluate(() => window.__fake.read("plan2cad/job/floors/p1")), s = await ui(p);
    check("the floor is written whole, as the update merges", !f.patch && f.outline.rev === 2 && f.outline.status === "updated" && !("stale" in f.outline) && f.name === "קומת קרקע", f);
    check("and the outline waits for approval", s.approve && s.act === "מחכה לאישורך", s);
    const q = await open(b, {docs: docs({...UP3, sheet: null, patch: {asset: "j2", at: ago(1)}}), blobs: {j2: {sheet: SHEET3}}}); await q.clock.runFor(500);
    const j = await q.evaluate(() => window.__fake.read("plan2cad/job")), t = await ui(q);
    check("the sheet arrives the same way", !j.patch && j.sheet && j.sheet.status === "ready" && t.conf, {j: !!j.sheet, t});
    const r = await open(b, {docs: docs(DRAW(), {p1: fl}), blobFail: true}); await r.clock.runFor(500);
    const g = await r.evaluate(() => window.__fake.read("plan2cad/job/floors/p1"));
    check("an asset that cannot be read is said in the document, the pointer stays", g.patch.asset === "j1" && g.patchError.asset === "j1" && /404/.test(g.patchError.message) && g.outline.rev === 1, g);
    return s;
  },
  // 1.2.4 test run: the outline sent as an asset while the tool was open stayed unwritten (2 minutes, "open the tool")
  async patch_when_the_store_is_quiet(b) {
    const blob = {outline: {rev: 2, status: "updated", vertices: V, note: ""}};
    const run = async (opt, cmd) => { const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "comments"}})}, {}, cmd), blobs: {j9: blob}, ...opt});
      await p.clock.runFor(500); await fake(p, "merge", "plan2cad/job/floors/p1", {patch: {asset: "j9"}}); await p.clock.runFor(16000);
      return p.evaluate(() => window.__fake.read("plan2cad/job/floors/p1")); };
    const w = {[id(60)]: {cmd: "outline:comments", floor: "p1", t0: T0 - 5000, status: "sent", local: {status: "working"}}};
    let f = await run({cachedCol: ["plan2cad/job/floors"]}, w);
    check("a floor that comes fromCache is read again and written", !f.patch && f.outline.rev === 2, f);
    f = await run({mute: ["plan2cad/job/floors"]}, w);
    check("a listener gone quiet: the page finds the update itself while a command works", !f.patch && f.outline.rev === 2, f);
    f = await run({mute: ["plan2cad/job/floors"]}, {});
    check("no command at work: no reads every 15 s", f.patch && f.patch.asset === "j9", f);
    return {};
  },
  async quiet_command(b) { // a command at work and nothing changes for 5 minutes: the session may wait for a permission in the chat
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR()}, {}, open1)}); await p.clock.runFor(4 * 60000); let s = await ui(p);
    check("4 minutes: work, no line", s.act === "מנתח את התמונה…" && s.note === "" && !s.stuck, s);
    await p.clock.runFor(70000); s = await ui(p); await shot(p, "quiet-draw");
    check("5 minutes: the work goes on, a line points to the chat", s.act === "מנתח את התמונה…" && !s.stuck && /ייתכן ש-Claude מחכה לאישור/.test(s.note), s);
    await fake(p, "merge", "plan2cad/job/floors/p1", {outlineEta: {startedAt: ago(0)}}); await p.clock.runFor(2500); s = await ui(p);
    check("a change in the store takes the line away", s.note === "", s);
    const q = await open(b, {docs: docs({...UP3, sheet: null}, {}, {}, {[id(50)]: {cmd: "source", t0: T0 - 50000, status: "sent", local: {status: "working"}}})});
    await q.clock.runFor(5.5 * 60000); s = await ui(q); await shot(q, "quiet-upload");
    check("the same on the upload screen", s.act === "מזהה את התוכניות בקובץ…" && /ייתכן ש-Claude מחכה לאישור/.test(s.note) && !s.stuck, s); return s;
  },
  async phone_has_no_autocad_buttons(b) { // a phone: the file is downloaded from the top bar only
    const d = docs({...DRAW(SHEET3), files: {work_1: [W(3)]}}, {p1: FINAL}, {p1: WIN});
    const vis = pg => pg.evaluate(() => ["oEdit", "oFix", "dlBtn"].map(i => getComputedStyle(document.getElementById(i)).display !== "none"));
    const p = await open(b, {docs: d}, {width: 390, height: 800}); await p.clock.runFor(500); await shot(p, "phone-ready");
    const v = await vis(p); check("phone: no AutoCAD buttons, the top bar's download stays", !v[0] && !v[1] && v[2], v);
    const q = await open(b, {docs: d}, {width: 794, height: 900}); await q.clock.runFor(500);
    const w = await vis(q); check("beside the chat on a computer: the edit link stays", w[0] && w[2], w); return null;
  },
  async cached_floor_of_an_earlier_work(b) { // the floors and stages the browser kept are not this work's either: nothing to approve before the store answers
    const old = docs(DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated"}})}, {p1: {wall_ext: {status: "ready", history: []}}});
    const p = await open(b, {latency: {"plan2cad/job": 30, cmds: 30, default: 3000}, cache: old, docs: docs(DRAW(), {p1: FLOOR()}, {}, open1)});
    let s = await ui(p);
    check("the kept outline is not offered", s.screen === "draw" && s.act === "מנתח את התמונה…" && !s.approve && s.drawn === 0 && !s.stuck, s);
    await p.clock.runFor(3200); s = await ui(p);
    check("then the floor as the store has it", s.act === "מנתח את התמונה…" && !s.approve && !s.stuck, s); return s;
  },
  async commands_not_known_yet(b) { // work that began a while ago, and the commands have not arrived: not called stuck before they do
    const p = await open(b, {latency: {cmds: 4000, default: 30}, docs: docs(DRAW(), {p1: FLOOR()}, {}, open1)});
    let s = await ui(p); check("no button before the commands are known", !s.stuck && s.act === "מנתח את התמונה…", s);
    await p.clock.runFor(4200); s = await ui(p); check("a command is at work", !s.stuck && s.act === "מנתח את התמונה…", s);
    const q = await open(b, {latency: {cmds: "never", default: 30}, docs: docs(DRAW(), {p1: FLOOR()})});
    await q.clock.runFor(12500); s = await ui(q); check("after 10 s without them, by time alone", s.stuck && s.act === "העבודה מתעכבת", s); return s;
  },
  async no_job_yet(b) { // the page is published before the session writes the job
    const p = await open(b, {docs: {}}); let s = await ui(p);
    check("waits, no example", s.act === "מתחבר…" && s.drawn === 0 && s.badge === "מתחבר…", s);
    await p.clock.runFor(10500); s = await ui(p); await shot(p, "03-no-session");
    check("names the cause", s.act === "אין סשן plan2cad פעיל — פתח סשן וכתוב plan2cad", s);
    await fake(p, "write", "plan2cad/job", JOB); await p.clock.runFor(100); s = await ui(p);
    check("connects when the job is written", s.badge === JOB.jobName && s.upload, s); return s;
  },
  async store_missing(b) {
    const p = await open(b, {missing: ["db"]}); const s = await ui(p); await shot(p, "04-no-store");
    check("no store: says so, no example", s.act === "אין חיבור לנתונים" && s.drawn === 0 && s.badge === "אין חיבור" && !s.upload, s); return s;
  },
  async slow_comments(b) { // the job must not wait for the other capabilities
    const p = await open(b, {delays: {comments: "never", assets: "never"}, docs: docs(JOB)}); const s = await ui(p);
    check("live without comments/assets", s.badge === JOB.jobName, s); return s;
  },
  // ---- step 1: upload ----
  async no_file(b) { // only the upload: no list of stages, nothing turns before a file is uploaded
    const p = await open(b, {docs: docs(JOB)}); const s = await ui(p); await shot(p, "05-upload");
    check("asks for a file", s.screen === "upload" && !s.conf && s.act === "העלה תמונה או PDF של התוכנית" && s.upload && !s.approve && !s.stuck && zero(s.bar), s);
    check("rail: four steps, notes shown and closed", JSON.stringify(s.rail) === JSON.stringify(["העלאה:on:x", "שרטוט:-:x", "הערות:-:x", "שכבות:-:x"]), s.rail); return s;
  },
  async upload(b) {
    const p = await open(b, {docs: docs(JOB)});
    await p.setInputFiles("#upSrc", {name: "plan.png", mimeType: "image/png", buffer: Buffer.from("x")}); await p.clock.runFor(300);
    let s = await ui(p); const st = await sent(p), cmds = await fake(p, "list", "cmds"), job = await fake(p, "read", "plan2cad/job");
    check("uploaded → the file is read, Claude woken", s.act === "מזהה את התוכניות בקובץ…" && !s.upload && s.file === "plan.png" && st.length === 1 && /: source /.test(st[0]) && cmds.length === 1 && cmds[0].cmd === "source", {s, st, cmds});
    check("the job holds the file, and that Claude was told", job.source.assetId === "asset1" && !!job.source.sentAt && job.sheet === null && job.step === "upload", job);
    const u = await open(b, {docs: docs(JOB), uploadMs: 5000});   // while the file itself is on its way, nothing is being read yet
    await u.setInputFiles("#upSrc", {name: "big.pdf", mimeType: "application/pdf", buffer: Buffer.from("x")}); await u.clock.runFor(1000); s = await ui(u);
    check("uploading is said as uploading", s.act === "מעלה את הקובץ…" && s.file === "big.pdf" && zero(s.bar) && !s.moving && !s.upload && !s.stuck && s.retry === "", s);
    await u.clock.runFor(8000); s = await ui(u); check("then read: the bar moves, with no percentage and no time", s.act === "מזהה את התוכניות בקובץ…" && s.moving && zero(s.bar) && !s.times, s);
    const q = await open(b, {docs: docs(JOB), uploadFail: true});
    await q.setInputFiles("#upSrc", {name: "plan.png", mimeType: "image/png", buffer: Buffer.from("x")}); await q.clock.runFor(300); s = await ui(q);
    check("failed upload → waiting again, not reading", s.act === "העלה תמונה או PDF של התוכנית" && s.upload, s);
    check("and the screen keeps saying which file failed, and why", s.note === "ההעלאה של plan.png נכשלה: upload failed", s.note);
    await q.clock.runFor(60000); s = await ui(q); check("the line stays after the toast is gone", s.note === "ההעלאה של plan.png נכשלה: upload failed" && !s.stuck, s);
    const dropFile = (name, type, bytes) => q.evaluate(([name, type, bytes]) => { const dt = new DataTransfer(); dt.items.add(new File([new ArrayBuffer(bytes)], name, {type}));
      document.getElementById("drop").dispatchEvent(new DragEvent("drop", {dataTransfer: dt, bubbles: true, cancelable: true})); return window.__fake.uploads; }, [name, type, bytes]);
    const told = (await sent(q)).length, n0 = await dropFile("huge.pdf", "application/pdf", 33 * 1024 * 1024); await q.clock.runFor(300); s = await ui(q);
    check("a file over 32MB is refused before the wait: nothing uploaded, Claude not woken", s.note === "ההעלאה של huge.pdf נכשלה: הקובץ גדול מ-32MB" && n0 === 0 && (await sent(q)).length === told && s.upload, {note: s.note, n0, told, upload: s.upload});
    await dropFile("notes.txt", "text/plain", 10); await q.clock.runFor(300); s = await ui(q);
    check("a file of another kind is named the same way", s.note === "ההעלאה של notes.txt נכשלה: אפשר להעלות תמונה או PDF בלבד" && s.upload, s.note);
    await q.evaluate(() => { window.__fake.uploadFail = false; }); await q.setInputFiles("#upSrc", {name: "plan.png", mimeType: "image/png", buffer: Buffer.from("x")}); await q.clock.runFor(300); s = await ui(q);
    check("the next file that gets in clears the line", s.note === "" && s.act === "מזהה את התוכניות בקובץ…", s); return s;
  },
  async drop_a_file(b) { // "אפשר גם לגרור קובץ לכאן"
    const p = await open(b, {docs: docs(JOB)});
    await p.evaluate(() => { const dt = new DataTransfer(); dt.items.add(new File(["x"], "scan.pdf", {type: "application/pdf"}));
      document.getElementById("drop").dispatchEvent(new DragEvent("drop", {dataTransfer: dt, bubbles: true, cancelable: true})); });
    await p.clock.runFor(300); const s = await ui(p), job = await fake(p, "read", "plan2cad/job");
    check("dropped file is uploaded", s.act === "מזהה את התוכניות בקובץ…" && job.source.name === "scan.pdf" && (await sent(p)).length === 1, {s, job}); return s;
  },
  async refused_send_can_be_sent_again(b) { // the desktop app: choosing a file is not a click, the platform refuses the comment
    const p = await open(b, {docs: docs(JOB), sendFail: true});
    await p.setInputFiles("#upSrc", {name: "plan.png", mimeType: "image/png", buffer: Buffer.from("x")}); await p.clock.runFor(300);
    let s = await ui(p), job = await fake(p, "read", "plan2cad/job");
    check("the file is in, Claude was not told: no work is shown, no progress", s.act === "הקובץ הועלה" && s.file === "plan.png" && zero(s.bar) && !s.moving && s.retry === "לחץ כדי להתחיל את הניתוח"
      && (await sent(p)).length === 0 && !s.stuck && !s.upload && job.source.sentAt === null, {s, job});
    await p.clock.runFor(120000); s = await ui(p);
    check("it waits for the client as long as it takes — never 'stuck'", s.act === "הקובץ הועלה" && zero(s.bar) && !s.moving && !s.stuck && s.retry !== "", s);
    await p.evaluate(() => { window.__fake.sendFail = false; }); await p.click("#upRetry [data-retry]"); await p.clock.runFor(300); s = await ui(p); job = await fake(p, "read", "plan2cad/job");
    check("sent from the button: the reading starts now, and its progress with it", (await sent(p)).length === 1 && s.retry === "" && s.act === "מזהה את התוכניות בקובץ…"
      && Date.parse(job.source.sentAt) - Date.parse(job.source.at) >= 120000 && s.moving, {s, job}); return s;
  },
  async second_file_after_no_plan(b) { // "no plan in the file", and the client chooses another file on a phone (the send is refused): the new file is said as uploading, and the button waits for it
    const EMPTY = {...JOB, source: SRC, sheet: {...SHEET1, items: [SEC]}};
    const p = await open(b, {docs: docs(EMPTY), sendFail: true, uploadMs: 5000}); let s = await ui(p);
    check("the file before had no plan", s.act === "לא נמצאה תוכנית בקובץ — העלה קובץ אחר" && s.upload, s);
    await p.setInputFiles("#upSrc", {name: "permit.jpg", mimeType: "image/jpeg", buffer: Buffer.from("x")}); await p.clock.runFor(1000); s = await ui(p);
    check("while the new file is on its way: its name, 'uploading', and nothing to send yet", s.act === "מעלה את הקובץ…" && s.file === "permit.jpg" && s.retry === "" && !s.upload && (await sent(p)).length === 0, s);
    await p.clock.runFor(8000); s = await ui(p); let job = await fake(p, "read", "plan2cad/job");
    check("uploaded: the reading of the file before is gone, and the button is offered", s.act === "הקובץ הועלה" && s.retry === "לחץ כדי להתחיל את הניתוח" && job.sheet === null && job.source.name === "permit.jpg" && job.source.sentAt === null, {s, job});
    await p.evaluate(() => { window.__fake.sendFail = false; }); await p.click("#upRetry [data-retry]"); await p.clock.runFor(300); s = await ui(p); job = await fake(p, "read", "plan2cad/job");
    check("sent once, for the file that is in the store", (await sent(p)).length === 1 && !!job.source.sentAt && s.act === "מזהה את התוכניות בקובץ…" && s.retry === "", {s, job});
    const q = await open(b, {docs: docs(EMPTY), sendFail: true, uploadFail: true});   // the new file never arrives
    await q.setInputFiles("#upSrc", {name: "permit.jpg", mimeType: "image/jpeg", buffer: Buffer.from("x")}); await q.clock.runFor(300); s = await ui(q);
    check("a file that never arrived leaves nothing to send", s.retry === "" && s.upload && (await sent(q)).length === 0, s);
    await shot(q, "38-upload-failed-after-no-plan");
    check("the verdict on the file before stays, and under it the line names the file that failed", s.act === "לא נמצאה תוכנית בקובץ — העלה קובץ אחר" && s.note === "ההעלאה של permit.jpg נכשלה: upload failed", s); return s;
  },
  async held_upload_after_a_reload(b) { // the page was loaded again (a phone coming back to the app): the store says Claude was never told
    const p = await open(b, {docs: docs({...JOB, source: {...SRC, at: ago(5400), sentAt: null}})}); let s = await ui(p); await shot(p, "06b-file-not-sent");
    check("the same screen as before the reload", s.act === "הקובץ הועלה" && s.retry === "לחץ כדי להתחיל את הניתוח" && !s.stuck && zero(s.bar) && s.file === "sheet_A1.pdf" && !s.upload, s);
    await p.click("#upRetry [data-retry]"); await p.clock.runFor(300); s = await ui(p); const st = await sent(p), job = await fake(p, "read", "plan2cad/job");
    check("the button tells Claude", st.length === 1 && /: source /.test(st[0]) && !!job.source.sentAt && s.act === "מזהה את התוכניות בקובץ…" && s.retry === "", {s, st, job}); return s;
  },
  async refused_send_shows_no_work(b) { // any command the platform refused: the stage it would start shows no work until it is sent
    const p = await open(b, {docs: docs(UP3), sendFail: true});
    await p.click("#cfApprove"); await p.clock.runFor(400); let s = await ui(p);
    check("no work, no progress on the floor that did not start", s.screen === "draw" && s.act === "ההודעה ל-Claude לא נשלחה" && s.retry === "ההודעה ל-Claude לא נשלחה. לחץ כדי לשלוח אותה" && !s.stuck && s.cover === "ההודעה ל-Claude לא נשלחה", s);
    const w0 = s.bar; await p.clock.runFor(60000); s = await ui(p); check("the bar does not move", s.bar === w0 && !s.moving && !s.stuck, {w0, s});
    await p.evaluate(() => { window.__fake.sendFail = false; }); await p.click("#retry [data-retry]"); await p.clock.runFor(300); s = await ui(p);
    check("sent: the floor is being read", s.act === "מנתח את התמונה…" && s.retry === "" && /plans:confirmed \[p1\]/.test((await sent(p))[0]), s); return s;
  },
  async detecting(b) { // a state the mock-up does not draw: between the upload and the confirmation Claude reads the file
    const p = await open(b, {docs: docs({...JOB, source: SRC}, {}, {}, {[id(50)]: {...working, cmd: "source"}})}); const s = await ui(p); await shot(p, "06-detecting");
    check("reading the file", s.act === "מזהה את התוכניות בקובץ…" && s.file === "sheet_A1.pdf" && !s.upload && !s.approve && !s.stuck && s.moving, s); return s;
  },
  async no_plan_in_the_file(b) {
    const p = await open(b, {docs: docs({...JOB, source: SRC, sheet: {...SHEET1, items: [SEC]}})}); const s = await ui(p);
    check("says so and takes another file", s.act === "לא נמצאה תוכנית בקובץ — העלה קובץ אחר" && s.upload && !s.approve, s); return s;
  },
  // ---- the plans found in the file ----
  async plans_to_confirm(b) {
    const p = await open(b, {docs: docs(UP3)}); let s = await ui(p); await shot(p, "07-plans-multi");
    const dom = () => p.evaluate(() => ({title: document.getElementById("cfTitle").textContent + document.getElementById("cfFile").textContent,
      marks: [...document.querySelectorAll("#cfSheet .sh-item.plan")].map(g => g.getAttribute("aria-checked")), labels: [...document.querySelectorAll("#cfSheet .sh-item .sh-tagtx")].map(e => e.textContent),
      frames: [...document.querySelectorAll("#cfSheet .sh-frame.plan")].map(f => f.dataset.plan + (f.classList.contains("unmarked") ? ":off" : "")),
      other: document.querySelectorAll("#cfSheet .sh-frame.off").length, list: document.querySelectorAll("#cfPicks, #cfZone .pick, #cfZone .ask > :not(#cfQ)").length,
      toast: document.getElementById("toast").textContent, img: document.querySelector("#cfSheet image")?.getAttribute("href")}));
    let d = await dom();
    check("the question is in the tool", s.conf && s.act === "בגיליון נמצאו 3 תוכניות. מה לשרטט?" && s.approve && s.sub === "שרטט את 3 התוכניות המסומנות", s);
    check("every frame carries its tag: the plans marked, section and elevation as not supported", d.title === "הגיליון שהועלה · sheet_A1.pdf" && d.marks.join() === "true,true,true"
      && d.labels.join("|") === "חתך A-A · לא נתמך|חזית דרומית · לא נתמך|1 · קומת קרקע|2 · קומה א׳|3 · גג", d);
    check("the tags are the list: nothing is repeated under the sheet", d.list === 0, d);
    check("frames on the sheet", d.frames.join() === "p1,p2,p3" && d.other === 2 && d.img === "/_blob/v1", d);
    check("the autopilot switch is shown, off and open while the plans wait", s.sw === "off|עוצר אחרי כל שלב לאישורך או הערותיך", s.sw);
    await p.click('#cfSheet .sh-item[data-plan="p2"]'); await fake(p, "merge", "plan2cad/job", {sheetEta: null}); await p.clock.runFor(100); s = await ui(p); d = await dom();
    check("a press on a tag unmarks its plan, and the mark survives a redraw", d.marks.join() === "true,false,true" && d.frames.join() === "p1,p2:off,p3" && s.sub === "שרטט את 2 התוכניות המסומנות", {s, d});
    await shot(p, "07b-plans-one-unmarked");
    await p.click('#cfSheet .sh-frame[data-plan="p1"]'); s = await ui(p); check("a press on the plan itself does the same: one left", s.sub === "שרטט את התוכנית המסומנת" && s.approve, s);
    await p.focus('#cfSheet .sh-item[data-plan="p3"]'); await p.keyboard.press("Space"); s = await ui(p);
    check("none marked: nothing to approve, and the line says where to mark", s.sub === "סמן תוכנית אחת לפחות — לחץ על התגית שלה בגיליון" && !s.approve, s);
    await p.keyboard.press("Enter"); s = await ui(p); d = await dom();
    check("the keyboard marks a plan too", d.marks.join() === "false,false,true" && s.sub === "שרטט את התוכנית המסומנת" && s.approve, {s, d});
    await p.click("#cfSheet .sh-item.off"); s = await ui(p); d = await dom();
    check("a section's tag says why it is not drawn, and marks nothing", d.toast === "חתך A-A: זוהה, לא נתמך בגרסה זו" && d.marks.join() === "false,false,true" && s.approve, {s, d}); return s;
  },
  async one_plan_to_confirm(b) { // a file with one plan gets the same screen
    const p = await open(b, {docs: docs({...JOB, source: {...SRC, name: "plan_ground.pdf"}, sheet: SHEET1})}); const s = await ui(p); await shot(p, "08-plans-single");
    const d = await p.evaluate(() => [document.getElementById("cfTitle").textContent + document.getElementById("cfFile").textContent, [...document.querySelectorAll("#cfSheet .sh-item .sh-tagtx")].map(e => e.textContent).join("|")]);
    check("one plan", s.act === "בקובץ נמצאה תוכנית אחת" && s.sub === "שרטט את התוכנית" && s.approve && d[0] === "הקובץ שהועלה · plan_ground.pdf" && d[1] === "1 · קומת קרקע", {s, d}); return s;
  },
  async back_to_the_upload(b) {
    const p = await open(b, {docs: docs(UP3)}); await p.click("#cfBack"); await p.clock.runFor(200);
    const s = await ui(p), job = await fake(p, "read", "plan2cad/job");
    check("\"חזור\" drops the file", !s.conf && s.act === "העלה תמונה או PDF של התוכנית" && s.upload && job.source === null && job.sheet === null && (await sent(p)).length === 0, {s, job}); return s;
  },
  async confirm_starts_the_first_floor(b) {
    const p = await open(b, {docs: docs(UP3)}); await p.click('#cfSheet .sh-item[data-plan="p2"]'); await p.click("#cfApprove"); await p.clock.runFor(400);
    const s = await ui(p), st = await sent(p), job = await fake(p, "read", "plan2cad/job"), fl = await fake(p, "read", "plan2cad/job/floors/p1"), cmds = await fake(p, "list", "cmds");
    await shot(p, "09-first-floor-starts");
    check("Claude is woken for the first floor", st.length === 1 && /^plan2cad cmd \d+: plans:confirmed \[p1\] /.test(st[0]) && cmds[0].cmd === "plans:confirmed" && cmds[0].floor === "p1", {st, cmds});
    check("the job moves to the drawing with the marked plans", job.step === "draw" && job.sheet.status === "confirmed" && job.sheet.selected.join() === "p1,p3" && job.sheet.items.length === 5, job);
    check("the floor's document is created", fl && fl.n === 1 && fl.name === "קומת קרקע" && fl.step === "trace" && !!fl.startedAt, fl);
    check("drawing screen, floor tabs, stage 0 at work", s.screen === "draw" && s.act === "מנתח את התמונה…" && /s-working/.test(s.stage0) && !s.approve
      && JSON.stringify(s.tabs) === JSON.stringify(["קומת קרקע/בעבודה on", "גג/ממתין x"]), s);
    check("rail", JSON.stringify(s.rail) === JSON.stringify(["העלאה:done:x", "שרטוט:on", "הערות:-:x", "שכבות:-:x"]), s.rail); return s;
  },
  // ---- stage 0 of a floor ----
  async floor_analysing(b) {
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR()}, {}, {[id(50)]: working})}); const s = await ui(p); await shot(p, "10-floor-analysing");
    check("working", /s-working/.test(s.stage0) && s.act === "מנתח את התמונה…" && s.cover === "מנתח את התמונה…" && !s.approve && !s.stuck && s.meta.startsWith("שלב 1 מתוך 16"), s);
    check("one plan: no tabs", s.tabs.length === 0, s.tabs); return s;
  },
  async outline_without_status(b) { // the state of the client's run: the outline is there, its status was never written
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: OUTLINE})}, {}, {[id(50)]: {...working, local: {status: "done", t_done: T0 - 5000}}})});
    const s = await ui(p); await shot(p, "11-outline-ready");
    check("ready for approval", s.act === "מחכה לאישורך" && s.approve && /s-ready/.test(s.stage0) && s.drawn > 0 && !s.stuck && s.main === "מאשר|המשך לשלב הבא", s); return s;
  },
  async outline_unknown_status(b) {
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "ready"}})})}); const s = await ui(p);
    check("ready for approval", s.act === "מחכה לאישורך" && s.approve, s); return s;
  },
  async outline_approved_moves_on(b) {
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated"}})})}); await p.click("#oApprove"); await p.clock.runFor(300);
    const s = await ui(p), fl = await fake(p, "read", "plan2cad/job/floors/p1"), w = await fake(p, "read", "plan2cad/job/floors/p1/stages/wall_ext"), st = await sent(p);
    check("the floor moves to the categories in the same write", fl.step === "draw" && fl.outline.status === "final" && !!fl.traceFinalAt && w.status === "working" && /: outline:final \[p1\] /.test(st[0]), {fl, w, st});
    check("first category at work", s.cur === "קירות חוץ" && s.act === "משרטט" && !s.approve, s); return s;
  },
  // ---- the drawing screen: one panel for every stage ----
  async stage_waits_for_approval(b) { // mock-up 03b: stage 5 of 16
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: WIN})}); const s = await ui(p); await shot(p, "12-draw-step");
    check("banner", s.act === "מחכה לאישורך" && s.meta === "שלב 5 מתוך 16" && s.bar === "28.1%" && !s.moving && !s.times, s);
    check("the stage and its note", s.cur === "חלונות" && /s-ready/.test(s.curCls) && s.title === "חלונות · שכבה A-GLAZ" && s.note === "לבדיקה: רוחב החלון במטבח נמדד מהתמונה.", s);
    check("one panel", s.approve && s.main === "מאשר|המשך לשלב הבא" && s.btns.join() === "true,false,true" && !s.cm && !s.chatLine && s.sw.startsWith("off|"), s);
    check("floor tabs", JSON.stringify(s.tabs) === JSON.stringify(["קומת קרקע/בעבודה on", "קומה א׳/ממתין x", "גג/ממתין x"]), s.tabs);
    const sq = await ui(await open(b, {docs: docs({...DRAW(SHEET3), files: {work_1: [W(4)]}}, {p1: FINAL}, {p1: WIN})}));
    check("editing in AutoCAD opens once the floor's file is in the drive", sq.btns.join() === "true,true,true" && sq.edit === "download", sq); return s;
  },
  async notes_in_the_same_panel(b) { // mock-up 03b-note: empty box keeps "מאשר", a written note turns it into "שלח הערות"
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: WIN})}); await p.click("#oComments");
    let s = await ui(p); await shot(p, "13-note-empty");
    check("open and empty: still \"מאשר\"", s.cm && s.main === "מאשר|המשך לשלב הבא" && s.approve, s);
    await p.fill("#cmText", "החלון במטבח ברוחב 100"); s = await ui(p); await shot(p, "14-note-typed");
    check("typed: \"שלח הערות\"", s.main === "שלח הערות|" && s.mainOn && !s.approve, s);
    await p.fill("#cmText", "  "); s = await ui(p); check("blank again: \"מאשר\"", s.main === "מאשר|המשך לשלב הבא", s);
    await p.fill("#cmText", "החלון במטבח ברוחב 100"); await p.click("#oApprove"); await p.clock.runFor(300);
    s = await ui(p); const w = await fake(p, "read", "plan2cad/job/floors/p1/stages/window"), st = await sent(p);
    check("the note is sent for this stage", w.status === "comments" && w.feedback.text === "החלון במטבח ברוחב 100" && w.chat === null && !!w.eta.startedAt && w.eta.estSec === undefined && /: stage:window:comments \[p1\] /.test(st[0]), {w, st});
    check("the stage is fixed, the box is closed", s.act === "מתקן לפי ההערות…" && !s.cm && !s.mainOn && s.btns.join() === "false,false,false", s); return s;
  },
  async approval_stays_in_the_page(b) { // the next category is already drawn: no need to wake Claude
    const p = await open(b, {docs: docs(DRAW(), {p1: FINAL}, {p1: {...WIN, door_ext: {status: "ready", history: []}}})}); await p.click("#oApprove"); await p.clock.runFor(300);
    let s = await ui(p); check("approved without a wake", s.cur === "דלתות חוץ" && s.approve && (await sent(p)).length === 0, s);
    await p.click("#oApprove"); await p.clock.runFor(300); s = await ui(p); const st = await sent(p);
    check("the next one has to be drawn: Claude is woken", s.cur === "קיר במבט" && s.act === "משרטט" && st.length === 1 && /: stage:door_ext:approved \[p1\] /.test(st[0]), {s, st}); return s;
  },
  // ---- "הבהרה בשיחה" ----
  async claude_asks_in_the_chat(b) { // mock-up 03c-ask: the stage waits for the client in the chat, only that button is open
    const st = {...approvedTo(7), door_int: {status: "clarify", chat: {status: "asked", text: "שתי דלתות פנים לא ברורות בסריקה.", summary: null, at: ago(20)}, history: []}};
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: st})}); let s = await ui(p); await shot(p, "15-chat-ask");
    check("waits in the chat (1.2.2: the note box opens too)", s.act === "מחכה לך בשיחה" && s.note === "נדרשת הבהרה: שתי דלתות פנים לא ברורות בסריקה." && !s.approve && !s.mainOn && s.btns.join() === "true,false,true" && s.ask && !s.stuck, s);
    await p.click("#oChat"); s = await ui(p); await shot(p, "16-chat-line");
    check("one line in the tool, nothing sent or written", s.chatLine && (await sent(p)).length === 0 && (await p.evaluate(() => window.__fake.writes.length)) === 0, s); return s;
  },
  async outline_question_is_a_clarification(b) { // 1.2.2 acceptance (Yaakov): a question of stage 0 is asked as a clarification, no panel of buttons
    const Q = [{key: "VR:2", kind: "total", text: "שרשרת VR לא נסגרת — 235 או 255?", options: [{v: "VR:2=235", label: "235"}, {v: "VR:2=255", label: "255"}]}];
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated", questions: Q}})}, {})}); let s = await ui(p); await shot(p, "15b-outline-ask");
    const label = await p.evaluate(() => document.querySelector("#oComments b").textContent), panel = await p.evaluate(() => !!document.getElementById("qBox"));
    check("waits in the chat, the question on the stage", s.act === "מחכה לך בשיחה" && s.note === "נדרשת הבהרה: " + Q[0].text && !s.approve && s.ask && s.btns[0] && s.btns[2], s);
    check("the box is the answer's, no buttons of its own", label === "הבהרה כאן:" && !panel, {label, panel});
    await p.click("#oComments"); await p.fill("#cmText", "255"); s = await ui(p);
    check("an answer written: \"שלח\"", s.main === "שלח|" && s.mainOn, s);
    await p.click("#oApprove"); await p.clock.runFor(300);
    const fl = await at("plan2cad/job/floors/p1", p), ws = await sent(p); s = await ui(p);
    check("sent as the outline's comments, the question stays on screen", fl.outline.status === "comments" && fl.outline.feedback?.text === "255" && ws.some(w => /: outline:comments \[p1\] /.test(w)) && s.note === "נדרשת הבהרה: " + Q[0].text, {o: fl.outline.status, ws, note: s.note});
    await fake(p, "merge", "plan2cad/job/floors/p1", {outline: {status: "updated", answers: {"VR:2": "VR:2=255"}, chat: {status: "summarized", summary: "255 לפי הלקוח", text: null, at: new Date(T0).toISOString()}}});
    await p.clock.runFor(300); s = await ui(p);
    check("answered: \"סוכם בשיחה\", \"מאשר\" opens", s.note === "סוכם בשיחה: 255 לפי הלקוח" && s.approve, s); return s;
  },
  async outline_question_with_the_switch_on(b) { // 1.2.3 acceptance, item 4 not reached (no question was made): the same question with the switch on
    const Q = [{key: "VR:2", kind: "total", text: "שרשרת VR לא נסגרת — 235 או 255?", options: [{v: "VR:2=235", label: "235"}, {v: "VR:2=255", label: "255"}]}];
    const p = await open(b, {docs: docs({...DRAW(), autopilot: true, autopilotAt: ago(55)}, {p1: FLOOR({outline: {...OUTLINE, status: "updated", questions: Q}})}, {})}); let s = await ui(p);
    const label = await p.evaluate(() => document.querySelector("#oComments b").textContent), panel = await p.evaluate(() => !!document.getElementById("qBox"));
    check("switch on: \"נדרשת הבהרה\" on the stage, \"מאשר\" closed", s.act === "מחכה לך בשיחה" && s.note === "נדרשת הבהרה: " + Q[0].text && !s.approve && s.ask, s);
    check("switch on: the box is the answer's, no panel", label === "הבהרה כאן:" && !panel, {label, panel});
    const a = {status: "final", questions: [{...Q[0], assumed: true}], answers: {"VR:2": "VR:2=255"}, note: ""};   // the run: the question taken as an assumption
    await fake(p, "merge", "plan2cad/job/floors/p1", {step: "draw", outline: a}); await p.clock.runFor(300); s = await ui(p);
    check("switch on, assumed by the run: nothing waits on stage 0", s.act !== "מחכה לך בשיחה" && !s.ask, s); return s;
  },
  async test_mode_guide(b) { // 1.2.4: job.test — a banner says what to press, read from the screen, and marks the button
    const g = async p => p.evaluate(() => { const t = document.getElementById("tGuide"), on = document.querySelector(".tg-on");
      return {shown: !t.hidden, k: t.dataset.k || "", n: document.getElementById("tgN").textContent, on: on ? (on.id || on.closest("li")?.dataset.key || on.className) : ""}; });
    const T = {test: true};
    let p = await open(b, {docs: docs({...JOB, ...T})}); let s = await g(p);
    check("upload", s.shown && s.k === "upload" && s.on === "upWrap" && s.n === "בדיקה · 1/13", s);
    p = await open(b, {docs: docs({...JOB, ...T, source: SRC, sheet: SHEET1})}); s = await g(p);
    check("plans: \"מאשר\" marked", s.k === "plans" && s.on === "cfApprove", s);
    const Q = [{key: "T:0", kind: "total", text: "?", options: [{v: "T:0=1264", label: "1264"}, {v: "T:0=1242", label: "1242"}]}];
    p = await open(b, {docs: docs({...DRAW(), ...T}, {p1: FLOOR({outline: {...OUTLINE, status: "updated", questions: Q}})}, {})}); s = await g(p);
    check("stage 0 question: the note box", s.k === "answer" && s.on === "oComments", s);
    await p.click("#oComments"); await p.fill("#cmText", "1242"); s = await g(p);
    check("... typed: \"שלח\" marked", s.k === "answer" && s.on === "oApprove", s);
    p = await open(b, {docs: docs({...DRAW(), ...T}, {p1: FLOOR({outline: {...OUTLINE, status: "updated"}})}, {})}); s = await g(p);
    check("stage 0 ready: \"מאשר\"", s.k === "outline" && s.on === "oApprove", s);
    p = await open(b, {docs: docs({...DRAW(), ...T}, {p1: FINAL}, {p1: {wall_ext: {status: "ready", history: []}}})}); s = await g(p);
    check("a stage waits, switch off: the switch marked", s.k === "sw" && s.on === "sw", s);
    await p.click("#sw"); await p.clock.runFor(300); s = await g(p);
    check("switch on: the note box", s.k === "ok" && s.on === "oComments", s);
    p = await open(b, {docs: docs({...auto(DRAW()), ...T}, {p1: FINAL}, {p1: {...AUTO(3), window: {status: "working", eta: {startedAt: ago(5)}, history: []}}}, open1)}); s = await g(p);
    check("the run: nothing to press", s.k === "run" && !s.on, s);
    p = await open(b, {docs: docs({...NOTES(), ...T}, {p1: FINAL}, {p1: AUTO(15)})}); s = await g(p);
    check("notes: the sanitary stage marked", s.k === "note" && s.on === "sanitary", s);
    p = await open(b, {docs: docs({...NOTES(), ...T}, {p1: FINAL}, {p1: {...AUTO(15), sanitary: {status: "auto_done", fixResult: "נספרו שוב", fixedAt: ago(5), history: []}}})}); s = await g(p);
    check("fixed: on to the layers", s.k === "layers" && s.on === "oApprove", s);
    p = await open(b, {docs: docs({...NOTES(), ...T, step: "layers"}, {p1: FINAL}, {p1: AUTO(15)})}); s = await g(p);
    check("layers: the finish button", s.k === "finish" && s.on === "layersNext", s);
    p = await open(b, {docs: docs({...NOTES(), ...T, step: "layers", layersStatus: "applied"}, {p1: FINAL}, {p1: AUTO(15)})}); s = await g(p);
    check("done", s.k === "done", s);
    p = await open(b, {docs: docs({...DRAW()}, {p1: FINAL}, {p1: {wall_ext: {status: "ready", history: []}}})}); s = await g(p);
    check("without job.test: nothing shows", !s.shown && !s.on, s); return s;
  },
  async client_prefers_the_chat(b) { // on any stage that waits: the stage stays open for approval
    const p = await open(b, {docs: docs(DRAW(), {p1: FINAL}, {p1: WIN})}); await p.click("#oChat"); let s = await ui(p);
    check("line shown, approval still open", s.chatLine && s.approve && !s.ask && (await sent(p)).length === 0, s);
    const seen = await p.evaluate(() => { const R = e => e.getBoundingClientRect(), c = R(document.getElementById("chatLine")), t = document.getElementById("toast");
      return {toast: t.classList.contains("show") ? t.textContent : "", inView: c.top >= 0 && c.bottom <= innerHeight, h: Math.round(c.height)}; });
    check("and the press is answered where the eye is: a toast, and a marked line brought into view", seen.toast === "כתוב ל-Claude בחלון השיחה" && seen.inView && seen.h >= 36, seen);
    await p.click("#oApprove"); await p.clock.runFor(300); s = await ui(p); check("the line goes with the stage", !s.chatLine, s); return s;
  },
  async notes_stay_short(b) { // a note never takes the screen: three lines at most, the rest on a press — and the next note starts closed
    const LONG = Array.from({length: 18}, (_, i) => `מועמד ${i + 1}: קו ציר ביחידה השמאלית — לא תוכן שרטוט`).join("; ");
    const st = {...approvedTo(3), window: {status: "ready", note: LONG, history: []}};
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: st})}, {width: 400, height: 800});
    const note = () => p.evaluate(() => { const n = document.getElementById("actNote"); return {h: Math.round(n.getBoundingClientRect().height), long: n.classList.contains("long"), open: n.classList.contains("open"), w: document.documentElement.scrollWidth}; });
    let n = await note(); await shot(p, "39-long-note-closed");
    check("a long note takes three lines on a phone", n.h > 0 && n.h <= 96 && n.long && !n.open && n.w <= 400, n);
    await p.click("#actNote"); n = await note(); check("a press opens it", n.open && n.h > 300, n);
    await p.click("#actNote"); n = await note(); check("and another closes it", !n.open && n.h <= 96, n);
    await p.click("#actNote"); await fake(p, "merge", "plan2cad/job/floors/p1/stages/window", {note: "דלת אחת לבדיקה"}); await p.clock.runFor(200); n = await note();
    check("another note starts closed, and a short one is not a button", !n.open && !n.long && n.h <= 60, n); return n;
  },
  async back_from_the_chat(b) { // mock-up 03c-back: while Claude fixes — locked; then "סוכם בשיחה: …"
    const fix = {status: "comments", eta: {startedAt: ago(20), estSec: 150}, chat: {status: "fixing", text: null, summary: "הדלת לרחצה נפתחת פנימה; הפתח למסדרון בלי דלת.", at: ago(20)}, history: []};
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: {...approvedTo(7), door_int: fix}}, {[id(20)]: working})}); let s = await ui(p);
    check("fixing what was agreed: locked", s.act === "מתקן לפי מה שסוכם בשיחה…" && !s.mainOn && s.btns.join() === "false,false,false", s);
    await fake(p, "merge", "plan2cad/job/floors/p1/stages/door_int", {status: "ready", chat: {status: "summarized", text: null, summary: fix.chat.summary, at: ago(1)}}); await p.clock.runFor(100);
    s = await ui(p); await shot(p, "17-chat-back");
    check("back: the summary above the buttons", s.act === "מחכה לאישורך" && s.note === "סוכם בשיחה: הדלת לרחצה נפתחת פנימה; הפתח למסדרון בלי דלת." && s.approve, s);
    const q = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated", chat: {status: "summarized", summary: "המידה 420 היא 402", text: null, at: ago(1)}}})})});
    check("the same on stage 0", (await ui(q)).note === "סוכם בשיחה: המידה 420 היא 402"); return s;
  },
  // ---- floors ----
  async floor_finished_next_starts(b) {
    const st = {...approvedTo(14), sections: {status: "ready", history: []}};
    const p = await open(b, {docs: docs(DRAW(SHEET3, ["p1", "p3"]), {p1: FINAL}, {p1: st})}); await p.click("#oApprove"); await p.clock.runFor(400);
    let s = await ui(p); const w = await sent(p), fl = await fake(p, "read", "plan2cad/job/floors/p3"); await shot(p, "18-next-floor");
    check("the next floor starts and Claude is woken for it", w.length === 1 && /: floor:p3:start \[p3\] /.test(w[0]) && fl && fl.n === 3 && fl.name === "גג" && fl.step === "trace", {w, fl});
    check("tabs follow", JSON.stringify(s.tabs) === JSON.stringify(["קומת קרקע/✓", "גג/בעבודה on"]) && s.act === "מנתח את התמונה…" && /s-working/.test(s.stage0), s);
    await p.click("#tabs .tab:first-child"); s = await ui(p); await shot(p, "19-finished-floor");
    check("a finished floor is only looked at", s.act === "קומה שהסתיימה — לצפייה בלבד" && s.meta === "כל 16 השלבים שורטטו" && !s.mainOn && s.btns.join() === "false,false,false" && s.tabs[0] === "קומת קרקע/✓ on", s);
    await p.click("#tabs .tab:last-child"); s = await ui(p); check("back to the floor at work", s.act === "מנתח את התמונה…", s); return s;
  },
  async all_floors_done(b) { // a job left on the drawing step with every stage approved: the main button moves on to the notes step
    const p = await open(b, {docs: docs(DRAW(SHEET3, ["p1", "p3"]), {p1: FINAL, p3: {...FINAL, n: 3, name: "גג"}}, {p1: approvedTo(15), p3: approvedTo(15)})});
    let s = await ui(p); await shot(p, "20-all-done");
    check("waits for the last approval", s.act === "מחכה לאישורך" && s.meta === "כל 16 השלבים שורטטו" && s.bar === "100%" && s.approve && s.main === "מאשר|המשך להערות" && s.btns.join() === "false,false,false", s);
    await p.click("#oApprove"); await p.clock.runFor(200); s = await ui(p); let job = await fake(p, "read", "plan2cad/job");
    check("notes, with no note: one \"מאשר\"", s.screen === "notes" && job.step === "notes" && s.approve && s.main === "מאשר|המשך לשכבות" && JSON.stringify(s.rail) === JSON.stringify(["העלאה:done:x", "שרטוט:done", "הערות:on", "שכבות:-:x"]), {s, job});
    await p.click("#oApprove"); await p.clock.runFor(200); s = await ui(p); job = await fake(p, "read", "plan2cad/job");
    check("layers", s.screen === "layers" && job.step === "layers" && (await sent(p)).length === 0 && JSON.stringify(s.rail) === JSON.stringify(["העלאה:done:x", "שרטוט:done", "הערות:done", "שכבות:on"]), {s, job});
    await p.click("#r2"); s = await ui(p); check("the drawing can be looked at", s.screen === "draw" && s.act === "אושר" && !s.mainOn, s); return s;
  },
  async layers_done_text(b) {
    const p = await open(b, {docs: docs({...DRAW(SHEET3, ["p1", "p3"]), step: "layers", layersStatus: "applied"})});
    const q = await open(b, {docs: docs({...DRAW(), step: "layers", layersStatus: "applied"})});
    const s = await ui(p); await shot(p, "layers-done"); check("a file per floor", s.act === "העבודה הסתיימה — הקבצים מוכנים" && (await ui(q)).act === "העבודה הסתיימה — הקובץ מוכן", s);
    // the end is a large block in place of the table, with the final file(s) under it
    const F = {final_1: [{v: 1, file_id: "F1", title: "final_1_v1.dxf"}], final_3: [{v: 1, file_id: "F3", title: "final_3_v1.dxf"}]};
    const r = await open(b, {docs: docs({...DRAW(SHEET3, ["p1", "p3"]), step: "layers", layersStatus: "applied", files: F}, {p1: FINAL, p3: {...FINAL, n: 3, name: "גג"}}, {p1: approvedTo(15), p3: approvedTo(15)})});
    const t = await open(b, {docs: docs({...DRAW(), step: "layers", layersStatus: "applied", files: {final: [{v: 1, file_id: "F0", title: "final_v1.dxf"}]}}, {p1: FINAL}, {p1: approvedTo(15)})});
    let l = await lay(r); await shot(r, "layers-done-big");
    check("done: a large block, the table folded", l.done && !l.table && l.doneT === "העבודה הסתיימה — הקבצים מוכנים" && l.after, l);
    check("done: a download per floor", JSON.stringify(l.doneDl) === JSON.stringify(["הורד · קומת קרקע -> " + U("F1"), "הורד · גג -> " + U("F3")]), l.doneDl);
    l = await lay(t); check("done: one file", l.done && l.doneT === "העבודה הסתיימה — הקובץ מוכן" && JSON.stringify(l.doneDl) === JSON.stringify(["הורד קובץ -> " + U("F0")]), l);
    l = await lay(await open(b, {docs: LAYERS()})); check("not done: the table, no block", !l.done && l.table, l); return s;
  },
  async layers_lock(b) { // from the press the tags are fixed; only the session opens them again (the client asks for it in the chat)
    const p = await open(b, {docs: LAYERS()});
    let s = await lay(p); check("open before the press", !s.next && !s.sug && !s.locked && !s.after && s.msg, s);
    check("the colour swatch is a small square", s.sw <= 16, s.sw);
    await dragTag(p, 3, 1); s = await lay(p); check("a mouse drag moves a tag", s.moved === "A-WALL-EXTR:wall_ext+column A-COLS:", s);
    await p.click("#layerRows tr:nth-child(5) .chip"); await p.clock.runFor(100); s = await lay(p); check("a mouse click picks nothing", s.sel.length === 0, s);
    await p.click("#layersNext"); await p.clock.runFor(200); s = await lay(p); const m0 = s.moved, n0 = (await sent(p)).length;
    check("locked while the content is transferred", s.ls === "apply_requested" && s.next && s.sug && s.locked && !s.after && !s.msg && s.status === "מעביר את התוכן לשכבות שלך…" && n0 === 1, {s, n0});
    await dragTag(p, 5, 2); await p.click("#layersNext", {force: true}).catch(() => {}); await p.clock.runFor(200); s = await lay(p);
    check("no tag moves, no second command", s.moved === m0 && (await sent(p)).length === n0, s);
    await fake(p, "merge", "plan2cad/job", {layersStatus: "applied"}); await p.clock.runFor(200); await dragTag(p, 5, 2); s = await lay(p); await shot(p, "22-layers-locked");
    check("locked after the transfer, and it says how to change", s.next && s.sug && s.locked && s.after && s.moved === m0 && s.status === "העבודה הסתיימה — הקבצים מוכנים", s);
    await fake(p, "merge", "plan2cad/job", {layersStatus: null}); await p.clock.runFor(200); await dragTag(p, 5, 2); s = await lay(p);   // the session opened it
    check("opened again by the session", !s.next && !s.sug && !s.locked && !s.after && s.moved !== m0, s); return s;
  },
  async layers_touch(b) { // a phone: a finger that starts on a tag scrolls the page and moves nothing; two taps move a tag
    const p = await open(b, {docs: LAYERS()}, {width: 400, height: 800}, {hasTouch: true, isMobile: true});
    let s = await lay(p); check("the browser may scroll from a tag", s.touch !== "none", s.touch);
    const fit = await p.evaluate(() => { const w = document.querySelector(".tblwrap"), chips = [...document.querySelectorAll("#layerRows .chip")].map(c => c.getBoundingClientRect());
      return {inner: w.scrollWidth > w.clientWidth, off: chips.filter(r => r.left < 0 || r.right > innerWidth).length, n: chips.length}; });
    check("every tag is on the screen, the table does not scroll sideways", !fit.inner && fit.off === 0 && fit.n === 15, fit);
    await fingerSwipe(p, 5, 4); await p.clock.runFor(100); s = await lay(p); check("a finger that slides from a tag moves nothing", s.moved === "" && s.sel.length === 0, s);
    await p.touchscreen.tap(...await cell(p, 12, ".chip")); await p.clock.runFor(100); s = await lay(p); await shot(p, "23-layers-pick");
    check("a tap picks the tag", s.sel.join() === "kitchen" && s.moved === "", s);
    await p.touchscreen.tap(...await cell(p, 14, "td")); await p.clock.runFor(100); s = await lay(p);
    check("a tap on a layer moves it there", s.sel.length === 0 && s.moved === "A-FLOR-CASE: A-ANNO-TEXT:text+kitchen", s);
    check("no word is selected by the taps (Touch to Search)", s.selText === "" && s.noSel && s.callout === "none" && s.chipRole === "button", s);
    await p.touchscreen.tap(...await cell(p, 11, ".chip")); await p.clock.runFor(100); const one = (await lay(p)).sel.join();
    await p.touchscreen.tap(...await cell(p, 11, ".chip")); await p.clock.runFor(100); s = await lay(p);
    check("a second tap lets go", one === "furniture" && s.sel.length === 0, {one, s});
    await fake(p, "merge", "plan2cad/job", {layersStatus: "applied"}); await p.clock.runFor(200);
    await p.touchscreen.tap(...await cell(p, 11, ".chip")); await p.clock.runFor(100); s = await lay(p);
    check("nothing is picked once locked", s.sel.length === 0 && s.locked, s); return s;
  },
  // ---- a stage that stopped moving ----
  async stuck_upload(b) { // the command ended, the file is still "being read"
    const p = await open(b, {docs: docs({...JOB, source: {...SRC, at: ago(600)}}, {}, {}, {[id(120)]: {...working, cmd: "source", local: {status: "done", t_done: T0 - 60000}}})});
    let s = await ui(p); await shot(p, "21-stuck-upload");
    check("button instead of the progress", s.stuck && s.act === "העבודה מתעכבת" && zero(s.bar) && !s.upload, s);
    await p.click("#upStuck"); await p.clock.runFor(300); s = await ui(p); const st = await sent(p);
    check("wakes Claude with cmd check", st.length === 1 && /^plan2cad cmd \d+: check /.test(st[0]) && s.act === "בודק מצב…" && !s.stuck, {s, st}); return s;
  },
  async stuck_command_ended(b) { // the command ended, stage 0 still shows work
    const cid = id(120), p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({startedAt: ago(600)})}, {}, {[cid]: {...working, local: {status: "done", t_done: T0 - 60000, result: "סיימתי"}}})});
    let s = await ui(p); await shot(p, "22-stuck-check-button");
    check("button instead of the progress", s.stuck && s.act === "העבודה מתעכבת" && s.cover === "העבודה מתעכבת" && /s-stuck/.test(s.stage0) && !s.approve, s);
    await p.click("#stuckBtn"); await p.clock.runFor(300); s = await ui(p); await shot(p, "23-checking");
    const st = await sent(p), cmds = await fake(p, "list", "cmds");
    check("wakes Claude with cmd check", st.length === 1 && /^plan2cad cmd \d+: check /.test(st[0]) && cmds.some(c => c.cmd === "check" && c.status === "sent"), {st, cmds});
    check("shows the check", s.act === "בודק מצב…" && !s.stuck, s);
    const chk = cmds.find(c => c.cmd === "check").id; // the session syncs: writes the outline (status from the script) and answers the command
    await fake(p, "merge", "plan2cad/job/floors/p1", {outline: {...OUTLINE, status: "updated"}}); await fake(p, "merge", "cmds/" + chk, {local: {status: "done", t_done: T0 + 400, result: "הקונטור נכתב"}});
    await p.clock.runFor(16000); s = await ui(p);
    check("after the sync: ready", s.act === "מחכה לאישורך" && s.approve && !s.stuck, s); return s;
  },
  async stuck_grace(b) { // the store's documents arrive one by one: no button in the first seconds after a command ends
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({startedAt: ago(600)})}, {}, {[id(120)]: {...working, local: {status: "done", t_done: T0 - 3000}}})});
    let s = await ui(p); check("not yet", !s.stuck && s.act === "מנתח את התמונה…", s);
    await p.clock.runFor(21000); s = await ui(p); check("after 20 s", s.stuck, s); return s;
  },
  async stuck_check_unanswered(b) { // the check itself got no answer: the button comes back, with what the last check said
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({startedAt: ago(900)})}, {}, {[id(300)]: {...working, local: {status: "error", t_done: T0 - 280000, result: "הקריאה נכשלה"}},
      [id(200)]: {cmd: "check", t0: T0 - 200000, status: "sent", local: {status: "done", t_done: T0 - 190000, result: "העבודה נכשלה — העלה את הקובץ שוב"}}})});
    const s = await ui(p); await shot(p, "24-stuck-after-check");
    check("button with the check's answer", s.stuck && s.note === "העבודה נכשלה — העלה את הקובץ שוב", s); return s;
  },
  async stuck_error_line(b) { // Claude ended the command with an error line: the line stays visible
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({startedAt: ago(600)})}, {}, {[id(620)]: {...working, local: {status: "error", t_done: T0 - 60000, result: "הקובץ לא נקרא — העלה סריקה חדה יותר"}}})});
    const s = await ui(p); await shot(p, "25-stuck-error-line");
    check("button with Claude's line", s.stuck && s.note === "הקובץ לא נקרא — העלה סריקה חדה יותר", s); return s;
  },
  async stuck_overrun(b) { // no estimate is kept: a category whose command is still "working" is called stuck only after 90 minutes with no change
    const run = async sec => { const st = {wall_ext: {status: "working", eta: {startedAt: ago(sec)}, history: []}};
      return ui(await open(b, {docs: docs(DRAW(), {p1: FINAL}, {p1: st}, {[id(sec)]: {...working, cmd: "outline:final"}})})); };
    let s = await run(3600); check("an hour of work is work", !s.stuck && s.act === "משרטט" && s.moving && !s.times, s);
    s = await run(5460); await shot(opened[opened.length - 1], "26-stuck-category");
    check("button on a category", s.stuck && s.act === "העבודה מתעכבת" && /s-stuck/.test(s.curCls) && s.cur === "קירות חוץ" && !s.moving, s); return s;
  },
  async within_estimate(b) { // mock-up 03: everything locked while Claude draws
    const st = {...approvedTo(3), window: {status: "working", eta: {startedAt: ago(100)}, history: []}};
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: st}, {[id(100)]: {...working, cmd: "stage:column:approved"}})});
    const s = await ui(p); await shot(p, "27-drawing");
    check("no button while it works", !s.stuck && s.act === "משרטט" && /s-working/.test(s.curCls) && s.bar === "25%" && s.moving && !s.times && !s.mainOn && s.btns.join() === "false,false,false", s);
    await fake(p, "merge", "plan2cad/job/floors/p1/stages/window", {eta: {startedAt: ago(100), steps: 4, step: 2}}); await p.clock.runFor(2500); const k = await ui(p);
    check("steps the engine reports fill the bar", k.bar === "28.1%" && !k.moving, k); return s;
  },
  async approved_but_not_moved(b) { // outline approved, the floor never moved on: shown as work, so the button can appear
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({traceFinalAt: ago(300), outline: {...OUTLINE, status: "final"}})}, {}, {[id(300)]: {...working, local: {status: "done", t_done: T0 - 290000}}})});
    const s = await ui(p); check("stuck, not a dead end", s.stuck && !s.approve, s); return s;
  },
  async phone_width(b) { // the page must work at phone width: nothing wider than the screen
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: WIN})}, {width: 400, height: 800}); await shot(p, "28-phone");
    const w = await p.evaluate(() => document.documentElement.scrollWidth); check("no sideways scroll", w <= 400, w);
    const q = await open(b, {docs: docs(UP3)}, {width: 400, height: 800}); await shot(q, "29-phone-plans");
    const w2 = await q.evaluate(() => document.documentElement.scrollWidth); check("no sideways scroll on the confirmation", w2 <= 400, w2);
    const tag = await q.evaluate(() => { const R = e => e.getBoundingClientRect(), sv = document.querySelector("#cfSheet svg"), g = document.querySelector("#cfSheet .sh-item.plan");
      return {h: Math.round(R(g.querySelector(".sh-tagbg")).height), font: Math.round(parseFloat(g.querySelector(".sh-tagtx").style.fontSize) * R(sv).width / +sv.dataset.w * 10) / 10}; });
    check("the tags can be read on a phone", tag.h >= 22 && tag.font >= 12, tag);
    // a real phone: 360 px, and Android enlarges a page's text by the system font size — the four steps stay in one row
    const r = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: WIN})}, {width: 360, height: 740});
    await r.addStyleTag({content: "html{font-size:130%}"}); await r.clock.runFor(100); await shot(r, "28b-phone-360-large-text");
    const hd = await r.evaluate(() => ({h: Math.round(document.querySelector(".topbar-in").getBoundingClientRect().height), w: document.documentElement.scrollWidth,
      tops: [...document.querySelectorAll(".rail button")].map(x => Math.round(x.getBoundingClientRect().top))}));
    check("the header is one row on a 360px phone with enlarged text", new Set(hd.tops).size === 1 && hd.h < 76 && hd.w <= 360, hd);
    const bar = pg => pg.evaluate(() => { const $ = i => document.getElementById(i), R = e => e.getBoundingClientRect();
      return {zoom: ["zOut", "zFit", "zIn"].map(i => Math.round(R($(i)).top)), wrap: getComputedStyle($("zOut").parentElement).flexWrap, sw: Math.round(R(document.querySelector("#act .swb")).width), ok: Math.round(R($("oApprove")).width)}; });
    const b4 = await bar(p), b3 = await bar(r);
    check("the zoom buttons stay together, the switch is as wide as the buttons", [b4, b3].every(x => new Set(x.zoom).size === 1 && x.wrap === "nowrap" && Math.abs(x.sw - x.ok) <= 2), {b4, b3}); return {w, w2, hd};
  },
  async stage_list_folds_on_a_phone(b) { // one column: the list above the drawing shows the stage at work alone, and a button opens the rest
    const D = docs(DRAW(SHEET3), {p1: FINAL}, {p1: WIN});
    const cats = pg => pg.evaluate(() => { const $ = i => document.getElementById(i), R = e => e.getBoundingClientRect(), vis = e => getComputedStyle(e).display !== "none";
      const li = [...document.querySelectorAll("#catList > li")].filter(vis);
      return {rows: li.filter(e => e.classList.contains("cat")).map(e => e.querySelector(".nm").textContent), groups: li.filter(e => e.classList.contains("cgrp")).length,
        tog: vis($("catsTog")) ? $("catsTog").textContent : null, open: $("catsTog").getAttribute("aria-expanded"), listH: Math.round(R($("catList")).height),
        approveTop: Math.round(R($("oApprove")).top + scrollY), viewing: $("viewing").hidden ? null : $("viewingTxt").textContent, w: document.documentElement.scrollWidth}; });
    const p = await open(b, {docs: D}, {width: 400, height: 800}); let c = await cats(p); await shot(p, "40-phone-stage-list-folded");
    check("a phone shows the stage at work alone, and a button for the rest", c.rows.join() === "חלונות" && c.groups === 0 && c.tog === "כל השלבים" && c.open === "false" && c.listH < 60 && c.w <= 400, c);
    const folded = c.approveTop;
    await p.click("#catsTog"); c = await cats(p); await shot(p, "41-phone-stage-list-open");
    check("the button opens the whole list", c.rows.length === 16 && c.groups >= 5 && c.tog === "סגור" && c.open === "true" && c.approveTop - folded > 400 && c.w <= 400, {c, folded});
    await p.click('#catList li.cat button:has-text("קירות חוץ")'); await p.clock.runFor(100); c = await cats(p);
    check("a press on a stage shows it and folds the list", c.rows.join() === "חלונות" && c.tog === "כל השלבים" && c.open === "false" && c.viewing === "צופה בשלב שהסתיים: קירות חוץ" && c.approveTop - folded < 120, {c, folded});
    await p.click("#catList li.cat.cur button"); await p.clock.runFor(100); c = await cats(p);
    check("the stage at work is one press away", c.viewing === null && c.rows.join() === "חלונות", c);
    const q = await open(b, {docs: D}); c = await cats(q);   // beside the chat and on a desktop the list is beside the drawing: whole, no button
    check("a wide tool shows the whole list and no button", c.rows.length === 16 && c.tog === null, c); return {folded};
  },
  async layers_words(b) { // the screen says where its layers came from and how a tag moves; nothing waits for AutoCAD (the cloud does not read it)
    const HOW = "להעברת תגית: גרור אותה (במגע: לחץ עליה, ואז על השכבה).";
    const txt = pg => pg.evaluate(() => { const $ = i => document.getElementById(i), t = i => $(i).hidden ? null : $(i).textContent;
      return {src: t("layersSrc"), msg: t("layersMsg"), err: $("layersMsg").classList.contains("err"), count: $("layerCount").textContent, all: $("s-layers").innerText}; });
    const p = await open(b, {docs: LAYERS()}); let t = await txt(p); await shot(p, "42-layers-default");
    check("default layers: said so, and the office's own are asked for in the chat", t.src === "השרטוט בשכבות ברירת המחדל. " + HOW && t.msg === "רוצה את שכבות המשרד שלך? כתוב ל-Claude בשיחה." && !t.err
      && t.count === "" && !t.all.includes("אוטוקד") && !t.all.includes("ממתין"), t);
    // the office's layers, read by Claude from a file the client put in the job's folder
    const row = (name, isNew, roles) => ({name, aci: 7, linetype: "Continuous", on: true, isNew, roles, sugRoles: roles, suggested: true});
    const OFFICE = [row("WALL-EXT", false, ["wall_ext"]), row("WALL-INT", false, ["wall_int"]), row("A-GLAZ", true, ["window"]), row("A-DOOR-EXTR", true, ["door_ext"])];
    const withJob = extra => { const d = LAYERS(); d["plan2cad/job"] = {...d["plan2cad/job"], ...extra}; return d; };
    const q = await open(b, {docs: withJob({layers: OFFICE, layersSource: "office.dxf"})}); t = await txt(q); await shot(q, "43-layers-office");
    check("the office's layers: the file is named, and the tags left on a default layer are counted", t.src === "השכבות נקראו מהקובץ office.dxf. " + HOW
      && t.msg === "לחלק מהתגיות אין שכבה מתאימה אצלך; הן נשארות בשכבת ברירת מחדל." && t.count.startsWith("התוכן יעבור ל-2 שכבות שלך · ") && t.count.endsWith(" תגיות נשארות בברירת מחדל"), t);
    const r = await open(b, {docs: withJob({layersError: "הקובץ אינו DXF"})}); t = await txt(r);
    check("a file that could not be read: said, with both ways on", t.err && t.msg === "קריאת שכבות המשרד נכשלה (הקובץ אינו DXF). כתוב ל-Claude בשיחה, או סיים בשכבות ברירת המחדל.", t);
    const u = await open(b, {docs: withJob({layersStatus: "applied"})}); t = await txt(u);
    check("after the transfer nothing is said about moving a tag", t.src === null && t.msg === null, t);
  },
  // ---- the drawing file: downloaded from the client's drive, handed back through the tool ----
  async download_place(b) { // one fixed place in the top bar, on every screen
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: WIN})}); let s = await ui(p);
    check("no file yet: the place is there, and off", s.dl.off && s.dl.href === null && s.dl.menu === null, s.dl);
    const q = await open(b, {docs: docs({...DRAW(SHEET3), files: {work_1: [W(3), W(4)]}}, {p1: FINAL}, {p1: WIN})}); s = await ui(q); await shot(q, "44-download-place");
    check("drawing: the newest file of the floor on screen", !s.dl.off && s.dl.href === U("ID4") && s.dl.menu === null, s.dl);
    const tb = await q.evaluate(() => { const R = e => e.getBoundingClientRect(), d = R(document.getElementById("dlBtn")), bar = R(document.querySelector(".topbar")), rail = R(document.querySelector(".rail")), logo = R(document.querySelector(".topbar .logo"));
      return {inBar: d.top >= bar.top && d.bottom <= bar.bottom, between: d.right <= rail.left + 1 && d.left >= logo.right - 1, target: document.getElementById("dlBtn").target, text: document.getElementById("dlBtn").textContent.trim()}; });
    check("it sits in the top bar, between the steps and the logo, and opens outside the tool", tb.inBar && tb.between && tb.target === "_blank" && tb.text === "הורד קובץ", tb);
    const one = await ui(await open(b, {docs: docs({...DRAW(), files: {work: [{...W(2), title: "work_v2.dxf"}]}}, {p1: FINAL}, {p1: WIN})}));
    check("a job of one plan: its file has no floor number", one.dl.href === U("ID2"), one.dl);
    // the layers screen of a job with several floors: a short list, one link per floor
    const r = await open(b, {docs: docs({...DRAW(SHEET3, ["p1", "p3"]), step: "layers", files: {work_1: [W(4)], work_3: [{v: 2, file_id: "ID3-2", title: "work_3_v2.dxf"}]}},
      {p1: FINAL, p3: {...FINAL, n: 3, name: "גג"}}, {p1: approvedTo(15), p3: approvedTo(15)})}); s = await ui(r);
    check("several floors: the button has no file of its own", !s.dl.off && s.dl.href === null && s.dl.menu === null, s.dl);
    await r.click("#dlBtn"); await r.clock.runFor(50); s = await ui(r); await shot(r, "45-download-list");
    check("it opens a list: every floor's working file", JSON.stringify(s.dl.menu) === JSON.stringify(["קומת קרקע · work_1_v4.dxf -> " + U("ID4"), "גג · work_3_v2.dxf -> " + U("ID3-2")]), s.dl);
    await r.click("h1"); await r.clock.runFor(50); s = await ui(r); check("a press elsewhere closes it", s.dl.menu === null, s.dl);
    await fake(r, "merge", "plan2cad/job", {layersStatus: "applied", files: {final_1: [{v: 1, file_id: "F1", title: "final_1_v1.dxf"}], final_3: [{v: 1, file_id: "F3", title: "final_3_v1.dxf"}]}}); await r.clock.runFor(200);
    await r.click("#dlBtn"); await r.clock.runFor(50); s = await ui(r);
    check("after the transfer to the layers: the final files", JSON.stringify(s.dl.menu) === JSON.stringify(["קומת קרקע · final_1_v1.dxf -> " + U("F1"), "גג · final_3_v1.dxf -> " + U("F3")]), s.dl);
    // a phone: the icon alone, and the top bar is still one row (360 px, enlarged text)
    const ph = await open(b, {docs: docs({...DRAW(SHEET3), files: {work_1: [W(4)]}}, {p1: FINAL}, {p1: WIN})}, {width: 360, height: 740});
    await ph.addStyleTag({content: "html{font-size:130%}"}); await ph.clock.runFor(100); await shot(ph, "44b-download-place-phone");
    const hd = await ph.evaluate(() => { const R = e => e.getBoundingClientRect(), d = document.getElementById("dlBtn");
      return {label: getComputedStyle(d.querySelector(".t")).display, w: document.documentElement.scrollWidth, h: Math.round(R(document.querySelector(".topbar-in")).height), side: Math.round(R(d).width),
        mids: [...document.querySelectorAll(".rail button"), d].map(x => Math.round(R(x).top + R(x).height / 2))}; });
    check("a phone: the icon alone, in the same row as the steps", hd.label === "none" && hd.w <= 360 && hd.h < 76 && hd.side >= 30 && Math.max(...hd.mids) - Math.min(...hd.mids) <= 3, hd);
  },
  async edit_in_autocad(b) { // "הורד קובץ לעריכה ישירה באוטוקד" -> "העלה קובץ מתוקן"; approving with no file handed back asks first
    const base = () => docs({...DRAW(SHEET3), files: {work_1: [W(3), W(4)]}}, {p1: FINAL}, {p1: WIN});
    const settle = async pg => { for (let i = 0; i < 5; i++) { await pg.clock.runFor(150); await pg.evaluate(() => 0); } };
    const noDrive = pg => pg.context().route(/drive\.google\.com/, r => r.fulfill({status: 200, contentType: "text/plain", body: "x"}));
    const press = async pg => { const [pop] = await Promise.all([pg.context().waitForEvent("page"), pg.click("#oEdit")]); await pop.close(); await settle(pg); };
    // a DXF as AutoCAD saves it here: CRLF lines, Hebrew bytes of the ANSI_1255 code page (not UTF-8), and the tool's line
    const dxf = (job, kind, v) => Buffer.concat([Buffer.from("  0\r\nSECTION\r\n  2\r\nOBJECTS\r\n  0\r\nDICTIONARYVAR\r\n280\r\n     0\r\n  1\r\n" + (kind ? "plan2cad|" + job + "|" + kind + "|" + v : "x") + "\r\n  0\r\nENDSEC\r\n  1\r\n"),
      Buffer.from([0xe7, 0xe3, 0xf8]), Buffer.from("\r\n  0\r\nEOF\r\n")]);
    const pick = async (pg, buf, name = "work_1_v4 (1).dxf") => { await pg.setInputFiles("#fixFile", {name, mimeType: "", buffer: buf}); await settle(pg); return ui(pg); };
    const stage = pg => fake(pg, "read", "plan2cad/job/floors/p1/stages/window"), floor = pg => fake(pg, "read", "plan2cad/job/floors/p1");
    const p = await open(b, {docs: base()}); await noDrive(p); let s = await ui(p);
    check("before: a link that downloads the newest file of the floor", s.edit === "download" && s.btns[1] && (await p.getAttribute("#oEdit", "href")) === U("ID4") && (await p.textContent("#oEdit")) === "הורד קובץ לעריכה ישירה באוטוקד" && !s.sure && !s.fix, s);
    await press(p); s = await ui(p); let fl = await floor(p); await shot(p, "46-upload-corrected");
    check("pressed: the button is now \"העלה קובץ מתוקן\", and the press is kept on the floor", s.edit === "upload" && s.btns[1] && (await p.textContent("#oFix")) === "העלה קובץ מתוקן" && fl.edit.key === "window" && fl.edit.v === 4 && (await sent(p)).length === 0, {s, fl});
    await p.click("#oApprove"); await settle(p); s = await ui(p); await shot(p, "47-sure");
    check("\"מאשר\" with no file handed back asks first", s.sure && (await p.textContent("#sure b")) === "בטוח? לא העלית קובץ מתוקן" && (await stage(p)).status === "ready" && (await sent(p)).length === 0, s);
    await p.click('#sure [data-a="sure-no"]'); await settle(p); s = await ui(p);
    check("\"חזור\" leaves everything as it was", !s.sure && s.edit === "upload" && (await stage(p)).status === "ready", s);
    // a wrong file is told at once, and nothing is uploaded
    s = await pick(p, dxf("20261209-1200", "work_1", 3));
    check("an older version", s.fix === "זה קובץ של גרסה 3. הגרסה האחרונה היא 4: הורד אותה מהכלי וערוך אותה." && s.edit === "upload" && (await stage(p)).status === "ready", s);
    s = await pick(p, dxf("20261209-1200", "work_3", 4)); check("another floor's file", s.fix === "זה קובץ של קומה אחרת.", s.fix);
    s = await pick(p, dxf("20261209-1200", "final_1", 1)); check("the final file", s.fix === "זה הקובץ הסופי. לעריכה משתמשים בקובץ העבודה שמורידים מהכלי.", s.fix);
    s = await pick(p, dxf("other", "work_1", 4)); check("another job's file", s.fix === "הקובץ שייך לעבודה אחרת.", s.fix);
    s = await pick(p, dxf("", "", 0)); check("a file the tool did not make", s.fix === "הקובץ לא נוצר בכלי הזה. הורד את הקובץ מהכלי וערוך אותו.", s.fix);
    s = await pick(p, Buffer.from("hello")); check("not a drawing", s.fix === "הקובץ שנבחר אינו קובץ DXF.", s.fix);
    check("none of them was uploaded or sent", (await p.evaluate(() => window.__fake.uploads)) === 0 && (await sent(p)).length === 0 && (await stage(p)).status === "ready");
    // the right file: uploaded whole as text the store takes, the stage closed with it, Claude woken
    const good = dxf("20261209-1200", "work_1", 4); s = await pick(p, good);
    const w = await stage(p); fl = await floor(p); const st = await sent(p), text = await p.evaluate(() => window.__fake.texts.asset1 || "");
    check("the edited file is uploaded whole", Buffer.from(text, "base64").equals(good) && !s.fix, {chars: text.length, fix: s.fix});
    check("the stage is closed with it, and Claude is woken", w.status === "self_fixed" && w.fixed.assetId === "asset1" && w.fixed.v === 4 && w.fixed.enc === "base64" && w.fixed.name === "work_1_v4 (1).dxf"
      && fl.edit === null && st.length === 1 && /: stage:window:self_fixed \[p1\] /.test(st[0]), {w, edit: fl.edit, st});
    const toastOf = pg => pg.evaluate(() => { const t = document.getElementById("toast"); return t.classList.contains("show") ? t.textContent : ""; });
    check("the send went out: the file is marked as sent, and the tool says Claude is reading it", !!w.fixed.sentAt && s.retry === "" && (await toastOf(p)) === "הקובץ הועלה — Claude קורא את השינויים שלך", {fixed: w.fixed, retry: s.retry, toast: await toastOf(p)});
    // "אשר בלי קובץ": approved like any stage, and the edit is over
    const q = await open(b, {docs: base()}); await noDrive(q); await press(q);
    await q.click("#oApprove"); await settle(q); await q.click('#sure [data-a="sure-yes"]'); await settle(q); s = await ui(q); fl = await floor(q);
    check("\"אשר בלי קובץ\" approves the stage", (await stage(q)).status === "approved" && fl.edit === null && !s.sure, {s, edit: fl.edit});
    // a press that was kept shows the upload button after a reload; a newer version ends the edit
    const kept = () => docs({...DRAW(SHEET3), files: {work_1: [W(4)]}}, {p1: {...FINAL, edit: {key: "window", v: 4, at: ago(30)}}}, {p1: WIN});
    const r = await open(b, {docs: kept()}); await noDrive(r); s = await ui(r);
    check("a kept press: the upload button is back after a reload", s.edit === "upload" && s.btns[1], s);
    await fake(r, "merge", "plan2cad/job", {files: {work_1: [W(4), W(5)]}}); await settle(r); s = await ui(r);
    check("a newer version ends the edit: the newest file is offered", s.edit === "download" && (await r.getAttribute("#oEdit", "href")) === U("ID5") && !s.sure, s);
    // the platform refuses a send that follows a file pick (the desktop app): the stage is saved, no work is shown, and the line beside
    // "שלח ל-Claude" says by itself what waits. Nothing says that Claude is reading.
    const LINE = "הקובץ הועלה. לחץ כדי ש-Claude יקרא אותו";
    const d = await open(b, {docs: kept(), sendFail: true}); s = await pick(d, good); let ws = await stage(d);
    check("a refused send after the upload: the line says what waits, and no work is shown", s.retry === LINE && s.act === "הקובץ הועלה" && !s.moving && !s.stuck
      && ws.status === "self_fixed" && ws.fixed.assetId === "asset1" && !ws.fixed.sentAt && (await toastOf(d)) === "" && (await sent(d)).length === 0, {s, ws, toast: await toastOf(d)});
    await d.clock.runFor(60000); s = await ui(d); check("... and the wait is never called stuck", !s.stuck && s.retry === LINE && s.act === "הקובץ הועלה", s);
    // the wait is read from the store: the view was reloaded before the client pressed (he went to the chat and back), and the button is there
    const FX = {assetId: "asset1", name: "work_1_v4 (1).dxf", size: 100, v: 4, enc: "base64", at: ago(20)};
    const heldDocs = () => docs({...DRAW(SHEET3), files: {work_1: [W(4)]}}, {p1: FINAL}, {p1: {...WIN, window: {status: "self_fixed", note: "", history: [], fixed: FX}, door_ext: {status: "working", history: []}}});
    const h = await open(b, {docs: heldDocs()}); await settle(h); s = await ui(h); await shot(h, "48-file-waits-to-be-sent");
    check("after a reload the file still waits to be sent, and nothing is shown as working", s.retry === LINE && s.act === "הקובץ הועלה" && !s.stuck && !s.moving && !/working/.test(s.curCls), s);
    await h.clock.runFor(60000); s = await ui(h); check("... with no \"בדוק מצב\" in its place", !s.stuck && s.retry === LINE, s);
    await h.click("#retry [data-retry]"); await settle(h); s = await ui(h); const hs = await stage(h), hsent = await sent(h);
    check("the button sends it: the command leaves, the file is marked, and the next stage shows its work", hsent.length === 1 && /: stage:window:self_fixed \[p1\] /.test(hsent[0]) && !!hs.fixed.sentAt
      && s.retry === "" && s.act === "משרטט", {s, fixed: hs.fixed, hsent});
    // the file that closes the last category of the only floor: "מאשר" would move on to the layers over a file nobody read
    const lastDocs = () => docs({...DRAW(), files: {work: [{...W(4), title: "work_v4.dxf"}]}}, {p1: FINAL}, {p1: {...approvedTo(14), sections: {status: "self_fixed", note: "", history: [], fixed: FX}}});
    const hl = await open(b, {docs: lastDocs()}); await settle(hl); s = await ui(hl);
    check("the last category's file waits: \"מאשר\" is closed until it is sent", s.retry === LINE && s.act === "הקובץ הועלה" && !s.approve && !s.mainOn && s.screen === "draw", s);
    await hl.click("#retry [data-retry]"); await settle(hl); s = await ui(hl);
    check("... and opens once it was sent", s.retry === "" && s.approve && s.act === "מחכה לאישורך" && /: stage:sections:self_fixed \[p1\] /.test((await sent(hl))[0] || ""), s);
    const h2 = await open(b, {docs: docs({...DRAW(SHEET3), files: {work_1: [W(4)]}}, {p1: FINAL}, {p1: {...WIN, window: {status: "self_fixed", note: "", history: [], fixed: {...FX, sentAt: ago(10)}}, door_ext: {status: "ready", history: []}}})});
    await settle(h2); s = await ui(h2); check("a file that was sent is not offered again", s.retry === "" && s.act === "מחכה לאישורך" && s.approve, s);
    const h3 = await open(b, {docs: docs({...DRAW(SHEET3), files: {work_1: [W(4)]}}, {p1: FINAL}, {p1: {...WIN, window: {status: "self_fixed", note: "", history: []}, door_ext: {status: "ready", history: []}}})});
    await settle(h3); s = await ui(h3); check("a stage closed with no file (a job of an earlier version) waits for nothing", s.retry === "" && s.approve, s);
    const u = await open(b, {docs: kept(), uploadFail: true}); s = await pick(u, good);
    check("an upload that failed is said, and the stage waits", s.fix === "ההעלאה נכשלה: upload failed" && s.edit === "upload" && (await stage(u)).status === "ready", s);
    // a DWG: the picker takes it, the page turns it into a DXF (libredwg-web, loaded only now) and goes on the DXF path
    const DWG_ERR = "לא הצלחנו לקרוא את קובץ ה-DWG. שמור אותו כ-DXF ונסה שוב.", dwg = buf => Buffer.concat([Buffer.from("AC1032"), buf]);
    check("the picker takes DXF and DWG", (await p.getAttribute("#fixFile", "accept")) === ".dxf,.dwg");
    check("a DXF never loads the DWG library", !(await p.evaluate(() => window.__fake.dwgLoads)));
    const g = await open(b, {docs: kept()}); s = await pick(g, dwg(good), "work_1_v4.dwg"); const gw = await stage(g), gt = await g.evaluate(() => window.__fake.texts.asset1 || "");
    check("a DWG: converted, the DXF uploaded, the stage closed with it as from a DWG", Buffer.from(gt, "base64").equals(good) && !s.fix && gw.status === "self_fixed" && gw.fixed.assetId === "asset1"
      && gw.fixed.name === "work_1_v4.dwg" && gw.fixed.from === "dwg" && gw.fixed.size === good.length && gw.fixed.enc === "base64" && /: stage:window:self_fixed \[p1\] /.test((await sent(g))[0] || "")
      && (await g.evaluate(() => window.__fake.dwgLoads)) === 1, {fix: s.fix, fixed: gw.fixed});
    const gv = await open(b, {docs: kept()}); s = await pick(gv, dwg(dxf("20261209-1200", "work_1", 3)), "old.dwg");
    check("a DWG of an older version: the same check as a DXF, nothing uploaded", s.fix === "זה קובץ של גרסה 3. הגרסה האחרונה היא 4: הורד אותה מהכלי וערוך אותה." && (await gv.evaluate(() => window.__fake.uploads)) === 0, s.fix);
    for (const how of ["convertFail", "loadFail"]) {
      const x = await open(b, {docs: kept(), dwg: how}); s = await pick(x, dwg(good), "work_1_v4.dwg");
      check("a DWG that cannot be read (" + how + "): the message, nothing uploaded or sent", s.fix === DWG_ERR && s.edit === "upload" && (await stage(x)).status === "ready"
        && (await x.evaluate(() => window.__fake.uploads)) === 0 && (await sent(x)).length === 0, s);
      if (how === "loadFail") { s = await pick(x, dwg(good), "work_1_v4.dwg"); check("... a load that failed is tried again on the next pick", (await x.evaluate(() => window.__fake.dwgLoads)) === 2 && s.fix === DWG_ERR, s); }
    }
    // the line the engine writes (store/stamp.py) is the line the page reads: a file stamped by the engine itself, for a job whose id is not ASCII
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "p2c-stamp-")), real = path.join(tmp, "work.dxf"), jid = "עבודה-1";
    const py = cp.spawnSync(PY, ["-c", "import sys, ezdxf; sys.path.insert(0, sys.argv[1]); from store import stamp; d = ezdxf.new('R2000'); d.modelspace().add_line((0, 0), (1, 0)); d.saveas(sys.argv[2]); stamp.stamp_dxf(sys.argv[2], sys.argv[3], 'work_1', 4)", ROOT, real, jid], {encoding: "utf8"});
    const e = await open(b, {docs: docs({...DRAW(SHEET3), id: jid, files: {work_1: [W(4)]}}, {p1: {...FINAL, edit: {key: "window", v: 4, at: ago(30)}}}, {p1: WIN})});
    s = await pick(e, fs.readFileSync(real));
    check("a file stamped by the engine is taken by the page", py.status === 0 && !s.fix && (await stage(e)).status === "self_fixed", {py: py.stderr.slice(-300), fix: s.fix});
    // stage 0: the same hand-back, on the outline
    const o = await open(b, {docs: docs({...DRAW(), files: {work: [{...W(1), title: "work_v1.dxf"}]}}, {p1: FLOOR({outline: {...OUTLINE, status: "updated"}, edit: {key: "outline", v: 1, at: ago(30)}})})});
    s = await ui(o); check("stage 0 waits for the corrected file too", s.edit === "upload" && s.btns[1], s);
    await pick(o, dxf("20261209-1200", "work", 1), "work_v1.dxf"); fl = await floor(o); const so = await sent(o);
    check("the outline is read from the uploaded file", fl.outline.status === "self_fixed" && fl.outline.fixed.assetId === "asset1" && fl.edit === null && /: outline:self_fixed \[p1\] /.test(so[0] || "")
      && !!fl.outline.fixed.sentAt, {st: fl.outline.status, fixed: fl.outline.fixed, so});
    const od = await open(b, {docs: docs({...DRAW(), files: {work: [{...W(1), title: "work_v1.dxf"}]}}, {p1: FLOOR({outline: {...OUTLINE, status: "updated"}, edit: {key: "outline", v: 1, at: ago(30)}})})});
    await pick(od, Buffer.concat([Buffer.from("AC1032"), dxf("20261209-1200", "work", 1)]), "work_v1.dwg"); fl = await floor(od);
    check("stage 0: a DWG is read the same way", fl.outline.status === "self_fixed" && fl.outline.fixed.from === "dwg" && fl.outline.fixed.name === "work_v1.dwg" && /: outline:self_fixed \[p1\] /.test((await sent(od))[0] || ""), fl.outline);
    const ho = await open(b, {docs: docs({...DRAW(), files: {work: [{...W(1), title: "work_v1.dxf"}]}}, {p1: FLOOR({outline: {...OUTLINE, status: "self_fixed", fixed: {...FX, v: 1}}})})});
    await settle(ho); s = await ui(ho); check("stage 0: an uploaded file that was not sent waits the same way", s.retry === LINE && s.act === "הקובץ הועלה" && !s.stuck && !s.moving && !/working/.test(s.stage0), s);
    await ho.click("#retry [data-retry]"); await settle(ho); s = await ui(ho); const ofl = await floor(ho), osent = await sent(ho);
    check("... and the button sends it", /: outline:self_fixed \[p1\] /.test(osent[0] || "") && !!ofl.outline.fixed.sentAt && s.retry === "" && s.act === "קורא את הקונטור מהקובץ שערכת…", {s, fixed: ofl.outline.fixed, osent});
    // "העלה קובץ מתוקן" sends inside the click, and only then the file window opens (a send after it is refused: the window takes
    // the click). Claude waits for the file; the file picked within the wait is claimed, and nothing is sent after the upload.
    const choose = async (pg, sel) => { const [fc] = await Promise.all([pg.waitForEvent("filechooser", {timeout: 5000}), pg.click(sel)]); return fc; };
    const pendingCmd = async pg => (await fake(pg, "list", "cmds")).find(c => c.file === "pending");
    const c1 = await open(b, {docs: kept()}); let fc = await choose(c1, "#oFix");
    const atWindow = (await sent(c1)).length; await settle(c1); let pc = await pendingCmd(c1);
    check("the click sends first, and the file window opens after it", atWindow === 1 && /: stage:window:self_fixed \[p1\] /.test((await sent(c1))[0] || "") && !!pc && pc.cmd === "stage:window:self_fixed", {atWindow, pc});
    await fc.setFiles({name: "work_1_v4 (1).dxf", mimeType: "", buffer: good}); await settle(c1); s = await ui(c1); let cw = await stage(c1);
    check("the file picked is claimed: nothing is sent again, and the next stage is drawn", cw.status === "self_fixed" && cw.fixed.cmd === pc.id && !!cw.fixed.sentAt
      && (await sent(c1)).length === 1 && s.retry === "" && s.act === "משרטט" && (await toastOf(c1)) === "הקובץ הועלה — Claude קורא את השינויים שלך", {s, fixed: cw.fixed, sent: (await sent(c1)).length});
    // the window closed with no file: Claude is told to stop waiting; the next click sends again
    const c2 = await open(b, {docs: kept()}); fc = await choose(c2, "#oFix"); await settle(c2);
    await c2.dispatchEvent("#fixFile", "cancel"); await settle(c2); pc = await pendingCmd(c2); s = await ui(c2);
    check("cancelled: the command says so, and the stage still waits for its file", pc.cancelled === true && (await stage(c2)).status === "ready" && s.edit === "upload" && (await c2.textContent("#oFix")) === "העלה קובץ מתוקן", {pc, s});
    fc = await choose(c2, "#oFix"); check("... and the next click sends again before the window", (await sent(c2)).length === 2, (await sent(c2)).length);
    // a file that was not taken (another version): the window opens again at once, with no new send, and the right file is claimed
    const c3 = await open(b, {docs: kept()}); fc = await choose(c3, "#oFix"); await settle(c3); const id3 = (await pendingCmd(c3)).id;
    await fc.setFiles({name: "old.dxf", mimeType: "", buffer: dxf("20261209-1200", "work_1", 3)}); await settle(c3); s = await ui(c3);
    check("a file that is not taken is told, and the wait goes on", s.fix.startsWith("זה קובץ של גרסה 3") && (await stage(c3)).status === "ready", s.fix);
    fc = await choose(c3, "#oFix"); const again = (await sent(c3)).length;
    await fc.setFiles({name: "work_1_v4 (1).dxf", mimeType: "", buffer: good}); await settle(c3); cw = await stage(c3);
    check("... the window opens again with no new send, and the right file is claimed", again === 1 && cw.status === "self_fixed" && cw.fixed.cmd === id3 && (await sent(c3)).length === 1, {again, fixed: cw.fixed});
    // the click is over by the time the comment left: the window cannot open from it — "בחר קובץ" opens it, with no new send
    const c4 = await open(b, {docs: kept(), lateActivation: true});
    const [late] = await Promise.all([c4.waitForEvent("filechooser", {timeout: 1500}).then(() => true, () => false), c4.click("#oFix")]); await settle(c4);
    check("too late for the window: \"בחר קובץ\"", !late && (await c4.textContent("#oFix")) === "בחר קובץ" && (await sent(c4)).length === 1, {late, text: await c4.textContent("#oFix")});
    fc = await choose(c4, "#oFix"); await fc.setFiles({name: "work_1_v4 (1).dxf", mimeType: "", buffer: good}); await settle(c4); cw = await stage(c4);
    check("... it opens the window, and the file is claimed", (await sent(c4)).length === 1 && cw.status === "self_fixed" && !!cw.fixed.cmd, {sent: (await sent(c4)).length, fixed: cw.fixed});
    // a file picked after the wait (105 s), or after Claude stopped waiting: sent the way it was before the change
    const c5 = await open(b, {docs: kept()}); fc = await choose(c5, "#oFix"); await settle(c5); await c5.clock.runFor(110000);
    await fc.setFiles({name: "work_1_v4 (1).dxf", mimeType: "", buffer: good}); await settle(c5); cw = await stage(c5);
    check("a file picked after the wait is sent after the upload", (await sent(c5)).length === 2 && !cw.fixed.cmd && !!cw.fixed.sentAt, {sent: (await sent(c5)).length, fixed: cw.fixed});
    const c6 = await open(b, {docs: kept()}); fc = await choose(c6, "#oFix"); await settle(c6); pc = await pendingCmd(c6);
    await fake(c6, "merge", "cmds/" + pc.id, {local: {status: "done", result: "לא הגיע קובץ", t_done: T0}}); await settle(c6);
    await fc.setFiles({name: "work_1_v4 (1).dxf", mimeType: "", buffer: good}); await settle(c6); cw = await stage(c6);
    check("a file picked after Claude stopped waiting is sent after the upload", (await sent(c6)).length === 2 && !cw.fixed.cmd, {sent: (await sent(c6)).length, fixed: cw.fixed});
    // "אשר בלי קובץ" while Claude waits: the wait is called off
    const c7 = await open(b, {docs: kept()}); fc = await choose(c7, "#oFix"); await settle(c7);
    await c7.click("#oApprove"); await settle(c7); await c7.click('#sure [data-a="sure-yes"]'); await settle(c7); pc = await pendingCmd(c7);
    check("approved with no file: the wait is called off", pc.cancelled === true && (await stage(c7)).status === "approved", pc);
    // stage 0: the same
    const c8 = await open(b, {docs: docs({...DRAW(), files: {work: [{...W(1), title: "work_v1.dxf"}]}}, {p1: FLOOR({outline: {...OUTLINE, status: "updated"}, edit: {key: "outline", v: 1, at: ago(30)}})})});
    fc = await choose(c8, "#oFix"); const at8 = (await sent(c8)).length;
    await fc.setFiles({name: "work_v1.dxf", mimeType: "", buffer: dxf("20261209-1200", "work", 1)}); await settle(c8); fl = await floor(c8);
    check("stage 0: sent at the click, the file claimed", at8 === 1 && /: outline:self_fixed \[p1\] /.test((await sent(c8))[0] || "") && fl.outline.status === "self_fixed" && !!fl.outline.fixed.cmd && (await sent(c8)).length === 1, {at8, fixed: fl.outline.fixed});
  },
  async upload_sends_first(b) { // "העלה תמונה/PDF": the message to Claude leaves in the click, the file window opens after it
    const choose = async (pg, sel) => { const [fc] = await Promise.all([pg.waitForEvent("filechooser", {timeout: 5000}), pg.click(sel)]); return fc; };
    const p = await open(b, {docs: docs(JOB)}); let fc = await choose(p, "#upWrap"); const atWindow = (await sent(p)).length;
    await p.clock.runFor(300); const pc = (await fake(p, "list", "cmds")).find(c => c.file === "pending");
    check("the click sends first, and the file window opens after it", atWindow === 1 && /: source — /.test((await sent(p))[0] || "") && pc?.cmd === "source", {atWindow, pc});
    await fc.setFiles({name: "plan.png", mimeType: "image/png", buffer: Buffer.from("x")}); await p.clock.runFor(300); let s = await ui(p); const job = await fake(p, "read", "plan2cad/job");
    check("the file is claimed: Claude is reading it, and nothing waits for \"שלח ל-Claude\"", job.source.cmd === pc.id && !!job.source.sentAt && s.act === "מזהה את התוכניות בקובץ…" && s.retry === "" && (await sent(p)).length === 1, {s, source: job.source});
    const q = await open(b, {docs: docs(JOB)}); fc = await choose(q, "#upWrap"); await q.clock.runFor(300);
    await q.dispatchEvent("#upSrc", "cancel"); await q.clock.runFor(300); const qc = (await fake(q, "list", "cmds")).find(c => c.file === "pending"); s = await ui(q);
    check("cancelled: the command says so, and the screen waits for a file", qc.cancelled === true && s.act === "העלה תמונה או PDF של התוכנית" && (await q.textContent("#upWrapT")) === "העלה תמונה/PDF", {qc, s});
    const r = await open(b, {docs: docs(JOB), lateActivation: true});
    const [late] = await Promise.all([r.waitForEvent("filechooser", {timeout: 1500}).then(() => true, () => false), r.click("#upWrap")]); await r.clock.runFor(300);
    check("too late for the window: \"בחר קובץ\"", !late && (await r.textContent("#upWrapT")) === "בחר קובץ" && (await sent(r)).length === 1, {late});
    fc = await choose(r, "#upWrap"); check("... it opens the window with no new send", (await sent(r)).length === 1);
    return s;
  },
  async plans_that_cannot_be_read(b) { // no written dimension of a plan can be read: it is shown and cannot be marked (the engine draws from the dimensions alone)
    const BAD = {...SHEET3, items: SHEET3.items.map(i => i.id === "p2" ? {...i, unreadable: true, lowres: true} : i)};
    const p = await open(b, {docs: docs({...JOB, source: SRC, sheet: BAD, sheetViews: ["v1"]})}); let s = await ui(p); await shot(p, "33-plan-unreadable");
    const dom = () => p.evaluate(() => ({marks: [...document.querySelectorAll("#cfSheet .sh-item[data-plan]")].map(g => g.dataset.plan), labels: [...document.querySelectorAll("#cfSheet .sh-item:not(.off) .sh-tagtx")].map(e => e.textContent),
      frames: [...document.querySelectorAll("#cfSheet .sh-frame:not(.off)")].map(f => (f.dataset.plan || "-") + ":" + f.className.baseVal), toast: document.getElementById("toast").textContent}));
    let d = await dom();
    check("the plan's tag says it cannot be read, and carries no mark", s.conf && s.act === "בגיליון נמצאו 3 תוכניות. מה לשרטט?" && s.approve && s.sub === "שרטט את 2 התוכניות המסומנות"
      && d.marks.join() === "p1,p3" && d.labels.join("|") === "1 · קומת קרקע|2 · לא קריא|3 · גג" && d.frames[1] === "-:sh-frame bad", {s, d});
    await p.click("#cfSheet .sh-item.bad"); s = await ui(p); d = await dom();
    check("pressed, the tag says why — and marks nothing", d.toast === "המידות בקומה א׳ לא קריאות — נדרשת סריקה איכותית יותר" && d.marks.join() === "p1,p3" && s.sub === "שרטט את 2 התוכניות המסומנות", {s, d});
    await p.click("#cfApprove"); await p.clock.runFor(300); const job = await fake(p, "read", "plan2cad/job"); s = await ui(p);
    check("only the readable plans become floors", job.sheet.selected.join() === "p1,p3" && s.tabs.length === 2 && s.tabs.join("|") === "קומת קרקע/בעבודה on|גג/ממתין x", {sel: job.sheet.selected, tabs: s.tabs});
    const q = await open(b, {docs: docs({...JOB, source: SRC, sheet: {...SHEET3, items: SHEET3.items.map(i => i.kind === "plan" ? {...i, unreadable: true} : i)}, sheetViews: ["v1"]})});
    s = await ui(q); await shot(q, "34-nothing-readable");
    check("nothing can be drawn: said, approve closed, the way out is another file", s.conf && s.act === "המידות בקובץ לא קריאות — העלה סריקה איכותית יותר" && !s.approve && s.sub === "אין תוכנית שאפשר לשרטט — לחץ \"חזור\" והעלה קובץ אחר" && !s.stuck, s);
    await q.click("#cfBack"); await q.clock.runFor(200); s = await ui(q); check("back to the upload", s.act === "העלה תמונה או PDF של התוכנית" && s.upload, s); return s;
  },
  async long_permit_sheet(b) { // a permit sheet is a long strip: it keeps a height its drawings can be told apart at, and scrolls inside its own box
    const STRIP = {...SHEET3, pages: [{n: 1, w: 2400, h: 400}], items: [plan(1, "קומת קרקע", [1060, 230, 1240, 395]), plan(2, "קומה א׳", [1060, 30, 1240, 180]),
      {...SEC, px: [540, 60, 770, 210]}, {id: "e1", kind: "elevation", name: "חזית", page: 1, px: [280, 90, 500, 180]}]};
    let m;
    for (const [w, name] of [[400, "31-phone-long-sheet"], [794, "32-long-sheet"]]) {
      const p = await open(b, {docs: docs({...JOB, source: SRC, sheet: STRIP, sheetViews: ["v1"]})}, {width: w, height: 800}); await shot(p, name);
      m = await p.evaluate(TAGS); const t = m.tags.find(x => x.id === "p1");
      check(`long sheet at ${w}px: readable height, scrolls inside its box, opens on the first plan and its tag`, m.page <= m.win && m.h >= 200 && m.inner && t.frameSeen && t.seen && t.h >= 22, m);
      check(`long sheet at ${w}px: no tag on another, none off the page, every text inside its tag`, m.apart && m.inside && m.fits, m);
    }
    return m;
  },
  async tags_on_a_crowded_sheet(b) { // drawings side by side, narrower than their tags: a tag never lies on another — and a press on a tag is its own plan's, whatever frame it lies over
    const CROWD = {...SHEET3, items: [plan(1, "תוכנית קומת קרקע", [100, 200, 500, 900]), plan(2, "תוכנית קומה א׳", [520, 200, 920, 900]), plan(3, "תוכנית גג", [940, 210, 1340, 900]),
      {...SEC, px: [1360, 200, 1760, 700]}, {id: "e1", kind: "elevation", name: "חזית דרומית", page: 1, px: [1780, 205, 2390, 700]}, {id: "e2", kind: "elevation", name: "חזית מזרחית", page: 1, px: [1900, 1400, 2395, 1675]}]};
    let m;
    for (const [w, name] of [[1280, "35-crowded-sheet"], [794, "36-crowded-sheet-beside-chat"], [400, "37-crowded-sheet-phone"]]) {
      const p = await open(b, {docs: docs({...JOB, source: SRC, sheet: CROWD, sheetViews: ["v1"]})}, {width: w, height: 800}); await shot(p, name);
      m = await p.evaluate(TAGS);
      check(`crowded sheet at ${w}px: no tag on another, none off the page, every text inside its tag`, m.tags.length === 6 && m.apart && m.inside && m.fits && m.page <= m.win, m);
      const marks = () => p.evaluate(() => [...document.querySelectorAll("#cfSheet .sh-item.plan")].map(g => g.dataset.plan + ":" + g.getAttribute("aria-checked")).join());
      for (const [id, want] of [["p2", "p1:true,p2:false,p3:true"], ["p1", "p1:false,p2:false,p3:true"], ["p3", "p1:false,p2:false,p3:false"]]) {
        const wd = m.tags.find(x => x.id === id).w; await p.click(`#cfSheet .sh-item[data-plan="${id}"]`, {position: {x: wd - 8, y: 12}});   // the far end of the tag: over the next drawing's frame
        const got = await marks(); check(`crowded sheet at ${w}px: the far end of the tag of ${id} marks ${id} alone`, got === want, got);
      }
    }
    return m;
  },
  // ---- 1.2.0: the autopilot switch ----
  async autopilot_on_by_default(b) { // the confirmation screen: on when the job has no field; moves with no wake; "מאשר" writes it
    const p = await open(b, {docs: docs(auto(UP3))}); let s = await ui(p);
    check("on by default, and open while the plans wait", s.sw === "on|לפי שיקול דעת AI, הערות שלך בסוף", s.sw);
    await p.click("#cfSw"); await p.clock.runFor(200); s = await ui(p); let job = await at("plan2cad/job", p);
    check("switched off: written, no wake", job.autopilot === false && s.sw === "off|עוצר אחרי כל שלב לאישורך או הערותיך" && (await sent(p)).length === 0, {sw: s.sw, job: job.autopilot});
    await p.click("#cfSw"); await p.clock.runFor(200); await p.click("#cfApprove"); await p.clock.runFor(400); job = await at("plan2cad/job", p); const w = await sent(p);
    check("on again, then \"מאשר\": the usual wake, the switch written with the plans", !!job.autopilotAt && job.autopilot === true && job.step === "draw" && w.length === 1 && /: plans:confirmed \[p1\] /.test(w[0]), {w, job: job.autopilot});
    s = await ui(p); check("then all is locked", s.screen === "draw" && s.sw.startsWith("on:x|") && !s.mainOn && s.main === "מאשר|בסוף, בשלב ההערות", s);
    const q = await open(b, {docs: docs({...auto(UP3), sheet: {...SHEET1, items: SHEET1.items.map(i => ({...i, unreadable: true}))}})});
    check("no plan to draw: the switch does not move", (await ui(q)).sw.startsWith("on:x|"), (await ui(q)).sw); return s;
  },
  async autopilot_run(b) { // mock-up 03-draw-auto: everything locked, the progress from the store, the assumption on the stage
    const st = {...AUTO(3), window: {status: "working", eta: {startedAt: ago(20)}, note: "הנחה: השטח ליד המדרגות סומן כחלל סגור.", history: []}};
    const p = await open(b, {docs: docs(auto(DRAW(SHEET3)), {p1: FINAL}, {p1: st}, open1)}); let s = await ui(p); await shot(p, "50-draw-auto");
    check("drawing, stage 5 of 16, the bar moves", s.act === "משרטט" && s.meta === "שלב 5 מתוך 16" && s.moving && s.cur === "חלונות", s);
    check("everything locked, the switch too", !s.mainOn && s.main === "מאשר|בסוף, בשלב ההערות" && s.btns.join() === "false,false,false" && s.sw === "on:x|לפי שיקול דעת AI, הערות שלך בסוף", s);
    check("stages the autopilot finished carry a tick", s.cls["עמודים"] === "auto_done" && s.cls["קירות חוץ"] === "auto_done", s.cls);
    check("the assumption is said", s.note === "הנחה: השטח ליד המדרגות סומן כחלל סגור.", s.note);
    await fake(p, "merge", "plan2cad/job/floors/p1/stages/window", {status: "ready", note: ""}); await p.clock.runFor(200); s = await ui(p);
    check("1.2.2: a stage ready while the switch is on waits for the client (in a run Claude writes auto_done)", s.act === "מחכה לאישורך" && s.approve && s.sw.startsWith("on|"), s);
    const o = await open(b, {docs: docs(auto(DRAW()), {p1: FLOOR({outline: {...OUTLINE, status: "updated"}})}, {}, open1)}); s = await ui(o);
    check("stage 0 ready while the switch is on: waits for the client too", s.act === "מחכה לאישורך" && s.approve, s);
    const t = await open(b, {docs: docs(auto(DRAW(SHEET3, ["p1", "p3"])), {p1: FINAL, p3: {...FINAL, n: 3, name: "גג"}}, {p1: AUTO(15), p3: AUTO(15)}, open1)}); s = await ui(t);
    check("every floor drawn, the step not moved yet: still Claude's", s.act === "משרטט" && !s.mainOn, s); return s;
  },
  async autopilot_switched_while_waiting(b) { // 1.2.2: the switch only writes job.autopilot; "מאשר" goes on with the run; at a chat question the switch can go off
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: WIN})}); let s = await ui(p);
    check("off and open while the stage waits", s.sw === "off|עוצר אחרי כל שלב לאישורך או הערותיך" && s.approve, s);
    await p.click("#sw"); await p.clock.runFor(300); s = await ui(p); let w = await sent(p); const job = await at("plan2cad/job", p);
    check("on: written, no wake, the stage still waits", job.autopilot === true && w.length === 0 && s.act === "מחכה לאישורך" && s.approve && s.sw.startsWith("on|"), {w, a: job.autopilot, s});
    check("on: the time it went on is written (autopilotAt) — a stage that waited before it is the client's", !!job.autopilotAt && !isNaN(Date.parse(job.autopilotAt)), job.autopilotAt);
    await p.click("#oApprove"); await p.clock.runFor(300); s = await ui(p); w = await sent(p);
    check("\"מאשר\": the usual approval wakes Claude, who goes on with the run", w.length === 1 && /: stage:window:approved \[p1\] /.test(w[0]) && s.act === "משרטט" && !s.mainOn && s.sw.startsWith("on:x|"), {w, s});
    // the next stages are drawn already (one read covers them): the switch on → they are the run's, and Claude is woken all the same
    const rd = {status: "ready", note: "דלת אחת לבדיקה", history: []};
    const r2 = await open(b, {docs: docs(auto(DRAW()), {p1: FINAL}, {p1: {...WIN, door_ext: rd, wall_view: rd}})});
    await r2.click("#oApprove"); await r2.clock.runFor(300); s = await ui(r2); w = await sent(r2);
    const de = await at("plan2cad/job/floors/p1/stages/door_ext", r2), wi = await at("plan2cad/job/floors/p1/stages/wall_int", r2);
    check("the switch on and the next stage ready: marked auto_done, the run goes on, and Claude is woken", de.status === "auto_done" && wi.status === "working" && w.length === 1 && /: stage:window:approved \[p1\] /.test(w[0]) && s.act === "משרטט" && s.cur === "מחיצות פנים", {de, wi, w, s});
    const r3 = await open(b, {docs: docs(DRAW(), {p1: FINAL}, {p1: {...WIN, door_ext: rd}})}); await r3.click("#oApprove"); await r3.clock.runFor(300);
    check("the switch off: the next stage ready waits, no wake (as in 1.2.1)", (await sent(r3)).length === 0 && (await ui(r3)).cur === "דלתות חוץ" && (await ui(r3)).approve, await ui(r3));
    const q = await open(b, {docs: docs(auto(DRAW()), {p1: FINAL}, {p1: {...AUTO(2), column: {status: "clarify", chat: {status: "asked", text: "?", summary: null, at: ago(30)}, history: []}}})});
    s = await ui(q); check("a question in the chat: the switch can move", s.sw === "on|לפי שיקול דעת AI, הערות שלך בסוף" && s.ask, s);
    await q.click("#sw"); await q.clock.runFor(200);
    check("off: written, no wake", (await at("plan2cad/job", q)).autopilot === false && (await sent(q)).length === 0 && (await ui(q)).sw.startsWith("off|"), await ui(q));
    const r = await open(b, {docs: docs(DRAW(), {p1: FINAL}, {p1: {...approvedTo(2), column: {status: "working", eta: {startedAt: ago(20)}, history: []}}}, open1)});
    check("the switch is locked while the tool works", (await ui(r)).sw.startsWith("off:x|"), (await ui(r)).sw); return s;
  },
  // ---- 1.2.0: the notes step (a state of the drawing screen) ----
  async notes_none(b) { // mock-up 04-notes-none: one "מאשר · המשך לשכבות"
    const p = await open(b, {docs: docs(NOTES(["p1", "p2", "p3"]), NFL, {p1: AUTO(15), p2: AUTO(15), p3: AUTO(15)})}); let s = await ui(p); await shot(p, "51-notes-none");
    check("waits, all drawn", s.screen === "notes" && s.act === "מחכה לאישורך" && s.meta === "כל 16 השלבים שורטטו" && s.bar === "100%" && s.approve && s.main === "מאשר|המשך לשכבות" && s.nfix === null, s);
    check("every floor can be opened, a tick on each", JSON.stringify(s.tabs) === JSON.stringify(["קומת קרקע/✓ on", "קומה א׳/✓", "גג/✓"]), s.tabs);
    check("the first category is picked, every stage carries a tick, no switch", s.sel === "קירות חוץ" && Object.values(s.cls).every(c => c === "approved") && s.sw === "" && JSON.stringify(s.rail) === JSON.stringify(["העלאה:done:x", "שרטוט:done", "הערות:on", "שכבות:-:x"]), s);
    await p.click("#tabs .tab:nth-child(3)"); s = await ui(p); check("another floor", s.tabs[2] === "גג/✓ on" && s.title === "קירות חוץ · שכבה A-WALL-EXTR", s);
    await p.click("#oApprove"); await p.clock.runFor(200);
    check("on to the layers, no wake", (await ui(p)).screen === "layers" && (await at("plan2cad/job", p)).step === "layers" && (await sent(p)).length === 0, await ui(p)); return s;
  },
  async notes_write_and_fix(b) { // mock-ups 04-notes, 04-notes-other-stage, 04b-notes-fixing, 04-notes-after-fix
    const st = {...AUTO(15), window: {status: "auto_done", note: "הנחה: רוחב החלון נמדד מהתמונה.", history: []}};
    const p = await open(b, {docs: docs(NOTES(["p1", "p3"]), {p1: FINAL, p3: NFL.p3}, {p1: st, p3: AUTO(15)})});
    await p.click('#catList li[data-key="window"] button'); let s = await ui(p);
    check("a stage picked: its drawing and Claude's assumption", s.sel === "חלונות" && s.note === "הנחה: רוחב החלון נמדד מהתמונה." && !s.cm, s);
    await p.click("#oComments"); await p.fill("#cmText", "החלון בחדר השינה ברוחב 120, לא 150"); s = await ui(p);
    check("typed: the two fixes replace \"מאשר\" at once", s.nfix && s.nfix.join() === "true,true" && !s.saved && s.act === "מחכה להערותיך", s);
    await p.clock.runFor(1200); s = await ui(p); let w = await at("plan2cad/job/floors/p1/stages/window", p); await shot(p, "52-notes");
    check("saved by itself, no wake", w.clientNote?.text === "החלון בחדר השינה ברוחב 120, לא 150" && !!w.clientNote.at && s.saved && (await sent(p)).length === 0, {cn: w.clientNote, saved: s.saved});
    check("the note shows on the stage and the floor", s.cls["חלונות"] === "noted" && s.tabs[0] === "קומת קרקע/הערה אחת on", s);
    await p.click('#catList li[data-key="wall_ext"] button'); s = await ui(p); await shot(p, "53-notes-other-stage");
    check("another stage: \"תקן הערות לשלב\" locked", s.sel === "קירות חוץ" && s.nfix.join() === "false,true" && s.cmText === "", s);
    await p.click('#catList li[data-key="outline"] button'); await p.click("#oComments"); await p.fill("#cmText", "חסר חתך B"); await p.clock.runFor(1200);
    const fl = await at("plan2cad/job/floors/p1", p); s = await ui(p);
    check("stage 0: the note is the floor's outline.clientNote", fl.outline.clientNote?.text === "חסר חתך B" && fl.outline.status === "final" && fl.outline.vertices.length === 7 && s.tabs[0] === "קומת קרקע/2 הערות on", {cn: fl.outline.clientNote, tabs: s.tabs});
    await p.click('#catList li[data-key="window"] button'); s = await ui(p);
    check("back on the stage: its note in the box", s.cmText === "החלון בחדר השינה ברוחב 120, לא 150" && s.cm && s.saved, s);
    await p.click("#nFix"); await p.clock.runFor(400); s = await ui(p); w = await at("plan2cad/job/floors/p1/stages/window", p); let ws = await sent(p); await shot(p, "54-notes-fixing");
    check("fix one stage: the wake names it", ws.length === 1 && /: notes:fix:window \[p1\] /.test(ws[0]) && w.status === "fixing" && !!w.eta?.startedAt, {ws, w});
    check("fix one stage: the note is kept in the stage's history (1.2.3: the sanitary note was found only in the command)",
      (w.history || []).some(h => h.action === "note" && h.text === "החלון בחדר השינה ברוחב 120, לא 150" && !!h.at), w.history);
    await fake(p, "merge", "plan2cad/job/floors/p1/stages/window", {clientNote: null});   // Claude clears the note after the fix ...
    w = await at("plan2cad/job/floors/p1/stages/window", p);
    check("... and the history still holds it", (w.history || []).some(h => h.action === "note" && h.text === "החלון בחדר השינה ברוחב 120, לא 150"), w.history);
    check("fixing: same screen, locked, spinner on the stage", s.act === "מתקן" && s.meta === "חלונות" && s.moving && s.cmOff && s.nfix.join() === "false,false" && !s.btns[2] && s.cls["חלונות"] === "fixing" && s.tabs[0] === "קומת קרקע/מתקן on", s);
    await fake(p, "merge", "cmds/" + Object.keys(await p.evaluate(() => Object.fromEntries(window.__fake.list("cmds").map(c => [c.id, 1]))))[0], {local: {status: "working"}});
    await fake(p, "merge", "plan2cad/job/floors/p1/stages/window", {status: "auto_done", fixedAt: new Date(T0 + 60000).toISOString(), clientNote: null, eta: null});
    await p.clock.runFor(300); s = await ui(p); await shot(p, "55-notes-after-fix");
    check("fixed: the note is gone, a dot on the stage, the outline's note still waits", s.cls["חלונות"] === "fixed" && s.cmText === "" && s.act === "מחכה להערותיך" && s.nfix.join() === "false,true", s);
    await p.click('#catList li[data-key="wall_ext"] button'); s = await ui(p); check("the dot stays on another stage", s.cls["חלונות"] === "fixed", s.cls);
    await p.click('#catList li[data-key="window"] button'); await p.clock.runFor(200); s = await ui(p); w = await at("plan2cad/job/floors/p1/stages/window", p);
    check("pressed: the dot stays (Yaakov, 1.2.2)", s.cls["חלונות"] === "fixed" && w.seenFixAt === undefined, {cls: s.cls["חלונות"], w});
    await p.click("#nAll"); await p.clock.runFor(400); ws = await sent(p); const f2 = await at("plan2cad/job/floors/p1", p); s = await ui(p);
    check("fix all: one wake, every noted stage marked", ws.length === 2 && /: notes:fix_all \[p1\] /.test(ws[1]) && f2.outline.status === "fixing" && !!f2.outlineEta?.startedAt && s.cls["קונטור וחתכים"] === "fixing" && s.act === "מתקן", {ws, o: f2.outline.status}); return s;
  },
  async notes_on_another_floor(b) { // the notes cover every floor: a note on the second floor is fixed from its tab
    const p = await open(b, {docs: docs(NOTES(["p1", "p3"]), {p1: FINAL, p3: NFL.p3}, {p1: AUTO(15), p3: {...AUTO(15), dims: {status: "auto_done", clientNote: {text: "חסרה מידה כוללת", at: ago(60)}, history: []}}})});
    let s = await ui(p); check("the floor with the note says so", JSON.stringify(s.tabs) === JSON.stringify(["קומת קרקע/✓ on", "גג/הערה אחת"]) && s.act === "מחכה להערותיך" && s.nfix.join() === "false,true", s);
    await p.click("#tabs .tab:nth-child(2)"); s = await ui(p); check("its noted stage is picked", s.sel === "מידות" && s.cm && s.cmText === "חסרה מידה כוללת" && s.nfix.join() === "true,true", s);
    await p.click("#nFix"); await p.clock.runFor(300);
    check("the wake names the floor", /: notes:fix:dims \[p3\] /.test((await sent(p))[0] || ""), await sent(p));
    const q = await open(b, {docs: docs(NOTES(), {p1: {...FINAL, outline: {...OUTLINE, status: "final", note: "", questions: [{...QS[0], text: "חלל ליד המדרגות?", assumed: true}], answers: {"space:s0": "room"}}}}, {p1: AUTO(15)})});
    await q.click('#catList li[data-key="outline"] button'); s = await ui(q);
    check("stage 0: the question Claude answered itself is an assumption", s.note === "הנחה: חלל ליד המדרגות? — חלל", s.note); return s;
  },
  async notes_fix_that_stopped(b) { // a fix with no command at work: "בדוק מצב", as on every stage
    const p = await open(b, {docs: docs(NOTES(), {p1: FINAL}, {p1: {...AUTO(15), window: {status: "fixing", eta: {startedAt: ago(200)}, clientNote: {text: "x", at: ago(300)}, history: []}}})});
    await p.clock.runFor(25000); const s = await ui(p); check("stopped", s.act === "העבודה מתעכבת" && s.stuck, s); return s;
  },
  // ---- 1.2.2 ----
  async stage0_note(b) { // finding 2b: Claude's line on the outline is shown above the buttons, as a category's note
    const o = {...OUTLINE, status: "updated", note: "8 קווי קיר בלי מידה כתובה — מוקמו לפי התמונה, בדוק אותם"};
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: o})})}); let s = await ui(p); await shot(p, "60-stage0-note");
    check("the note above the buttons", s.note === "לבדיקה: 8 קווי קיר בלי מידה כתובה — מוקמו לפי התמונה, בדוק אותם" && s.approve && s.act === "מחכה לאישורך", s);
    const q = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: {...o, chat: {status: "summarized", summary: "המידה 420 היא 402", text: null, at: ago(1)}}})})});
    check("what was agreed in the chat comes first", (await ui(q)).note === "סוכם בשיחה: המידה 420 היא 402", (await ui(q)).note);
    const r = await open(b, {docs: docs(DRAW(), {p1: {...FINAL, outline: {...o, status: "final"}}}, {p1: WIN})});
    await r.click('#catList li.cat button >> nth=0'); s = await ui(r);
    check("looked back at: the note too", s.title.startsWith("קונטור וחתכים") && s.note.startsWith("לבדיקה: 8 קווי קיר"), s); return s;
  },
  async outline_chat_by_the_client(b) { // finding 2a: the client chose "הבהרה בשיחה" on stage 0; the session locks it, fixes, and the summary shows
    const p = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated"}})})});
    await p.click("#oChat"); let s = await ui(p);
    check("the line in the tool, nothing sent", s.chatLine && s.approve && (await sent(p)).length === 0, s);
    // outline_stage.py chat-begin, sent through an asset (patch.asset) as the session sends stage 0
    await p.evaluate(() => { window.__fake.blobs.cb1 = {outline: {status: "comments", feedback: {at: "2026-12-09T12:00:00Z", text: "המידה 420 היא 402", images: []}, chat: {status: "fixing", text: null, summary: "המידה 420 היא 402", at: "2026-12-09T12:00:00Z"}}}; });
    await fake(p, "write", "cmds/" + id(1), {cmd: "chat", floor: "p1", t0: T0 - 1000, status: "sent", local: {status: "working"}});
    await fake(p, "merge", "plan2cad/job/floors/p1", {patch: {asset: "cb1"}}); await p.clock.runFor(300); s = await ui(p);
    check("fixing what was agreed: locked", s.act === "מתקן לפי מה שסוכם בשיחה…" && !s.mainOn && s.btns.join() === "false,false,false" && !s.chatLine, s);
    await p.evaluate(() => { window.__fake.blobs.cb2 = {outline: {status: "updated", rev: 2, chat: {status: "summarized", text: null, summary: "המידה 420 היא 402", at: "2026-12-09T12:01:00Z"}}}; });
    await fake(p, "merge", "plan2cad/job/floors/p1", {patch: {asset: "cb2"}}); await p.clock.runFor(300); s = await ui(p);
    check("back: the summary above the buttons, \"מאשר\" open", s.act === "מחכה לאישורך" && s.note === "סוכם בשיחה: המידה 420 היא 402" && s.approve, s); return s;
  },
  async answer_the_question_in_the_tool(b) { // finding 7 → D: Claude's question can be answered in the note box as well
    const ask = {status: "clarify", chat: {status: "asked", text: "שתי דלתות פנים לא ברורות בסריקה.", summary: null, at: ago(20)}, history: []};
    const p = await open(b, {docs: docs(DRAW(SHEET3), {p1: FINAL}, {p1: {...approvedTo(7), door_int: ask}})}); let s = await ui(p);
    check("the question; the chat and the note box open, nothing else", s.act === "מחכה לך בשיחה" && s.note === "נדרשת הבהרה: שתי דלתות פנים לא ברורות בסריקה." && !s.mainOn && s.btns.join() === "true,false,true" && s.ask, s);
    check("the box button reads \"הבהרה כאן:\"", (await p.textContent("#oComments")).trim() === "הבהרה כאן:");
    await p.click("#oComments"); s = await ui(p);
    check("the box opens, \"מאשר\" stays shut", s.cm && s.main === "מאשר|המשך לשלב הבא" && !s.mainOn, s);
    await p.fill("#cmText", "הדלת לרחצה נפתחת פנימה; לפתח למסדרון אין דלת"); s = await ui(p); await shot(p, "61-clarify-answer-typed");
    check("typed: \"שלח\", the question still above", s.main === "שלח|" && s.mainOn && s.note === "נדרשת הבהרה: שתי דלתות פנים לא ברורות בסריקה.", s);
    await p.click("#oApprove"); await p.clock.runFor(300); s = await ui(p);
    const d = await at("plan2cad/job/floors/p1/stages/door_int", p), w = await sent(p);
    check("sent on the comments path; the question kept for Claude", d.status === "comments" && d.feedback.text === "הדלת לרחצה נפתחת פנימה; לפתח למסדרון אין דלת" && d.chat?.status === "asked" && d.chat.text === ask.chat.text && w.length === 1 && /: stage:door_int:comments \[p1\] /.test(w[0]), {d, w});
    check("fixing: locked, the question still shown", s.act === "מתקן לפי ההערות…" && !s.mainOn && s.btns.join() === "false,false,false" && !s.cm && s.note === "נדרשת הבהרה: שתי דלתות פנים לא ברורות בסריקה.", s); return s;
  },
  async notes_fix_result(b) { // finding 3 → E: what the fix of a note did, on the stage, with the blue dot
    const st = {...AUTO(15), column: {status: "auto_done", note: "הנחה: עמוד אחד מוסתר בריהוט.", fixedAt: ago(10), fixResult: "נספר שוב: 6, ללא שינוי", history: []}};
    const fl = {...FINAL, outline: {...OUTLINE, status: "final", fixedAt: ago(10), fixResult: "חתך B נוסף"}};
    const p = await open(b, {docs: docs(NOTES(), {p1: fl}, {p1: st})}); let s = await ui(p);
    check("the dot on the stages that were fixed", s.cls["עמודים"] === "fixed" && s.cls["קונטור וחתכים"] === "fixed", s.cls);
    await p.click('#catList li[data-key="column"] button'); await p.clock.runFor(200); s = await ui(p); await shot(p, "62-notes-fix-result");
    check("the stage picked: what the fix did, in Claude's line", s.sel === "עמודים" && s.note === "לפי הערתך: נספר שוב: 6, ללא שינוי", s.note);
    check("pressed: both dots stay (Yaakov, 1.2.2)", s.cls["עמודים"] === "fixed" && s.cls["קונטור וחתכים"] === "fixed", s.cls);
    await p.click('#catList li[data-key="outline"] button'); s = await ui(p);
    check("stage 0: outline.fixResult", s.note === "לפי הערתך: חתך B נוסף", s.note);
    await p.click('#catList li[data-key="wall_ext"] button'); s = await ui(p);
    check("a stage with no fix: Claude's own note as before", s.note === "", s.note); return s;
  },
  async edited_file_summary(b) { // finding 6 → F: Claude writes what it took from the edited file into the stage's note
    const st = {...approvedTo(2), column: {status: "self_fixed", fixed: {assetId: "a1", name: "work_v2.dxf", v: 2, enc: "base64", at: ago(30), sentAt: ago(30)}, note: "נקלטו מהקובץ: 2 עמודים הוזזו, 1 נמחק", history: []},
      window: {status: "ready", history: []}};
    const p = await open(b, {docs: docs(DRAW(), {p1: FINAL}, {p1: st})});
    await p.click('#catList li.cat.s-self_fixed button'); let s = await ui(p);
    check("the stage looked back at shows the summary", s.title.startsWith("עמודים") && s.note === "לבדיקה: נקלטו מהקובץ: 2 עמודים הוזזו, 1 נמחק" && !s.mainOn, s);
    const q = await open(b, {docs: docs(DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated", note: "נקלט מהקובץ: קיר צפוני הוארך ב-20"}})})});
    check("stage 0 back from the file: the summary above the buttons", (await ui(q)).note === "לבדיקה: נקלט מהקובץ: קיר צפוני הוארך ב-20", (await ui(q)).note);
    const r = await open(b, {docs: docs(NOTES(), {p1: FINAL}, {p1: {...AUTO(15), column: {...st.column}}})});
    await r.click('#catList li[data-key="column"] button'); s = await ui(r);
    check("and in the notes step", s.note === "לבדיקה: נקלטו מהקובץ: 2 עמודים הוזזו, 1 נמחק", s.note); return s;
  },
  // ---- demo: only with no runtime at all ----
  async demo(b) {
    const p = await open(b, null); const s = await ui(p); await shot(p, "30-demo-explicit");
    check("example only without a store", s.badge === "הדגמה מקומית" && s.screen === "draw" && s.drawn > 0 && s.approve, s); return s;
  },
};

// states of the store → the page and engine/tool_state.py must say the same thing
const QS = [{key: "space:s0", kind: "space", at: [100, 100], text: "?", options: [{v: "room", label: "חלל"}, {v: "solid", label: "קיר"}]}];
const open1 = {[id(50)]: working};
const TWO = DRAW(SHEET3, ["p1", "p3"]), ROOF = extra => ({n: 3, name: "גג", step: "trace", startedAt: ago(30), ...extra});
const FIXING = {status: "fixing", text: null, summary: "x", at: ago(30)};
const STATES = [
  ["no file", {...JOB}, {}, {}, {}],
  ["reading the file", {...JOB, source: SRC}, {}, {}, open1],
  ["file uploaded, Claude not told", {...JOB, source: {...SRC, sentAt: null}}, {}, {}, {}],
  ["no plan in the file", {...JOB, source: SRC, sheet: {...SHEET1, items: [SEC]}}, {}, {}, {}],
  ["plans to confirm", UP3, {}, {}, {}],
  ["one plan to confirm", {...JOB, source: SRC, sheet: SHEET1}, {}, {}, {}],
  ["one plan of three unreadable", {...JOB, source: SRC, sheet: {...SHEET3, items: SHEET3.items.map(i => i.id === "p2" ? {...i, unreadable: true} : i)}}, {}, {}, {}],
  ["no plan can be read", {...JOB, source: SRC, sheet: {...SHEET1, items: SHEET1.items.map(i => ({...i, unreadable: true}))}}, {}, {}, {}],
  ["second floor after an unreadable plan", DRAW({...SHEET3, items: SHEET3.items.map(i => i.id === "p2" ? {...i, unreadable: true} : i)}, ["p1", "p3"]), {p1: FINAL, p3: ROOF()}, {p1: approvedTo(15)}, open1],
  ["confirmed, step not moved", {...JOB, source: SRC, sheet: {...SHEET1, status: "confirmed", selected: ["p1"], confirmedAt: ago(5)}}, {}, {}, open1],
  ["floor analysing", DRAW(), {p1: FLOOR()}, {}, open1],
  ["floor without a document", DRAW(), {}, {}, open1],
  ["outline updated", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated"}})}, {}, {}],
  ["outline without status", DRAW(), {p1: FLOOR({outline: OUTLINE})}, {}, {}],
  ["outline, question open", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated", questions: QS}})}, {}, {}],
  ["outline, question answered", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated", questions: QS, choice: {"space:s0": "room"}}})}, {}, {}],
  ["outline does not close", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated", lengths: [1300, 520, 269, 450, 271, 560, 980]}})}, {}, {}],
  ["comments on the outline", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "comments", feedback: {at: ago(30), text: "x"}}})}, {}, open1],
  ["outline fixed after the chat", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "comments", feedback: {at: ago(30), text: "x"}, chat: FIXING}})}, {}, open1],
  ["approve requested", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "approve_requested", request: {at: ago(30)}}})}, {}, open1],
  ["approved, floor not moved", DRAW(), {p1: FLOOR({traceFinalAt: ago(5), outline: {...OUTLINE, status: "final"}})}, {}, open1],
  ["category working", DRAW(), {p1: FINAL}, {p1: {wall_ext: {status: "working", eta: {startedAt: ago(30), estSec: 240}, history: []}}}, open1],
  ["category ready", DRAW(), {p1: FINAL}, {p1: {wall_ext: {status: "ready", history: []}}}, {}],
  ["category pending", DRAW(), {p1: FINAL}, {}, {}],
  ["category comments", DRAW(), {p1: FINAL}, {p1: {...approvedTo(2), column: {status: "comments", eta: {startedAt: ago(30), estSec: 150}, history: []}}}, open1],
  ["category fixed after the chat", DRAW(), {p1: FINAL}, {p1: {...approvedTo(2), column: {status: "comments", eta: {startedAt: ago(30), estSec: 150}, chat: FIXING, history: []}}}, open1],
  ["category waits in the chat", DRAW(), {p1: FINAL}, {p1: {...approvedTo(2), column: {status: "clarify", chat: {status: "asked", text: "?", summary: null, at: ago(30)}, history: []}}}, {}],
  ["skip then ready", DRAW(), {p1: FINAL}, {p1: {...approvedTo(5), wall_view: {status: "skip", history: []}, wall_int: {status: "ready", history: []}}}, {}],
  ["changes to decide", DRAW(), {p1: {...FINAL, changes: {at: ago(30), items: [{cat: "wall_ext", modified: 2}]}}}, {p1: {...approvedTo(1), slab: {status: "ready", history: []}}}, {}],
  ["edited file uploaded, Claude not told", DRAW(), {p1: FINAL}, {p1: {...approvedTo(2), column: {status: "self_fixed", fixed: {assetId: "a1", name: "work_v2.dxf", v: 2, enc: "base64", at: ago(20)}, history: []}, window: {status: "working", history: []}}}, {}],
  ["edited file sent, being read", DRAW(), {p1: FINAL}, {p1: {...approvedTo(2), column: {status: "self_fixed", fixed: {assetId: "a1", name: "work_v2.dxf", v: 2, enc: "base64", at: ago(20), sentAt: ago(15)}, history: []}, window: {status: "working", history: []}}}, open1],
  ["last category's edited file uploaded, Claude not told", DRAW(), {p1: FINAL}, {p1: {...approvedTo(14), sections: {status: "self_fixed", fixed: {assetId: "a1", name: "work_v2.dxf", v: 2, enc: "base64", at: ago(20)}, history: []}}}, {}],
  ["edited outline file uploaded, Claude not told", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "self_fixed", fixed: {assetId: "a1", name: "work_v1.dxf", v: 1, enc: "base64", at: ago(20)}}})}, {}, {}],
  ["edited outline file sent, being read", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "self_fixed", request: {at: ago(15)}, fixed: {assetId: "a1", name: "work_v1.dxf", v: 1, enc: "base64", at: ago(20), sentAt: ago(15)}}})}, {}, open1],
  ["second floor analysing", TWO, {p1: FINAL, p3: ROOF()}, {p1: approvedTo(15)}, open1],
  ["second floor, category ready", TWO, {p1: FINAL, p3: ROOF({step: "draw", outline: {...OUTLINE, status: "final"}})}, {p1: approvedTo(15), p3: {wall_ext: {status: "ready", history: []}}}, {}],
  ["all floors approved", TWO, {p1: FINAL, p3: ROOF({step: "draw", outline: {...OUTLINE, status: "final"}})}, {p1: approvedTo(15), p3: approvedTo(15)}, {}],
  ["one floor approved", DRAW(), {p1: FINAL}, {p1: approvedTo(15)}, {}],
  ["autopilot: a stage working", auto(DRAW()), {p1: FINAL}, {p1: {...AUTO(3), window: {status: "working", eta: {startedAt: ago(20)}, history: []}}}, open1],
  ["autopilot: a stage ready", auto(DRAW()), {p1: FINAL}, {p1: {...AUTO(3), window: {status: "ready", history: []}}}, open1],
  ["autopilot: outline ready", auto(DRAW()), {p1: FLOOR({outline: {...OUTLINE, status: "updated"}})}, {}, open1],
  ["autopilot: changes to decide", auto(DRAW()), {p1: {...FINAL, changes: {at: ago(30), items: [{cat: "wall_ext", modified: 2}]}}}, {p1: {...AUTO(1), slab: {status: "ready", history: []}}}, {}],
  ["autopilot: every floor drawn, step not moved", auto(TWO), {p1: FINAL, p3: ROOF({step: "draw", outline: {...OUTLINE, status: "final"}})}, {p1: AUTO(15), p3: AUTO(15)}, open1],
  ["autopilot: a question in the chat", auto(DRAW()), {p1: FINAL}, {p1: {...AUTO(2), column: {status: "clarify", chat: {status: "asked", text: "?", summary: null, at: ago(30)}, history: []}}}, {}],
  ["autopilot: approved, the run goes on", auto(DRAW()), {p1: FINAL}, {p1: {...AUTO(3), window: {status: "approved", history: []}, door_ext: {status: "working", eta: {startedAt: ago(5)}, history: []}}}, open1],
  ["the question answered in the tool", DRAW(), {p1: FINAL}, {p1: {...approvedTo(2), column: {status: "comments", eta: {startedAt: ago(10)}, chat: {status: "asked", text: "?", summary: null, at: ago(30)}, feedback: {at: ago(10), text: "x"}, history: []}}}, open1],
  ["outline with Claude's note", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated", note: "8 קווי קיר בלי מידה כתובה"}})}, {}, {}],
  ["outline back from the chat", DRAW(), {p1: FLOOR({outline: {...OUTLINE, status: "updated", chat: {status: "summarized", summary: "x", text: null, at: ago(1)}}})}, {}, {}],
  ["notes, fixed with a result", NOTES(), {p1: FINAL}, {p1: {...AUTO(15), window: {status: "auto_done", fixedAt: ago(5), fixResult: "ללא שינוי", clientNote: null}}}, {}],
  ["autopilot off: a stage of the run left ready", DRAW(), {p1: FINAL}, {p1: {...AUTO(3), window: {status: "ready", history: []}}}, {}],
  ["notes, none", NOTES(["p1", "p3"]), {p1: FINAL, p3: NFL.p3}, {p1: AUTO(15), p3: AUTO(15)}, {}],
  ["notes, a note on a stage", NOTES(), {p1: FINAL}, {p1: {...AUTO(15), window: {status: "auto_done", clientNote: {text: "x", at: ago(5)}}}}, {}],
  ["notes, a note on stage 0", NOTES(), {p1: {...FINAL, outline: {...OUTLINE, status: "final", clientNote: {text: "x", at: ago(5)}}}}, {p1: AUTO(15)}, {}],
  ["notes, an empty note", NOTES(), {p1: FINAL}, {p1: {...AUTO(15), window: {status: "auto_done", clientNote: {text: "  ", at: ago(5)}}}}, {}],
  ["notes, a note on the second floor", NOTES(["p1", "p3"]), {p1: FINAL, p3: NFL.p3}, {p1: AUTO(15), p3: {...AUTO(15), dims: {status: "auto_done", clientNote: {text: "x", at: ago(5)}}}}, {}],
  ["notes, fixing", NOTES(), {p1: FINAL}, {p1: {...AUTO(15), window: {status: "fixing", eta: {startedAt: ago(20)}, clientNote: {text: "x", at: ago(30)}}}}, open1],
  ["notes, fixing stage 0", NOTES(), {p1: {...FINAL, outline: {...OUTLINE, status: "fixing", clientNote: {text: "x", at: ago(30)}}, outlineEta: {startedAt: ago(20)}}}, {p1: AUTO(15)}, open1],
  ["notes, fixed", NOTES(), {p1: FINAL}, {p1: {...AUTO(15), window: {status: "auto_done", fixedAt: ago(5), clientNote: null}}}, {}],
  ["layers being applied", {...TWO, step: "layers", layersStatus: "apply_requested"}, {p1: FINAL}, {p1: approvedTo(15), p3: approvedTo(15)}, open1],
  ["layers applied", {...TWO, step: "layers", layersStatus: "applied"}, {p1: FINAL}, {p1: approvedTo(15), p3: approvedTo(15)}, {}],
];
async function crossCheck(b) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "p2c-"));
  for (const [name, job, floors, stages, cmds] of STATES) {
    const f = path.join(tmp, "s.json"); fs.writeFileSync(f, JSON.stringify({job, floors, stages}));
    const r = cp.spawnSync(PY, [path.join(ROOT, "engine", "tool_state.py"), f, "--json"], {encoding: "utf8"});
    let t; try { t = JSON.parse(r.stdout); } catch (e) { check("tool_state runs: " + name, false, r.stderr || r.stdout); continue; }
    const p = await open(b, {docs: docs(job, floors, stages, cmds)}), s = await ui(p); opened.length = 0; await p.context().close();
    check("approve — " + name, s.approve === t.approve_open, {page: s.approve, script: t});
    check("text — " + name, s.act === t.shows, {page: s.act, script: t.shows});
    check("exit — " + name, r.status === (["busy", "inconsistent"].includes(t.verdict) ? 1 : 0), {status: r.status, verdict: t.verdict});
    if (OBSERVE) console.log(" ", name.padEnd(30), "| page:", s.act, s.approve ? "[מאשר פתוח]" : "", "| script:", t.verdict);
  }
  fs.rmSync(tmp, {recursive: true, force: true});
}

(async () => {
  const browser = await chromium.launch(process.env.PW_CHROME ? {executablePath: process.env.PW_CHROME} : {});
  for (const [name, fn] of Object.entries(scenarios)) {
    if (ONLY && name !== ONLY) continue;
    const before = failed; let s;
    try { s = await fn(browser); } catch (e) { failed++; console.log("  ERROR", name, String(e).split("\n")[0]); }
    for (const p of opened.splice(0)) {   // in whatever state the scenario left it, nothing is wider than the window
      const w = await p.evaluate(() => [document.documentElement.scrollWidth, innerWidth]).catch(() => null);
      if (w) check("no sideways scroll", w[0] <= w[1], w); await p.context().close().catch(() => {});
    }
    console.log(failed === before ? "ok  " : "FAIL", name, OBSERVE && s ? JSON.stringify(s) : "");
  }
  if (!ONLY && !arg("page")) { const before = failed; await crossCheck(browser); console.log(failed === before ? "ok  " : "FAIL", `page = tool_state.py on ${STATES.length} states`); }
  await browser.close();
  if (errors.length) { failed++; console.log("page errors:", [...new Set(errors)].join(" | ")); }
  console.log(OBSERVE ? "observed" : failed ? `${failed} of ${n} checks failed` : `all ${n} checks passed`);
  process.exit(OBSERVE || !failed ? 0 : 1);
})();
