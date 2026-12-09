// Browser checks of ui/plan2cad.html against a stand-in for the artifact runtime (fake_claude.js).
// Developer tool — needs Node with Playwright and Chromium; the client's run uses tests/test_engine.py only.
// usage: node tests/ui/run.js [--shots=<dir>] [--page=<html>] [--only=<name>] [--observe]
//   --shots    save a screenshot per scenario        --page     another copy of the page (e.g. an older version)
//   --observe  print what the page shows, check nothing (to see how an older version behaves in the same states)
// Every state that the store can be in is also given to engine/tool_state.py: the page and the script must agree on
// whether "מאשר" is open and on the text the client sees.
const {chromium} = require("playwright");
const path = require("path"), fs = require("fs"), os = require("os"), cp = require("child_process");

const arg = k => { const a = process.argv.find(x => x.startsWith("--" + k)); return a ? (a.includes("=") ? a.split("=").slice(1).join("=") : true) : null; };
const ROOT = path.resolve(__dirname, "..", ".."), PAGE = path.resolve(arg("page") || path.join(ROOT, "ui", "plan2cad.html"));
const FAKE = path.join(__dirname, "fake_claude.js"), SHOTS = arg("shots"), ONLY = arg("only"), OBSERVE = !!arg("observe");
const T0 = Date.UTC(2026, 11, 9, 12, 0, 0), ago = s => new Date(T0 - s * 1000).toISOString(), id = s => String(T0 - s * 1000);

const V = [[0, 0], [1240, 0], [1240, 520], [1050, 710], [600, 712], [560, 980], [0, 980]];
const JOB = {id: "20261209-1200", jobName: "20261209-1200", provider: "gdrive", folder_id: "F", files: {}, step: "trace"};
const SRC = {assetId: "a0", name: "plan.png", type: "image/png", at: ago(60)};
const OUTLINE = {rev: 1, vertices: V, note: ""};
const working = {cmd: "source", t0: T0 - 50000, status: "sent", local: {status: "working"}};
const docs = (job, stages = {}, cmds = {}) => Object.assign({"plan2cad/job": job},
  ...Object.entries(stages).map(([k, v]) => ({["plan2cad/job/stages/" + k]: v})), ...Object.entries(cmds).map(([k, v]) => ({["cmds/" + k]: v})));
const approvedTo = n => Object.fromEntries(["wall_ext", "slab", "column", "window", "door_ext", "wall_view", "wall_int", "door_int", "stairs",
  "sanitary", "furniture", "kitchen", "dims", "text", "sections"].slice(0, n).map(k => [k, {status: "approved", history: []}]));

let failed = 0, n = 0;
const errors = [];
function check(name, cond, detail) { n++; if (!cond) { failed++; console.log("  FAIL", name, detail === undefined ? "" : JSON.stringify(detail)); } }

async function open(browser, init) {
  const ctx = await browser.newContext({viewport: {width: 1280, height: 860}, deviceScaleFactor: SHOTS ? 2 : 1, locale: "he-IL"});
  const page = await ctx.newPage();
  await page.clock.install({time: T0});
  if (init) { await page.addInitScript(i => { window.__fakeInit = i; }, init); await page.addInitScript({path: FAKE}); }
  page.on("pageerror", e => errors.push(String(e)));
  await page.goto("file://" + PAGE);
  await page.clock.runFor(300);
  return page;
}
const ui = page => page.evaluate(() => { const $ = i => document.getElementById(i), li0 = document.querySelector("#catList li.cat"), cur = document.querySelector("#catList li.cat.cur");
  return {badge: $("modeBadge").textContent, act: $("actTxt").textContent, dot: $("actDot").className.replace("dot", "").trim(),
    approve: !$("oApprove").disabled, stage0: li0 ? li0.className : "", cur: cur ? cur.querySelector(".nm").textContent : "", curCls: cur ? cur.className : "",
    cover: $("cover").hidden ? null : $("cover").textContent.trim(), upload: !$("cover").hidden && !!$("cover").querySelector("label"),
    drawn: $("dsvg").childElementCount, stuck: $("stuckBtn") ? !$("stuckBtn").hidden : null, note: $("actNote").hidden ? "" : $("actNote").textContent, dotShown: !$("actDot").hidden,
    retry: !$("retry").hidden, upHidden: $("upWrap").hidden, bar: document.querySelector("#pbar i").style.width, demoBar: !$("demoBar").hidden}; });
