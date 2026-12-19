// Developer tool: ui/plan2cad.html -> ui/plan2cad.min.html, the copy that is published (1.2.4). The publishing tools make the
// session read the page before it publishes it (Artifact refuses a file not read in the conversation; publish_files reads every
// file Claude did not write), and that read stays in the context that is read again on every click — so the published copy has
// no comments and no indentation. The first line carries the sha256 of the source: tests/test_engine.py fails when the source
// changed and this was not run again.
// usage: node tools/build_min.js          (needs html-minifier-terser: npm i html-minifier-terser)
const fs = require("fs"), path = require("path"), crypto = require("crypto");
const {minify} = require("html-minifier-terser");
const UI = path.resolve(__dirname, "..", "ui"), SRC = path.join(UI, "plan2cad.html"), OUT = path.join(UI, "plan2cad.min.html");
(async () => {
  const src = fs.readFileSync(SRC);
  const sha = crypto.createHash("sha256").update(src).digest("hex");
  const min = await minify(src.toString("utf8"), {collapseWhitespace: true, conservativeCollapse: true, removeComments: true,
    minifyCSS: true, minifyJS: {compress: {passes: 2}, mangle: true, format: {comments: false, ascii_only: false}}, keepClosingSlash: true});
  fs.writeFileSync(OUT, "<!-- plan2cad.min.html from plan2cad.html sha256:" + sha + " — built by tools/build_min.js, do not edit -->\n" + min);
  console.log("OUT", OUT, src.length, "->", fs.statSync(OUT).size, "bytes");
})();
