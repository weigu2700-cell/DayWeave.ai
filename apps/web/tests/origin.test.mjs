import assert from "node:assert/strict";
import test from "node:test";
import { checkWriteOrigin } from "../src/lib/api/server/origin.ts";

test("accepts the configured origin, including canonical default ports", () => {
  assert.equal(checkWriteOrigin("https://planner.example", "https://planner.example:443/"), null);
  assert.equal(checkWriteOrigin("http://localhost:3000", "http://localhost:3000"), null);
});

test("rejects missing, opaque, different or non-serialized origins", () => {
  for (const origin of [null, "null", "http://planner.example", "https://planner.example:444", "https://www.planner.example",
    "https://planner.example/path", "https://planner.example, https://other.example"]) {
    assert.equal(checkWriteOrigin(origin, "https://planner.example"), 403);
  }
});

test("fails closed on missing or malformed server configuration", () => {
  for (const configured of [undefined, "null", "file:///", "https://user@planner.example", "https://planner.example/path"]) {
    assert.equal(checkWriteOrigin("null", configured), 500);
  }
});