async function shot(page, name) { if (SHOTS) { fs.mkdirSync(SHOTS, {recursive: true}); await page.screenshot({path: path.join(SHOTS, name + ".png"), fullPage: true}); } }

const scenarios = {
  // ---- connecting: no plan of any kind before the store answered ----
  async connecting(b) {
    const p = await open(b, {delays: {db: "never"}}); let s = await ui(p); await shot(p, "01-connecting");
    check("badge", s.badge === "מתחבר…", s); check("text", s.act === "מתחבר…" && s.cover === "מתחבר…", s);
    check("nothing drawn", s.drawn === 0 && !s.upload && s.upHidden, s); check("stage 0 waits", /s-pending/.test(s.stage0), s); check("closed", !s.approve, s);
    await p.clock.runFor(10500); s = await ui(p);
    check("says the data is late", s.act === "החיבור מתעכב — ממתין לנתונים" && s.drawn === 0, s); return s;
  },
  async cached_old_plan(b) { // a copy of an earlier plan kept by the browser must not flash before the store's answer
    const p = await open(b, {latency: 3000, cache: docs({...JOB, source: SRC, outline: {...OUTLINE, status: "updated"}}), docs: docs(JOB)});
    let s = await ui(p); await shot(p, "02-cached-copy-not-shown");
    check("cached copy not shown", s.drawn === 0 && s.act === "מתחבר…" && !s.approve, s);
    await p.clock.runFor(3200); s = await ui(p);
    check("then the real state", s.badge === JOB.jobName && s.act === "העלה תמונה או PDF של התוכנית" && s.drawn === 0, s); return s;
  },
  async no_job_yet(b) { // the page is published before the session writes the job
    const p = await open(b, {docs: {}}); let s = await ui(p);
    check("waits, no example", s.act === "מתחבר…" && s.drawn === 0 && s.badge === "מתחבר…", s);
    await p.clock.runFor(10500); s = await ui(p); await shot(p, "03-no-session");
    check("names the cause", s.act === "אין סשן plan2cad פעיל — פתח סשן וכתוב plan2cad", s);
    await p.evaluate(j => window.__fake.write("plan2cad/job", j), JOB); await p.clock.runFor(100); s = await ui(p);
    check("connects when the job is written", s.badge === JOB.jobName && s.upload, s); return s;
  },
  async store_missing(b) {
    const p = await open(b, {missing: ["db"]}); const s = await ui(p); await shot(p, "04-no-store");
    check("no store: says so, no example", s.act === "אין חיבור לנתונים" && s.dot === "bad" && s.drawn === 0 && s.badge === "אין חיבור", s); return s;
  },
  async slow_comments(b) { // the job must not wait for the other capabilities
    const p = await open(b, {delays: {comments: "never", assets: "never"}, docs: docs(JOB)}); const s = await ui(p);
    check("live without comments/assets", s.badge === JOB.jobName, s); return s;
  },
  // ---- stage 0 ----
  async no_file(b) { // "קונטור וחתכים" waits; nothing turns before a file is uploaded
    const p = await open(b, {docs: docs(JOB)}); const s = await ui(p); await shot(p, "05-no-file-waiting");
    check("pending, no indicator", /s-pending/.test(s.stage0) && s.dot === "" && (s.bar === "0px" || s.bar === "0"), s);
    check("asks for a file", s.act === "העלה תמונה או PDF של התוכנית" && s.upload && !s.approve && !s.stuck, s); return s;
  },
  async analyzing(b) {
    const p = await open(b, {docs: docs({...JOB, source: SRC}, {}, {[id(50)]: working})}); const s = await ui(p); await shot(p, "06-analyzing");
    check("working", /s-working/.test(s.stage0) && s.dot === "busy" && s.act === "מנתח את התמונה…" && !s.approve && !s.stuck, s); return s;
  },
  async outline_without_status(b) { // the state of the client's run: the outline is there, its status was never written
    const p = await open(b, {docs: docs({...JOB, source: SRC, outline: OUTLINE}, {}, {[id(50)]: {...working, local: {status: "done", t_done: T0 - 5000}}})});
    const s = await ui(p); await shot(p, "07-outline-without-status");
    check("ready for review", s.act === "מוכן לבדיקה שלך" && s.approve && /s-ready/.test(s.stage0) && s.drawn > 0 && !s.stuck, s); return s;
  },
  async outline_unknown_status(b) {
    const p = await open(b, {docs: docs({...JOB, source: SRC, outline: {...OUTLINE, status: "ready"}})}); const s = await ui(p);
    check("ready for review", s.act === "מוכן לבדיקה שלך" && s.approve, s); return s;
  },
  async upload(b) {
    const p = await open(b, {docs: docs(JOB)});
    await p.setInputFiles("#upSrc", {name: "plan.png", mimeType: "image/png", buffer: Buffer.from("x")}); await p.clock.runFor(300);
    let s = await ui(p); const sent = await p.evaluate(() => window.__fake.sent), cmds = await p.evaluate(() => window.__fake.list("cmds"));
    check("uploaded → analysing, Claude woken", s.act === "מנתח את התמונה…" && sent.length === 1 && /: source/.test(sent[0]) && cmds.length === 1 && cmds[0].cmd === "source", {s, sent, cmds});
    const q = await open(b, {docs: docs(JOB), uploadFail: true});
    await q.setInputFiles("#upSrc", {name: "plan.png", mimeType: "image/png", buffer: Buffer.from("x")}); await q.clock.runFor(300); s = await ui(q);
    check("failed upload → waiting again, not analysing", s.act === "העלה תמונה או PDF של התוכנית" && /s-pending/.test(s.stage0), s); return s;
  },
  // ---- a stage that stopped moving ----
  async stuck_command_ended(b) { // the command ended, stage 0 still shows work
    const cid = id(120), p = await open(b, {docs: docs({...JOB, source: {...SRC, at: ago(600)}}, {}, {[cid]: {...working, local: {status: "done", t_done: T0 - 60000, result: "סיימתי"}}})});
    let s = await ui(p); await shot(p, "08-stuck-check-button");
    check("button instead of the indicator", s.stuck && s.act === "העבודה מתעכבת" && !s.dotShown && s.cover === "העבודה מתעכבת" && /s-stuck/.test(s.stage0) && (s.bar === "0px" || s.bar === "0") && !s.approve, s);
    await p.click("#stuckBtn"); await p.clock.runFor(300); s = await ui(p); await shot(p, "09-checking");
    const sent = await p.evaluate(() => window.__fake.sent), cmds = await p.evaluate(() => window.__fake.list("cmds"));
    check("wakes Claude with cmd check", sent.length === 1 && /^plan2cad cmd \d+: check /.test(sent[0]) && cmds.some(c => c.cmd === "check" && c.status === "sent"), {sent, cmds});
    check("shows the check", s.act === "בודק מצב…" && !s.stuck && s.dot === "busy" && s.dotShown, s);
    const chk = cmds.find(c => c.cmd === "check").id; // the session syncs: writes the outline (status from the script) and answers the command
    await p.evaluate(([c, o, t]) => { window.__fake.merge("plan2cad/job", {outline: o}); window.__fake.merge("cmds/" + c, {local: {status: "done", t_done: t, result: "הקונטור נכתב"}}); },
      [chk, {...OUTLINE, status: "updated"}, T0 + 400]);
    await p.clock.runFor(16000); s = await ui(p);
    check("after the sync: ready", s.act === "מוכן לבדיקה שלך" && s.approve && !s.stuck, s); return s;
  },
  async stuck_grace(b) { // the store's documents arrive one by one: no button in the first seconds after a command ends
    const p = await open(b, {docs: docs({...JOB, source: {...SRC, at: ago(600)}}, {}, {[id(120)]: {...working, local: {status: "done", t_done: T0 - 3000}}})});
    let s = await ui(p); check("not yet", !s.stuck && s.act === "מנתח את התמונה…", s);
    await p.clock.runFor(21000); s = await ui(p); check("after 20 s", s.stuck, s); return s;
  },
  async stuck_check_unanswered(b) { // the check itself got no answer: the button comes back, with what the last check said
    const p = await open(b, {docs: docs({...JOB, source: {...SRC, at: ago(900)}}, {}, {[id(300)]: {...working, local: {status: "error", t_done: T0 - 280000, result: "הקריאה נכשלה"}},
      [id(200)]: {cmd: "check", t0: T0 - 200000, status: "sent", local: {status: "done", t_done: T0 - 190000, result: "העבודה נכשלה — העלה את הקובץ שוב"}}})});
    const s = await ui(p); await shot(p, "10-stuck-after-check");
    check("button with the check's answer", s.stuck && s.note === "העבודה נכשלה — העלה את הקובץ שוב", s); return s;
  },
  async stuck_error_line(b) { // Claude ended the command with an error line (e.g. a question it could not put in the tool): the line stays visible
    const p = await open(b, {docs: docs({...JOB, source: {...SRC, at: ago(600)}}, {}, {[id(620)]: {...working, local: {status: "error", t_done: T0 - 60000, result: "בגיליון כמה תוכניות — כתוב בשיחה איזו לשרטט"}}})});
    const s = await ui(p); await shot(p, "10b-stuck-error-line");
    check("button with Claude's line", s.stuck && s.note === "בגיליון כמה תוכניות — כתוב בשיחה איזו לשרטט", s); return s;
  },
  async stuck_overrun(b) { // a category runs past twice its estimate while its command is still "working"
    const st = {wall_ext: {status: "working", eta: {startedAt: ago(1200), estSec: 240}, history: []}};
    const p = await open(b, {docs: docs({...JOB, step: "draw", source: SRC, outline: {...OUTLINE, status: "final"}}, st, {[id(1200)]: {...working, cmd: "outline:final"}})});
    const s = await ui(p); await shot(p, "11-stuck-category");
    check("button on a category", s.stuck && s.act === "העבודה מתעכבת" && /s-stuck/.test(s.curCls) && s.cur === "קירות חוץ", s); return s;
  },
  async within_estimate(b) {
    const st = {wall_ext: {status: "working", eta: {startedAt: ago(100), estSec: 240}, history: []}};
    const p = await open(b, {docs: docs({...JOB, step: "draw", source: SRC, outline: {...OUTLINE, status: "final"}}, st, {[id(100)]: {...working, cmd: "outline:final"}})});
    const s = await ui(p); check("no button while it works", !s.stuck && s.act === "משרטט קירות חוץ…" && /s-working/.test(s.curCls) && s.bar !== "0px", s); return s;
  },
  async approved_but_not_moved(b) { // outline approved, the step never moved on: shown as work, so the button can appear
    const p = await open(b, {docs: docs({...JOB, source: SRC, traceFinalAt: ago(300), outline: {...OUTLINE, status: "final"}}, {}, {[id(300)]: {...working, local: {status: "done", t_done: T0 - 290000}}})});
    const s = await ui(p); check("stuck, not a dead end", s.stuck && !s.approve, s); return s;
  },
  // ---- demo: only with no runtime at all ----
  async demo(b) {
    const p = await open(b, null); const s = await ui(p); await shot(p, "12-demo-explicit");
    check("example only without a store", s.badge === "הדגמה מקומית" && s.drawn > 0 && s.approve, s); return s;
  },
};

