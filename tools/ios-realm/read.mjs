import { closeSync, copyFileSync, createReadStream, fsyncSync, linkSync, mkdtempSync,
         openSync, readSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { parseArgs } from "node:util";

const TABLE = "KLBrushing";
// Accessor names observed in Colgate Connect 2.18.2, 2.19.0 and 2.20.0.
// A getter alone does not establish persistence, type, units or semantics.
const FIELDS = [
  "key", "createdByUserAt", "assignedDate", "endDate", "timestamp", "timeZoneOffset",
  "profileObjectId", "duration", "durationMs", "goalDuration", "toothbrushModel",
  "toothbrushSerial", "quality", "healthKitUUID", "kmlJson", "jsonData", "checkupData",
  "checkupAverage",
];

const USAGE = `Usage: node read.mjs COPY.realm [--out NEW.jsonl] [--row N] [--upgrade-copy]

With no output argument, list KLBrushing fields and count without reading row values.
With --out, save only the known brushing fields to a new local file.
Use --row with --out for one 1-based export row. It is not a persistent ID.
Use --upgrade-copy if needed to open an older format on a disposable copy.`;

function scalar(value, Realm) {
  if (value === null || typeof value === "string" || typeof value === "boolean") return value;
  if (typeof value === "number" && Number.isFinite(value) &&
      (!Number.isInteger(value) || Number.isSafeInteger(value))) return value;
  if (value instanceof Date && Number.isFinite(value.getTime())) return value.toISOString();
  if (value instanceof Realm.BSON.ObjectId) return value.toHexString();
  if (value instanceof Realm.BSON.UUID) return value.toHexString();
  if (value instanceof ArrayBuffer) return { encoding: "base64", data: Buffer.from(value).toString("base64") };
  return undefined;
}

function assignedDay(value) {
  const { year, month, day } = value;
  if (![year, month, day].every(Number.isInteger) || year < 1 || year > 9999 ||
      month < 1 || month > 12 || day < 1 || day > 31) return undefined;
  const text = [String(year).padStart(4, "0"), String(month).padStart(2, "0"), String(day).padStart(2, "0")].join("-");
  const date = new Date(`${text}T00:00:00Z`);
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === text ? text : undefined;
}

function exportRows(path, records, fields, row, Realm, schema) {
  const first = row === undefined ? 1 : row;
  const last = row === undefined ? records.length : row;
  if (row !== undefined && row > records.length) throw new Error(`Row ${row} is outside the table.`);
  const directory = mkdtempSync(join(dirname(path), ".hum-realm-"));
  try {
    const staged = join(directory, "brushings.jsonl");
    const unsupportedFields = new Set();
    const writer = openSync(staged, "wx", 0o600);
    try {
      for (let i = first; i <= last; i++) {
        const fieldsOut = {};
        for (const field of fields) {
          const stored = records[i - 1][field];
          const value = stored && field === "assignedDate" && schema.properties[field].objectType === "KLAssignableDate"
            ? assignedDay(stored) : scalar(stored, Realm);
          if (value === undefined) unsupportedFields.add(field);
          else fieldsOut[field] = value;
        }
        writeFileSync(writer, JSON.stringify({ source: "iOS Realm", table: TABLE, row: i, fields: fieldsOut }) + "\n");
      }
      fsyncSync(writer);
    } finally {
      closeSync(writer);
    }
    linkSync(staged, path);
    return { written: last - first + 1, unsupported_fields: [...unsupportedFields] };
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

async function fingerprint(path) {
  const hash = createHash("sha256");
  for await (const chunk of createReadStream(path)) hash.update(chunk);
  return hash.digest("hex");
}

function fileFormat(path) {
  const header = Buffer.alloc(24);
  const reader = openSync(path, "r");
  try {
    if (readSync(reader, header, 0, header.length, 0) !== header.length ||
        header.toString("ascii", 16, 20) !== "T-DB") {
      throw new Error("The input has no readable Realm header.");
    }
    // Realm Core uses the selector bit to choose the committed top record.
    return header[20 + (header[23] & 1)];
  } finally {
    closeSync(reader);
  }
}

async function main() {
  const { values, positionals } = parseArgs({ allowPositionals: true, options: {
    help: { type: "boolean", short: "h" }, out: { type: "string" }, row: { type: "string" },
    "upgrade-copy": { type: "boolean" },
  } });
  if (values.help) {
    writeFileSync(1, USAGE + "\n");
    return;
  }
  if (positionals.length !== 1) throw new Error(USAGE);
  const path = resolve(positionals[0]);
  if (!statSync(path).isFile()) throw new Error("Supply one saved Realm file.");
  const row = values.row === undefined ? undefined : Number(values.row);
  if (row !== undefined && (!values.out || !/^[1-9][0-9]*$/.test(values.row) || !Number.isSafeInteger(row))) {
    throw new Error("--row requires --out and a positive integer.");
  }

  const sourceFormat = fileFormat(path);
  const { default: Realm } = await import("realm");
  const sourceHash = await fingerprint(path);
  const directory = values["upgrade-copy"] ? mkdtempSync(join(tmpdir(), "hum-realm-")) : undefined;
  let realm;
  try {
    let input = path;
    if (directory) {
      input = join(directory, "copy.realm");
      copyFileSync(path, input);
      // Allow an upgrade only on the temporary copy, then reopen it immutable.
      new Realm({ path: input }).close();
    }
    realm = new Realm({ path: input, readOnly: true, disableFormatUpgrade: true });
    const schema = realm.schema.find((object) => object.name === TABLE);
    if (!schema) throw new Error(`The Realm has no ${TABLE} table.`);
    const typeInfo = Object.fromEntries(Object.entries(schema.properties)
      .map(([name, property]) => [name, property.type + (property.optional ? "?" : "")]));
    const fields = FIELDS.filter((name) => Object.hasOwn(typeInfo, name));
    const records = realm.objects(TABLE);
    const summary = { table: TABLE, schema_version: realm.schemaVersion, count: records.length,
                      fields: typeInfo, exported_fields: fields, source_file_format: sourceFormat,
                      opened_file_format: directory ? fileFormat(input) : sourceFormat,
                      source_sha256: sourceHash };
    if (values.out) {
      if (!fields.length) throw new Error(`No recognized brushing fields in ${TABLE}.`);
      Object.assign(summary, exportRows(resolve(values.out), records, fields, row, Realm, schema));
    }
    writeFileSync(1, JSON.stringify(summary, null, 2) + "\n");
  } finally {
    realm?.close();
    if (directory) rmSync(directory, { recursive: true, force: true });
  }
}

try {
  await main();
} catch (error) {
  writeFileSync(2, `Could not read iPhone brushing history. ${error.message}\n`);
  process.exit(1);
}
// Some Realm runtimes retain a native event-loop handle after close(). All output above is synchronous.
process.exit(0);
