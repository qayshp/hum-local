import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const tool = fileURLToPath(new URL("./read.mjs", import.meta.url));

function createFixture(path, data, profile, date) {
  const script = `
    const Realm = require("realm");
    const [path, data, profile, date] = process.argv.slice(1);
    const database = new Realm({ path, schema: [{
      name: "KLBrushing", properties: { key: "string", createdByUserAt: "date", durationMs: "int",
        profileObjectId: "objectId", kmlJson: "string?", jsonData: "data?", extra: "string" },
    }, { name: "KLAccount", properties: { email: "string" } }] });
    database.write(() => {
      for (let i = 0; i < 2; i++) database.create("KLBrushing", {
        key: "test-" + i, createdByUserAt: new Date(date), durationMs: 124010,
        profileObjectId: new Realm.BSON.ObjectId(profile), kmlJson: i ? data : null,
        jsonData: new TextEncoder().encode(data), extra: "excluded brushing property",
      });
      database.create("KLAccount", { email: "exclude-this@example.invalid" });
    });
    database.close();
    process.exit(0);
  `;
  const result = spawnSync(process.execPath, ["--input-type=commonjs", "-e", script, path, data, profile, date],
                           { cwd: dirname(tool), encoding: "utf8", timeout: 10000 });
  assert.equal(result.status, 0, result.stderr || result.error?.message);
}

test("reads a real Realm and saves only brushing fields without modifying the input", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "hum-local-realm-test-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const path = join(directory, "brushings.realm");
  const data = JSON.stringify({ version: 1, UpLeMolOcc: { expected_time: 50, passes: [] } });
  const profile = "512409bb3f84512b0022ee99";
  const date = "2026-11-09T08:12:04.000Z";
  createFixture(path, data, profile, date);
  const before = readFileSync(path);
  const initialEntries = readdirSync(directory);
  const run = (...args) => spawnSync(process.execPath, [tool, path, ...args], { encoding: "utf8", timeout: 10000 });

  const inspection = run();
  assert.equal(inspection.status, 0, inspection.stderr);
  const report = JSON.parse(inspection.stdout);
  assert.equal(report.count, 2);
  assert.equal(report.source_file_format, 24);
  assert.equal(report.fields.createdByUserAt, "date");
  assert.equal(report.fields.kmlJson, "string?");
  for (const sentinel of [data, profile, date, "KLAccount", "excluded brushing property"]) {
    assert.ok(!inspection.stdout.includes(sentinel));
  }
  assert.deepEqual(readdirSync(directory), initialEntries);

  const output = join(directory, "output.jsonl");
  const extraction = run("--row", "2", "--out", output);
  assert.equal(extraction.status, 0, extraction.stderr);
  const exported = readFileSync(output, "utf8");
  assert.deepEqual(JSON.parse(exported), { source: "iOS Realm", table: "KLBrushing", row: 2,
    fields: { key: "test-1", createdByUserAt: date, durationMs: 124010, profileObjectId: profile,
      kmlJson: data, jsonData: { encoding: "base64", data: Buffer.from(data).toString("base64") } } });
  assert.equal(run("--out", output).status, 1);
  assert.equal(readFileSync(output, "utf8"), exported);
  assert.equal(run("--row", "3", "--out", join(directory, "missing.jsonl")).status, 1);

  const upgraded = run("--upgrade-copy");
  assert.equal(upgraded.status, 0, upgraded.stderr);
  assert.deepEqual(JSON.parse(upgraded.stdout), report);
  assert.deepEqual(readFileSync(path), before);
  assert.deepEqual(readdirSync(directory), [...initialEntries, "output.jsonl"].sort());
});
