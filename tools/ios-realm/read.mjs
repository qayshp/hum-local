import { closeSync, copyFileSync, createReadStream, fsyncSync, linkSync, mkdtempSync,
         openSync, readSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { parseArgs } from "node:util";

const TABLE = "KLBrushing";
const PROFILE_TABLE = "KLProfile";
const PROFILE_IDS = ["key", "remoteObjectId"];
const PROFILE_NAMES = ["firstName", "lastName"];
// Accessor names observed in Colgate Connect 2.18.2, 2.19.0 and 2.20.0.
// A getter alone does not establish persistence, type, units or semantics.
const FIELDS = [
  "key", "createdByUserAt", "assignedDate", "endDate", "timestamp", "timeZoneOffset",
  "profileObjectId", "duration", "durationMs", "goalDuration", "toothbrushModel",
  "toothbrushSerial", "quality", "healthKitUUID", "kmlJson", "jsonData", "checkupData",
  "checkupAverage", "game",
];

const USAGE = `Usage: node read.mjs COPY.realm [--probe | --out NEW.jsonl | --profile-report NEW.json] [--row N] [--upgrade-copy]

With no output argument, list KLBrushing fields and count without reading row values.
With --probe, report whether the opened file has a KLBrushing table with known fields.
With --out, save only the known brushing fields to a new local file.
With --profile-report, save private profile fields and observed link evidence to a new local file.
Use --row with --out for one 1-based export row. It is not a persistent ID.
Use --upgrade-copy if needed to open an older format on a disposable copy.`;

function scalar(value, Realm) {
  if (value === null || typeof value === "string" || typeof value === "boolean") return value;
  if (typeof value === "number" && Number.isFinite(value) &&
      (!Number.isInteger(value) || Number.isSafeInteger(value))) return value;
  if (value instanceof Date && Number.isFinite(value.getTime())) return value.toISOString();
  if (bsonIdentifierType(value, Realm)) return value.toHexString();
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

function writePrivate(path, write) {
  const directory = mkdtempSync(join(dirname(path), ".hum-realm-"));
  try {
    const staged = join(directory, "output");
    const writer = openSync(staged, "wx", 0o600);
    let result;
    try {
      result = write(writer);
      fsyncSync(writer);
    } finally {
      closeSync(writer);
    }
    linkSync(staged, path);
    return result;
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

function exportRows(path, records, fields, row, Realm, schema) {
  const first = row === undefined ? 1 : row;
  const last = row === undefined ? records.length : row;
  if (row !== undefined && row > records.length) throw new Error(`Row ${row} is outside the table.`);
  return writePrivate(path, (writer) => {
    const unsupportedFields = new Set();
    for (let i = first; i <= last; i++) {
      const fieldsOut = {};
      let profileIdType;
      for (const field of fields) {
        const stored = records[i - 1][field];
        // Only the original string is an activity code. Never stringify a linked
        // object or use a sync flag to infer a missing activity.
        if (field === "game" && stored !== null && typeof stored !== "string") {
          unsupportedFields.add(field);
          continue;
        }
        if (field === "profileObjectId") {
          const { value, type } = identifier(stored, Realm);
          profileIdType = type;
          if (value === null && stored !== null) unsupportedFields.add(field);
          else fieldsOut[field] = value;
          continue;
        }
        const value = stored && field === "assignedDate" && schema.properties[field].objectType === "KLAssignableDate"
          ? assignedDay(stored) : scalar(stored, Realm);
        if (value === undefined) unsupportedFields.add(field);
        else fieldsOut[field] = value;
      }
      const output = { source: "iOS Realm", table: TABLE, row: i, fields: fieldsOut };
      if (profileIdType) output.profile_object_id_type = profileIdType;
      writeFileSync(writer, JSON.stringify(output) + "\n");
    }
    return { written: last - first + 1, unsupported_fields: [...unsupportedFields] };
  });
}

function bsonIdentifierType(value, Realm) {
  if (value instanceof Realm.BSON.ObjectId) return "objectId";
  if (value instanceof Realm.BSON.UUID) return "uuid";
  return undefined;
}

function identifier(value, Realm) {
  const type = bsonIdentifierType(value, Realm);
  if (type) return { value: value.toHexString(), type };
  if ((typeof value === "string" && value.trim()) || Number.isSafeInteger(value)) return { value };
  return { value: null };
}

function identifierKey(value, type) {
  return JSON.stringify([type ?? typeof value, value]);
}

function profileFields(profile, schema, Realm) {
  const fields = {};
  const fieldTypes = {};
  for (const name of PROFILE_IDS) {
    if (!Object.hasOwn(schema.properties, name)) continue;
    const { value, type } = identifier(profile[name], Realm);
    if (value !== null) fields[name] = value;
    if (type) fieldTypes[name] = type;
  }
  for (const name of PROFILE_NAMES) {
    if (Object.hasOwn(schema.properties, name) && typeof profile[name] === "string") fields[name] = profile[name];
  }
  return { fields, fieldTypes };
}

function linksTo(schema, table) {
  return Object.entries(schema.properties).filter(([, property]) =>
    property.objectType === table && ["object", "list", "set"].includes(property.type));
}

function profileReport(realm, records, brushingSchema, Realm, sourceHash) {
  const profileSchema = realm.schema.find((object) => object.name === PROFILE_TABLE);
  const hasProfileId = Object.hasOwn(brushingSchema.properties, "profileObjectId");
  const idOf = (brushing) => identifier(hasProfileId ? brushing.profileObjectId : null, Realm);
  const groups = new Map();
  for (const brushing of records) {
    const { value, type } = idOf(brushing);
    const key = identifierKey(value, type);
    if (!groups.has(key)) {
      const group = { profileObjectId: value, brushing_count: 0, candidates: [], links: [] };
      if (type) group.profile_object_id_type = type;
      groups.set(key, group);
    }
    groups.get(key).brushing_count++;
  }

  const profiles = [];
  if (profileSchema) {
    const fromBrushing = linksTo(brushingSchema, PROFILE_TABLE);
    const fromProfile = linksTo(profileSchema, TABLE);
    for (const profile of realm.objects(PROFILE_TABLE)) {
      const row = profiles.length + 1;
      const { fields, fieldTypes } = profileFields(profile, profileSchema, Realm);
      const published = { row, fields };
      if (Object.keys(fieldTypes).length) published.field_types = fieldTypes;
      profiles.push(published);
      for (const [key, group] of groups) {
        if (group.profileObjectId === null) continue;
        const matchingFields = PROFILE_IDS.filter((field) => Object.hasOwn(fields, field) &&
          identifierKey(fields[field], fieldTypes[field]) === key);
        if (matchingFields.length) group.candidates.push({ profile_row: row, fields: matchingFields });
      }

      const countLinks = (field, brushings) => {
        const distinct = new Set();
        const counts = new Map();
        for (const brushing of brushings) {
          // Realm's object key is unique within this table in the open copy. Keep it out of the report.
          const key = brushing._objectKey();
          if (distinct.has(key)) continue;
          distinct.add(key);
          const { value, type } = idOf(brushing);
          const idKey = identifierKey(value, type);
          counts.set(idKey, (counts.get(idKey) ?? 0) + 1);
        }
        for (const [id, count] of counts) {
          groups.get(id).links.push({ profile_row: row, field, brushing_count: count });
        }
      };
      for (const [name] of fromBrushing) {
        countLinks(`${TABLE}.${name}`, profile.linkingObjects(TABLE, name));
      }
      for (const [name, property] of fromProfile) {
        const links = profile[name];
        if (links) countLinks(`${PROFILE_TABLE}.${name}`, property.type === "object" ? [links] : links);
      }
    }
  }
  return {
    source: "iOS Realm profile evidence",
    source_sha256: sourceHash,
    profile_table_present: Boolean(profileSchema),
    profiles,
    brushing_profiles: [...groups.values()],
  };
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
    probe: { type: "boolean" },
    "upgrade-copy": { type: "boolean" },
    "profile-report": { type: "string" },
  } });
  if (values.help) {
    writeFileSync(1, USAGE + "\n");
    return;
  }
  if (positionals.length !== 1) throw new Error(USAGE);
  const path = resolve(positionals[0]);
  if (!statSync(path).isFile()) throw new Error("Supply one saved Realm file.");
  if (values.probe && [values.out, values["profile-report"], values.row].some((value) => value !== undefined)) {
    throw new Error("--probe cannot be combined with --out, --profile-report or --row.");
  }
  if (values.out !== undefined && values["profile-report"] !== undefined) {
    throw new Error("Use either --out or --profile-report in one invocation.");
  }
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
    if (!schema && !values.probe) throw new Error(`The Realm has no ${TABLE} table.`);
    const typeInfo = Object.fromEntries(Object.entries(schema?.properties ?? {})
      .map(([name, property]) => [name, property.type + (property.optional ? "?" : "")]));
    const fields = FIELDS.filter((name) => Object.hasOwn(typeInfo, name));
    const records = schema ? realm.objects(TABLE) : null;
    const summary = { table: TABLE, schema_version: realm.schemaVersion, count: records?.length ?? 0,
                      fields: typeInfo, exported_fields: fields, source_file_format: sourceFormat,
                      opened_file_format: directory ? fileFormat(input) : sourceFormat,
                      source_sha256: sourceHash };
    if (values.probe) {
      if (!schema) summary.probe_status = "no_brushing_table";
      else summary.probe_status = fields.length ? "brushing" : "no_brushing_fields";
    }
    if (values.out) {
      if (!fields.length) throw new Error(`No recognized brushing fields in ${TABLE}.`);
      Object.assign(summary, exportRows(resolve(values.out), records, fields, row, Realm, schema));
    }
    if (values["profile-report"]) {
      const evidence = profileReport(realm, records, schema, Realm, sourceHash);
      writePrivate(resolve(values["profile-report"]), (writer) => {
        writeFileSync(writer, JSON.stringify(evidence, null, 2) + "\n");
      });
      summary.profile_table_present = evidence.profile_table_present;
      summary.profile_rows = evidence.profiles.length;
      summary.profile_identifier_groups = evidence.brushing_profiles.length;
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
