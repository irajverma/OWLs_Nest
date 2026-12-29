import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const rootDir = path.resolve(import.meta.dirname, "..");
const outDir = path.join(rootDir, ".next", "test-dist");

fs.rmSync(outDir, { recursive: true, force: true });

const tscBin = path.join(rootDir, "node_modules", "typescript", "bin", "tsc");

const tsFiles = [
  path.join(rootDir, "lib", "types.ts"),
  path.join(rootDir, "lib", "barcode.ts"),
  path.join(rootDir, "lib", "formatters.ts"),
  path.join(rootDir, "lib", "api.ts"),
  path.join(rootDir, "lib", "urls.ts"),
  path.join(rootDir, "lib", "serving.ts"),
  path.join(rootDir, "lib", "product-view.ts"),
  path.join(rootDir, "lib", "compare.ts"),
  path.join(rootDir, "lib", "metadata.ts"),
  path.join(rootDir, "lib", "scanner.ts"),
  path.join(rootDir, "lib", "scanner-controller.ts"),
  path.join(rootDir, "tests", "barcode.test.ts"),
  path.join(rootDir, "tests", "formatters.test.ts"),
  path.join(rootDir, "tests", "api.test.ts"),
  path.join(rootDir, "tests", "urls.test.ts"),
  path.join(rootDir, "tests", "product-view.test.ts"),
  path.join(rootDir, "tests", "serving.test.ts"),
  path.join(rootDir, "tests", "compare.test.ts"),
  path.join(rootDir, "tests", "metadata.test.ts"),
  path.join(rootDir, "tests", "scanner.test.ts"),
  path.join(rootDir, "tests", "scanner-controller.test.ts"),
  path.join(rootDir, "tests", "stabilization.test.ts"),
];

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
    ...tsFiles,
  ],
  { stdio: "inherit" }
);

const compiledTestFiles = [
  path.join(outDir, "tests", "barcode.test.js"),
  path.join(outDir, "tests", "formatters.test.js"),
  path.join(outDir, "tests", "api.test.js"),
  path.join(outDir, "tests", "urls.test.js"),
  path.join(outDir, "tests", "product-view.test.js"),
  path.join(outDir, "tests", "serving.test.js"),
  path.join(outDir, "tests", "compare.test.js"),
  path.join(outDir, "tests", "metadata.test.js"),
  path.join(outDir, "tests", "scanner.test.js"),
  path.join(outDir, "tests", "scanner-controller.test.js"),
  path.join(outDir, "tests", "stabilization.test.js"),
];

execFileSync(process.execPath, ["--test", ...compiledTestFiles], {
  stdio: "inherit",
});
