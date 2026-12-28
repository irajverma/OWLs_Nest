import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const rootDir = path.resolve(import.meta.dirname, "..");
const outDir = path.join(rootDir, ".expo", "test-dist");

fs.rmSync(outDir, { recursive: true, force: true });

const tscBin = path.join(rootDir, "node_modules", "typescript", "bin", "tsc");

execFileSync(
  process.execPath,
  [tscBin, "-p", path.join(rootDir, "tsconfig.test.json")],
  { stdio: "inherit" }
);

execFileSync(
  process.execPath,
  ["--test", path.join(outDir, "tests", "mobile-core.test.js")],
  { stdio: "inherit" }
);
