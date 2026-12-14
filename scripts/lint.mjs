// Minimal "lint": checks every JavaScript file parses, and that no console.log
// was left in src/. Good enough to see the lint check pass and fail.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { execFileSync } from "node:child_process";

const roots = ["src", "test", "scripts"];
const files = [];
const walk = (dir) => {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (/\.(m?js)$/.test(name)) files.push(path);
  }
};
roots.forEach(walk);

let problems = 0;
for (const file of files) {
  try {
    execFileSync(process.execPath, ["--check", file], { stdio: "pipe" });
  } catch (error) {
    problems++;
    console.error(`Syntax error in ${file}\n${error.stderr}`);
  }
  if (file.startsWith("src") && /console\.log\(/.test(readFileSync(file, "utf8"))) {
    problems++;
    console.error(`${file}: remove console.log before merging`);
  }
}

console.log(`Linted ${files.length} files, ${problems} problem(s).`);
process.exit(problems ? 1 : 0);
