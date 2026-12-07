// Intro text shown above each section's list of posts.
// Edit the text in the matching intro_*.json file (Markdown is allowed).
import fs from "node:fs";
import path from "node:path";
import markdownIt from "markdown-it";

const md = markdownIt({ html: true });
const dir = path.dirname(new URL(import.meta.url).pathname);
const intros = {};
for (const file of fs.readdirSync(dir)) {
  const m = file.match(/^intro_(.+)\.json$/);
  if (!m) continue;
  const { intro } = JSON.parse(fs.readFileSync(path.join(dir, file), "utf8"));
  intros[m[1].replace(/_/g, "-")] = intro ? md.render(intro) : "";
}
export default intros;
