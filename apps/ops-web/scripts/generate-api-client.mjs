import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const outDir = process.env.API_CLIENT_OUT_DIR ? resolve(process.env.API_CLIENT_OUT_DIR) : root;
const snapshot = JSON.parse(await readFile(resolve(root, "../ops-api/openapi.json"), "utf8"));
const operations = Object.entries(snapshot.paths ?? {})
  .flatMap(([path, methods]) => Object.keys(methods).map((method) => `${method.toUpperCase()} ${path}`))
  .sort();
const header = "// Generated from apps/ops-api/openapi.json. Do not edit by hand.\n";
const operationBody = `${header}export const OPERATIONS = ${JSON.stringify(operations, null, 2)} as const;\n`;
await mkdir(resolve(outDir, "src/api"), { recursive: true });
await writeFile(resolve(outDir, "src/api/operations.ts"), operationBody, "utf8");

// openapi-typescript 7.x is incompatible with the native TypeScript 7
// compiler (`ts.factory` is undefined at load time), so this structural
// generator keeps regeneration deterministic while emitting the same useful
// `components` and `paths` types straight from the OpenAPI snapshot.
function refType(ref) {
  return `components["schemas"]["${ref.split("/").at(-1)}"]`;
}

function schemaType(schema) {
  if (!schema || typeof schema !== "object") return "unknown";
  if (schema.$ref) return refType(schema.$ref);
  if (schema.anyOf || schema.oneOf) {
    return (schema.anyOf ?? schema.oneOf).map(schemaType).join(" | ");
  }
  if (schema.allOf) return schema.allOf.map(schemaType).join(" & ");
  if (schema.const !== undefined) return JSON.stringify(schema.const);
  if (schema.type === "array" || schema.items || schema.prefixItems) {
    if (schema.prefixItems) {
      return `[${schema.prefixItems.map(schemaType).join(", ")}]`;
    }
    return `Array<${schemaType(schema.items)}>`;
  }
  if (schema.type === "object" || schema.properties || schema.additionalProperties) {
    const properties = schema.properties ?? {};
    const fields = Object.entries(properties).map(([name, value]) => {
      const optional = !(schema.required ?? []).includes(name);
      return `${JSON.stringify(name)}${optional ? "?" : ""}: ${schemaType(value)};`;
    });
    const additional = schema.additionalProperties && schema.additionalProperties !== true
      ? schemaType(schema.additionalProperties)
      : schema.additionalProperties === true ? "unknown" : null;
    if (additional) fields.push(`[key: string]: ${additional};`);
    return fields.length ? `{ ${fields.join(" ")} }` : "Record<string, never>";
  }
  if (schema.enum) return schema.enum.map((value) => JSON.stringify(value)).join(" | ");
  if (schema.type === "string") return "string";
  if (schema.type === "integer" || schema.type === "number") return "number";
  if (schema.type === "boolean") return "boolean";
  if (schema.type === "null") return "null";
  return "unknown";
}

function renderComponents(schemas) {
  const lines = ["export type components = {", "  schemas: {"];
  for (const [name, schema] of Object.entries(schemas ?? {}).sort(([a], [b]) => a.localeCompare(b))) {
    lines.push(`    ${JSON.stringify(name)}: ${schemaType(schema)};`);
  }
  lines.push("  };", "};", "");
  return lines.join("\n");
}

function renderPaths(paths) {
  const lines = ["export type paths = {"];
  for (const [path, methods] of Object.entries(paths ?? {}).sort(([a], [b]) => a.localeCompare(b))) {
    lines.push(`  ${JSON.stringify(path)}: {`);
    for (const [method, operation] of Object.entries(methods).sort(([a], [b]) => a.localeCompare(b))) {
      const responses = operation.responses ?? {};
      const responseType = Object.values(responses).map((response) => {
        const content = response?.content?.["application/json"];
        return content?.schema ? schemaType(content.schema) : "unknown";
      }).join(" | ") || "unknown";
      lines.push(`    ${method}: { responses: { content: ${responseType} } };`);
    }
    lines.push("  };");
  }
  lines.push("};", "");
  return lines.join("\n");
}

// Named aliases keep the OpenAPI snapshot the single source of truth while
// preserving ergonomic imports for feature code.  Response models that also
// exist as request models are split by pydantic into `-Input`/`-Output` pairs;
// the frontend consumes the response shapes, so `-Output` wins.
const IDENTIFIER = /^[A-Za-z_$][A-Za-z0-9_$]*$/;
function renderAliases(schemas) {
  const byBase = new Map();
  for (const name of Object.keys(schemas ?? {})) {
    if (name === "HTTPValidationError" || name === "ValidationError") continue;
    if (name.endsWith("-Input")) continue;
    const base = name.replace(/-Output$/, "");
    if (!IDENTIFIER.test(base)) continue;
    if (name !== base && byBase.has(base)) continue;
    byBase.set(base, name);
  }
  const lines = [
    "// Named aliases over components[\"schemas\"] — import these instead of handwritten DTOs.",
    'export type Page<Item> = Omit<components["schemas"]["Page_Song_"], "items"> & { items: Item[] };',
  ];
  for (const [base, name] of [...byBase.entries()].sort(([a], [b]) => a.localeCompare(b))) {
    if (base === "Page_Song_") continue;
    lines.push(`export type ${base} = components["schemas"][${JSON.stringify(name)}];`);
  }
  lines.push("");
  return lines.join("\n");
}

const generatedBody = [
  header,
  "/* This is a structural type artifact; runtime requests live in client.ts. */",
  renderComponents(snapshot.components?.schemas),
  renderPaths(snapshot.paths),
  renderAliases(snapshot.components?.schemas),
].join("\n");
await writeFile(resolve(outDir, "src/api/generated.ts"), generatedBody, "utf8");
console.log(`generated ${operations.length} operations, ${Object.keys(snapshot.components?.schemas ?? {}).length} schemas and aliases`);