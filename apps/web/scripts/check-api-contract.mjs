import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const web = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const api = resolve(web, "../api");
const pkg = resolve(web, "../../packages/api-client");
const temp = mkdtempSync(resolve(tmpdir(), "dayweave-contract-"));
const snapshot = resolve(temp, "openapi.json");
const types = resolve(temp, "schema.ts");

function run(command, args, cwd) {
  const result = spawnSync(command, args, { cwd, stdio: "inherit" });
  if (result.error) throw result.error;
  if (result.status !== 0) throw new Error(`${command} exited with ${result.status}`);
}

try {
  run("uv", ["run", "--locked", "python", "scripts/export_openapi.py", "--out", snapshot], api);
  run("pnpm", ["exec", "openapi-typescript", snapshot, "-o", types], web);
  for (const [actual, expected] of [[snapshot, resolve(pkg, "openapi.json")], [types, resolve(pkg, "src/generated/schema.ts")]]) {
    if (!readFileSync(actual).equals(readFileSync(expected))) throw new Error(`契约文件需要更新: ${expected}`);
  }
  console.log("OpenAPI 快照和生成类型与后端一致");
} finally {
  rmSync(temp, { recursive: true, force: true });
}
