import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const rootDir = path.resolve(import.meta.dirname, "..");
const outDir = path.join(rootDir, ".next", "test-dist");

fs.rmSync(outDir, { recursive: true, force: true });

const tscBin = path.join(rootDir, "node_modules", "typescript", "bin", "tsc");

execFileSync(
  process.execPath,
  [
    tscBin,
    "--module",
    "commonjs",
    "--moduleResolution",
    "node",
    "--target",
    "es2020",
    "--esModuleInterop",
    "--strict",
    "--skipLibCheck",
    "--outDir",
    outDir,
    path.join(rootDir, "lib", "api.ts"),
    path.join(rootDir, "tests", "api.test.ts"),
  ],
  { stdio: "inherit" }
);

execFileSync(
  process.execPath,
  ["--test", path.join(outDir, "tests", "api.test.js")],
  { stdio: "inherit" }
);
