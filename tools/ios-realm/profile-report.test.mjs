import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const tool = fileURLToPath(new URL("./read.mjs", import.meta.url));
const profiles = [
  { key: "42", remoteObjectId: 17, firstName: "Example Rowan", lastName: "Fictional Lark" },
  { key: "fictional-slate-key", remoteObjectId: 42, firstName: "Example Fern", lastName: "Fictional Slate" },
  { key: "42", remoteObjectId: 18, firstName: "Example Ash", lastName: "Fictional Finch" },
];
const privateNote = "fictional unrelated account note";

function runFixture(path, script, ...args) {
  const create = spawnSync(process.execPath, ["--input-type=commonjs", "-e", script, path, ...args],
    { cwd: dirname(tool), encoding: "utf8", timeout: 10000 });
  assert.equal(create.status, 0, create.stderr || create.error?.message);
}

function createFixture(path) {
  const script = `
    const Realm = require("realm");
    const [path, profilesJson, note] = process.argv.slice(1);
    const database = new Realm({ path, schema: [{
      name: "KLProfile", properties: { key: "string", remoteObjectId: "int", firstName: "string",
        lastName: "string", allBrushings: "KLBrushing[]", privateNote: "string" },
    }, {
      name: "KLBrushing", properties: { profileObjectId: "mixed", profile: "KLProfile?" },
    }] });
    database.write(() => {
      const [first, second, third] = JSON.parse(profilesJson).map((profile) =>
        database.create("KLProfile", { ...profile, privateNote: note }));
      const textId = database.create("KLBrushing", { profileObjectId: "42", profile: second });
      const anotherTextId = database.create("KLBrushing", { profileObjectId: "42", profile: null });
      const numericId = database.create("KLBrushing", { profileObjectId: 42, profile: second });
      database.create("KLBrushing", { profileObjectId: null, profile: third });
      first.allBrushings.push(textId, anotherTextId, textId);
      third.allBrushings.push(numericId);
    });
    database.close();
    process.exit(0);
  `;
  runFixture(path, script, JSON.stringify(profiles), privateNote);
}

test("keeps exact profile fields, typed candidates and persisted links in the private report", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "hum-local-realm-profiles-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const path = join(directory, "synthetic.realm");
  const output = join(directory, "profile-evidence.json");
  createFixture(path);
  const original = readFileSync(path);
  const run = (...args) => spawnSync(process.execPath, [tool, path, ...args], { encoding: "utf8", timeout: 10000 });

  const inspection = run();
  const extraction = run("--profile-report", output);
  const sentinels = [privateNote, ...profiles.flatMap(({ key, firstName, lastName }) => [key, firstName, lastName])];
  for (const result of [inspection, extraction]) {
    assert.equal(result.status, 0, result.stderr || result.error?.message);
    for (const sentinel of sentinels.filter((value) => value !== "42")) {
      assert.ok(!result.stdout.includes(sentinel));
    }
    assert.ok(!result.stdout.includes('"42"'));
  }

  const saved = readFileSync(output, "utf8");
  const report = JSON.parse(saved);
  assert.equal(report.source, "iOS Realm profile evidence");
  assert.equal(report.source_sha256, createHash("sha256").update(original).digest("hex"));
  assert.equal(report.profile_table_present, true);
  assert.deepEqual(report.profiles, profiles.map((fields, index) => ({ row: index + 1, fields })));
  assert.equal(report.brushing_profiles.length, 3);

  const identities = new Map(report.brushing_profiles.map((entry) => [entry.profileObjectId, entry]));
  assert.deepEqual(identities.get("42").candidates, [
    { profile_row: 1, fields: ["key"] },
    { profile_row: 3, fields: ["key"] },
  ]);
  assert.equal(identities.get("42").brushing_count, 2);
  assert.deepEqual([...identities.get("42").links].sort((a, b) => a.profile_row - b.profile_row), [
    { profile_row: 1, field: "KLProfile.allBrushings", brushing_count: 2 },
    { profile_row: 2, field: "KLBrushing.profile", brushing_count: 1 },
  ]);

  assert.deepEqual(identities.get(42).candidates, [{ profile_row: 2, fields: ["remoteObjectId"] }]);
  assert.equal(identities.get(42).brushing_count, 1);
  assert.deepEqual([...identities.get(42).links].sort((a, b) => a.profile_row - b.profile_row), [
    { profile_row: 2, field: "KLBrushing.profile", brushing_count: 1 },
    { profile_row: 3, field: "KLProfile.allBrushings", brushing_count: 1 },
  ]);
  assert.deepEqual(identities.get(null), {
    profileObjectId: null,
    brushing_count: 1,
    candidates: [],
    links: [{ profile_row: 3, field: "KLBrushing.profile", brushing_count: 1 }],
  });

  assert.equal(run("--profile-report", output).status, 1);
  assert.match(run("--out", output, "--profile-report", output).stderr, /Use either --out or --profile-report/);
  assert.equal(readFileSync(output, "utf8"), saved);
  assert.deepEqual(readFileSync(path), original);
});

