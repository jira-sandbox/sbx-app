// Minimal "build": copies src/ to dist/ so the build check has something to do.
import { cpSync, rmSync, readdirSync } from "node:fs";

rmSync("dist", { recursive: true, force: true });
cpSync("src", "dist", { recursive: true });
console.log(`Built ${readdirSync("dist").length} file(s) into dist/.`);
