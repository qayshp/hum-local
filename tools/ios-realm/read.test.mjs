import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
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
        assignedDate: "KLAssignableDate?", game: "string?", isRemoteBrushing: "bool",
        profileObjectId: "objectId", kmlJson: "string?", jsonData: "data?", extra: "string" },
    }, { name: "KLAssignableDate", properties: { year: "int", month: "int", day: "int", extra: "string" },
    }, { name: "KLAccount", properties: { email: "string" } }] });
    database.write(() => {
      for (let i = 0; i < 2; i++) database.create("KLBrushing", {
        key: "test-" + i, createdByUserAt: new Date(date), durationMs: 124010,
        game: i ? "co+" : null, isRemoteBrushing: true,
        assignedDate: { year: 2028, month: 2, day: i ? 29 : 30, extra: "excluded date property" },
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
  for (const sentinel of [data, profile, date, "KLAccount", "excluded brushing property", "co+"]) {
    assert.ok(!inspection.stdout.includes(sentinel));
  }
  assert.deepEqual(readdirSync(directory), initialEntries);
  const probe = run("--probe");
  assert.equal(probe.status, 0, probe.stderr);
  assert.deepEqual(JSON.parse(probe.stdout), { ...report, probe_status: "brushing" });

  const output = join(directory, "output.jsonl");
  const extraction = run("--row", "2", "--out", output);
  assert.equal(extraction.status, 0, extraction.stderr);
  const exported = readFileSync(output, "utf8");
  assert.deepEqual(JSON.parse(exported), { source: "iOS Realm", table: "KLBrushing", row: 2, profile_object_id_type: "objectId",
    fields: { key: "test-1", createdByUserAt: date, assignedDate: "2028-02-29", durationMs: 124010, profileObjectId: profile,
      kmlJson: data, jsonData: { encoding: "base64", data: Buffer.from(data).toString("base64") }, game: "co+" } });
  const invalidDate = join(directory, "invalid-date.jsonl");
  const invalidResult = run("--row", "1", "--out", invalidDate);
  assert.equal(invalidResult.status, 0, invalidResult.stderr);
  assert.deepEqual(JSON.parse(invalidResult.stdout).unsupported_fields, ["assignedDate"]);
  const fields = JSON.parse(readFileSync(invalidDate, "utf8")).fields;
  assert.equal(fields.assignedDate, undefined);
  assert.equal(fields.game, null);
  assert.ok(!Object.hasOwn(fields, "isRemoteBrushing"));
  assert.equal(run("--out", output).status, 1);
  assert.equal(readFileSync(output, "utf8"), exported);
  assert.equal(run("--row", "3", "--out", join(directory, "missing.jsonl")).status, 1);

  const upgraded = run("--upgrade-copy");
  assert.equal(upgraded.status, 0, upgraded.stderr);
  assert.deepEqual(JSON.parse(upgraded.stdout), report);
  assert.deepEqual(readFileSync(path), before);
  assert.deepEqual(readdirSync(directory), [...initialEntries, "invalid-date.jsonl", "output.jsonl"].sort());
});

test("probe distinguishes empty, absent and unrecognized brushing schemas from input errors", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "hum-local-realm-probe-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const options = { cwd: dirname(tool), encoding: "utf8", timeout: 10000 };
  const run = (path, ...args) => spawnSync(process.execPath, [tool, path, ...args], options);
  const create = `
    const Realm = require("realm");
    const [path, name, field, withRow] = process.argv.slice(1);
    const realm = new Realm({ path, schema: [{ name, properties: { [field]: "string" } }] });
    if (withRow === "yes") realm.write(() => realm.create(name, { [field]: "fictional private value" }));
    realm.close();
    process.exit(0);
  `;
  for (const [table, field, withRow, status] of [
    ["KLBrushing", "key", "no", "brushing"],
    ["ExampleUnrelatedTable", "example", "yes", "no_brushing_table"],
    ["KLBrushing", "example", "yes", "no_brushing_fields"],
  ]) {
    const path = join(directory, status + ".realm");
    const fixture = spawnSync(process.execPath, ["--input-type=commonjs", "-e", create, path, table, field, withRow], options);
    assert.equal(fixture.status, 0, fixture.stderr);
    const original = readFileSync(path);
    const result = run(path, "--probe", "--upgrade-copy");
    assert.equal(result.status, 0, result.stderr);
    const report = JSON.parse(result.stdout);
    assert.equal(report.probe_status, status);
    assert.equal(report.table, "KLBrushing");
    assert.equal(report.count, status === "no_brushing_fields" ? 1 : 0);
    assert.deepEqual(report.exported_fields, status === "brushing" ? ["key"] : []);
    assert.deepEqual(report.fields, table === "KLBrushing" ? { [field]: "string" } : {});
    assert.equal(report.source_sha256, createHash("sha256").update(original).digest("hex"));
    assert.ok(!result.stdout.includes("fictional private value"));
    assert.deepEqual(readFileSync(path), original);
    if (status === "no_brushing_table") {
      assert.match(run(path).stderr, /no KLBrushing table/);
    }
  }

  const bad = join(directory, "unreadable.realm");
  writeFileSync(bad, "invalid synthetic file");
  for (const flags of [[], ["--upgrade-copy"]]) {
    const failure = run(bad, "--probe", ...flags);
    assert.equal(failure.status, 1);
    assert.equal(failure.stdout, "");
    assert.match(failure.stderr, /Realm header/);
  }
  const path = join(directory, "brushing.realm");
  for (const flags of [["--row", "1"], ["--out", join(directory, "out")],
                       ["--profile-report", join(directory, "profiles")]]) {
    const failure = run(path, "--probe", ...flags);
    assert.equal(failure.status, 1);
    assert.equal(failure.stdout, "");
    assert.match(failure.stderr, /--probe cannot be combined/);
  }
});