test("keeps BSON identifiers separate from text with the same encoded value", (t) => {
  const directory = mkdtempSync(join(tmpdir(), "hum-local-realm-profile-types-"));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  const path = join(directory, "synthetic.realm");
  const objectId = "512409bb3f84512b0022ee99";
  const uuid = "cd8af119-65af-4b44-9863-12bcf9f6d2cb";
  const date = "2026-11-09T08:12:04.000Z";
  runFixture(path, `
    const Realm = require("realm");
    const [path, objectId, uuid, date] = process.argv.slice(1);
    const database = new Realm({ path, schema: [{
      name: "KLProfile", properties: { key: "mixed", remoteObjectId: "mixed", allBrushings: "KLBrushing[]" },
    }, {
      name: "KLBrushing", properties: { profileObjectId: "mixed", profile: "KLProfile?" },
    }] });
    database.write(() => {
      for (const id of [objectId, new Realm.BSON.ObjectId(objectId), uuid, new Realm.BSON.UUID(uuid), 77,
                        date, new Date(date)]) {
        const profile = database.create("KLProfile", { key: id, remoteObjectId: id });
        const brushing = database.create("KLBrushing", { profileObjectId: id, profile });
        profile.allBrushings.push(brushing);
      }
    });
    database.close();
    process.exit(0);
  `, objectId, uuid, date);

  const rowsFile = join(directory, "brushings.jsonl");
  const reportFile = join(directory, "profile-evidence.json");
  for (const args of [["--out", rowsFile], ["--profile-report", reportFile]]) {
    const read = spawnSync(process.execPath, [tool, path, ...args], { encoding: "utf8", timeout: 10000 });
    assert.equal(read.status, 0, read.stderr || read.error?.message);
    assert.ok(!read.stdout.includes(objectId));
    assert.ok(!read.stdout.includes(uuid));
  }

  const rows = readFileSync(rowsFile, "utf8").trimEnd().split("\n").map((line) => JSON.parse(line));
  const report = JSON.parse(readFileSync(reportFile, "utf8"));
  const ids = [[objectId], [objectId, "objectId"], [uuid], [uuid, "uuid"], [77], [date], [null]];
  assert.deepEqual(rows, ids.map(([profileObjectId, type], index) => ({
    source: "iOS Realm", table: "KLBrushing", row: index + 1,
    fields: profileObjectId === null ? {} : { profileObjectId },
    ...(type ? { profile_object_id_type: type } : {}),
  })));
  assert.deepEqual(report.profiles, ids.map(([value, type], index) => ({
    row: index + 1,
    fields: value === null ? {} : { key: value, remoteObjectId: value },
    ...(type ? { field_types: { key: type, remoteObjectId: type } } : {}),
  })));
  assert.deepEqual(report.brushing_profiles, ids.map(([profileObjectId, type], index) => ({
    profileObjectId,
    ...(type ? { profile_object_id_type: type } : {}),
    brushing_count: 1,
    candidates: profileObjectId === null ? [] : [{ profile_row: index + 1, fields: ["key", "remoteObjectId"] }],
    links: ["KLBrushing.profile", "KLProfile.allBrushings"].map((field) => ({
      profile_row: index + 1, field, brushing_count: 1,
    })),
  })));
});
