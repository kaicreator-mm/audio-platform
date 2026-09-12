// api:check — drift gate for the generated OpenAPI client.
//
// Regenerates src/api/{operations,generated}.ts from apps/ops-api/openapi.json
// into a temp directory (via the existing API_CLIENT_OUT_DIR hook of
// generate-api-client.mjs) and compares byte-for-byte with the committed
// files. Exits 1 when the committed client no longer matches the OpenAPI
// snapshot; it never rewrites the working tree.
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { execPath } from "node:process";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const generator = join(root, "scripts", "generate-api-client.mjs");
const generatedFiles = ["src/api/operations.ts", "src/api/generated.ts"];

const outDir = await mkdtemp(join(tmpdir(), "ops-web-api-check-"));
try {
  const child = spawnSync(execPath, [generator], {
    stdio: "inherit",
    env: { ...process.env, API_CLIENT_OUT_DIR: outDir },
  });
  if (child.status !== 0) process.exit(child.status ?? 1);

  let drift = false;
  for (const rel of generatedFiles) {
    const committed = await readFile(join(root, rel), "utf8");
    const regenerated = await readFile(join(outDir, rel), "utf8");
    if (committed !== regenerated) {
      drift = true;
      console.error(`DRIFT: ${rel} differs from a fresh apps/ops-api/openapi.json regeneration`);
    } else {
      console.log(`OK: ${rel} matches apps/ops-api/openapi.json`);
    }
  }
  if (drift) {
    console.error("API client drift detected. Run `pnpm api:regenerate` and commit the updated client.");
    process.exit(1);
  }
  console.log("api:check OK — generated client is in sync with apps/ops-api/openapi.json");
} finally {
  await rm(outDir, { recursive: true, force: true });
}
