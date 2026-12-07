import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const schema = JSON.parse(
  readFileSync(new URL("../../../packages/api-client/openapi.json", import.meta.url), "utf8"),
);
const generated = readFileSync(
  new URL("../../../packages/api-client/src/generated/schema.ts", import.meta.url),
  "utf8",
);

const KEY_SCHEMAS = [
  "AgentRunRequest",
  "AgentRunResponse",
  "TaskCreate",
  "TaskResponse",
  "TaskListItem",
  "CreateTaskAndScheduleResponse",
  "AgendaItemResponse",
];

test("OpenAPI 快照包含关键 schema 与 agent 路径", () => {
  assert.match(schema.openapi, /^3\.1\./);
  for (const name of KEY_SCHEMAS) {
    assert.ok(name in schema.components.schemas, `missing schema: ${name}`);
  }
  assert.ok("/api/v1/agent/run" in schema.paths);
});

test("生成类型覆盖关键 schema", () => {
  for (const name of KEY_SCHEMAS) {
    assert.ok(generated.includes(`${name}: {`), `generated.ts missing ${name}`);
  }
});

test("会话接口及旧 agent 接口都在契约中", () => {
  const paths = [
    ["/api/v1/conversations", "post"],
    ["/api/v1/conversations", "get"],
    ["/api/v1/conversations/{conversation_id}/messages", "get"],
    ["/api/v1/conversations/{conversation_id}/runs", "post"],
    ["/api/v1/agent/run", "post"],
  ];
  for (const [path, method] of paths) {
    assert.ok(schema.paths[path]?.[method], `missing operation: ${method} ${path}`);
    assert.ok(generated.includes(`"${path}"`), `missing generated path: ${path}`);
  }
  const run = schema.paths["/api/v1/conversations/{conversation_id}/runs"].post;
  for (const code of ["200", "401", "403", "404", "409", "422", "503"]) {
    assert.ok(run.responses[code], `missing response: ${code}`);
  }
  assert.equal(schema.components.schemas.ConversationRunRequest.additionalProperties, false);
});

test("204 响应不带响应体", () => {
  for (const item of Object.values(schema.paths)) {
    for (const operation of Object.values(item ?? {})) {
      const response = operation?.responses?.["204"];
      if (response !== undefined) {
        assert.ok(!("content" in response));
      }
    }
  }
});