// states of the store → the page and engine/tool_state.py must say the same thing
const QS = [{key: "space:s0", kind: "space", at: [100, 100], text: "?", options: [{v: "room", label: "חלל"}, {v: "solid", label: "קיר"}]}];
const open1 = {[id(50)]: working};
const STATES = [
  ["no file", {...JOB}, {}, {}],
  ["analysing", {...JOB, source: SRC}, {}, open1],
  ["outline updated", {...JOB, source: SRC, outline: {...OUTLINE, status: "updated"}}, {}, {}],
  ["outline without status", {...JOB, source: SRC, outline: OUTLINE}, {}, {}],
  ["outline, question open", {...JOB, source: SRC, outline: {...OUTLINE, status: "updated", questions: QS}}, {}, {}],
  ["outline, question answered", {...JOB, source: SRC, outline: {...OUTLINE, status: "updated", questions: QS, choice: {"space:s0": "room"}}}, {}, {}],
  ["outline does not close", {...JOB, source: SRC, outline: {...OUTLINE, status: "updated", lengths: [1300, 520, 269, 450, 271, 560, 980]}}, {}, {}],
  ["comments on the outline", {...JOB, source: SRC, outline: {...OUTLINE, status: "comments", feedback: {at: ago(30), text: "x"}}}, {}, open1],
  ["approve requested", {...JOB, source: SRC, outline: {...OUTLINE, status: "approve_requested", request: {at: ago(30)}}}, {}, open1],
  ["approved, step not moved", {...JOB, source: SRC, traceFinalAt: ago(5), outline: {...OUTLINE, status: "final"}}, {}, open1],
  ["category working", {...JOB, step: "draw", outline: {...OUTLINE, status: "final"}}, {wall_ext: {status: "working", eta: {startedAt: ago(30), estSec: 240}, history: []}}, open1],
  ["category ready", {...JOB, step: "draw", outline: {...OUTLINE, status: "final"}}, {wall_ext: {status: "ready", history: []}}, {}],
  ["category pending", {...JOB, step: "draw", outline: {...OUTLINE, status: "final"}}, {}, {}],
  ["category comments", {...JOB, step: "draw", outline: {...OUTLINE, status: "final"}}, {...approvedTo(2), column: {status: "comments", eta: {startedAt: ago(30), estSec: 150}, history: []}}, open1],
  ["skip then ready", {...JOB, step: "draw", outline: {...OUTLINE, status: "final"}}, {...approvedTo(5), wall_view: {status: "skip", history: []}, wall_int: {status: "ready", history: []}}, {}],
  ["changes to decide", {...JOB, step: "draw", outline: {...OUTLINE, status: "final"}, changes: {at: ago(30), items: [{cat: "wall_ext", modified: 2}]}}, {...approvedTo(1), slab: {status: "ready", history: []}}, {}],
  ["all approved", {...JOB, step: "draw", outline: {...OUTLINE, status: "final"}}, approvedTo(15), {}],
];
async function crossCheck(b) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "p2c-"));
  for (const [name, job, stages, cmds] of STATES) {
    const f = path.join(tmp, "s.json"); fs.writeFileSync(f, JSON.stringify({job, stages}));
    const r = cp.spawnSync("python3", [path.join(ROOT, "engine", "tool_state.py"), f, "--json"], {encoding: "utf8"});
    let t; try { t = JSON.parse(r.stdout); } catch (e) { check("tool_state runs: " + name, false, r.stderr || r.stdout); continue; }
    const p = await open(b, {docs: docs(job, stages, cmds)}), s = await ui(p); await p.context().close();
    check("approve — " + name, s.approve === t.approve_open, {page: s.approve, script: t});
    check("text — " + name, t.stage === "all_approved" ? t.shows.startsWith(s.act) : s.act === t.shows, {page: s.act, script: t.shows});
    check("exit — " + name, r.status === (["busy", "inconsistent"].includes(t.verdict) ? 1 : 0), {status: r.status, verdict: t.verdict});
    if (OBSERVE) console.log(" ", name.padEnd(28), "| page:", s.act, s.approve ? "[מאשר פתוח]" : "", "| script:", t.verdict);
  }
  fs.rmSync(tmp, {recursive: true, force: true});
}

(async () => {
  const browser = await chromium.launch();
  for (const [name, fn] of Object.entries(scenarios)) {
    if (ONLY && name !== ONLY) continue;
    const before = failed; let s;
    try { s = await fn(browser); } catch (e) { failed++; console.log("  ERROR", name, String(e).split("\n")[0]); }
    console.log(failed === before ? "ok  " : "FAIL", name, OBSERVE && s ? JSON.stringify(s) : "");
  }
  if (!ONLY && !arg("page")) { const before = failed; await crossCheck(browser); console.log(failed === before ? "ok  " : "FAIL", `page = tool_state.py on ${STATES.length} states`); }
  await browser.close();
  if (errors.length) { failed++; console.log("page errors:", [...new Set(errors)].join(" | ")); }
  console.log(OBSERVE ? "observed" : failed ? `${failed} of ${n} checks failed` : `all ${n} checks passed`);
  process.exit(OBSERVE || !failed ? 0 : 1);
})();
