// Runs the templates' Code nodes on sample data, with the same globals n8n provides.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { DateTime } = require("luxon");

function run(file, node, inputItems, refs = {}) {
  const wf = require(`../workflows/${file}.json`);
  const n = wf.nodes.find((x) => x.name === node);
  assert.ok(n, `${file} has no node "${node}"`);
  const $input = { all: () => inputItems, first: () => inputItems[0] };
  const $ = (name) => ({ first: () => refs[name][0], all: () => refs[name], item: refs[name][0] });
  const body = `return (() => {${n.parameters.jsCode}})()`;
  return new Function("$input", "$", "$now", "DateTime", body)($input, $, DateTime.now(), DateTime);
}

test("BODACC: one item per valid SIREN, with a since date", () => {
  const q = run("04-bodacc-watch", "One item per SIREN", [], {
    Settings: [{ json: { sirens: "552 100 554, 123, 542051180", lookback_days: 3 } }],
  });
  assert.equal(q.length, 2);
  assert.equal(q[0].json.siren, "552100554");
  assert.equal(q[0].json.since, DateTime.now().minus({ days: 3 }).toISODate());
});

test("BODACC: digest counts announcements", () => {
  const d = run("04-bodacc-watch", "Build digest", [
    { json: { results: [{ dateparution: "2026-12-09", commercant: "X", familleavis_lib: "Radiations", url_complete: "u" }] } },
    { json: { results: [] } },
  ]);
  assert.equal(d[0].json.count, 1);
  assert.equal(d[0].json.has_news, true);
});

test("BOAMP: query combines keywords and date", () => {
  const b = run("05-boamp-tender-watch", "Build query", [], {
    Settings: [{ json: { keywords: "IA, logiciel", lookback_days: 2 } }],
  });
  assert.match(b[0].json.where, /^\(search\(objet, "IA"\) or search\(objet, "logiciel"\)\) and dateparution >= date'\d{4}-\d\d-\d\d'$/);
});

test("BOAMP: drops expired tenders", () => {
  const o = run("05-boamp-tender-watch", "Open tenders only", [
    { json: { results: [{ idweb: "1", datelimitereponse: "2099-01-01T00:00:00Z" }, { idweb: "2", datelimitereponse: "2000-01-01T00:00:00Z" }, { idweb: "3" }] } },
  ]);
  assert.deepEqual(o[0].json.tenders.map((t) => t.idweb), ["1", "3"]);
});

test("BOAMP: renders only shortlisted tenders that exist", () => {
  const r = run(
    "05-boamp-tender-watch",
    "Render email",
    [{ json: { output: { shortlist: [{ idweb: "1", why: "fits" }, { idweb: "zz", why: "x" }] } } }],
    { "Open tenders only": [{ json: { tenders: [{ idweb: "1", objet: "O", nomacheteur: "B", url_avis: "u", datelimitereponse: "2099-01-01" }] } }] },
  );
  assert.equal(r[0].json.count, 1);
});

test("Lead enrichment: maps the best register match", () => {
  const m = run(
    "03-lead-enrichment-france",
    "Best match",
    [{ json: { results: [{ siren: "552100554", nom_complet: "N", tranche_effectif_salarie: "11", finances: { 2024: { ca: 5 } }, siege: { libelle_commune: "PARIS" } }] } }],
    { "Receive lead": [{ json: { body: { company: "N", email: "a@b.c" } } }] },
  );
  assert.equal(m[0].json.company.headcount, "10-19");
  assert.equal(m[0].json.company.revenue, 5);
  const none = run("03-lead-enrichment-france", "Best match", [{ json: { results: [] } }], { "Receive lead": [{ json: { body: {} } }] });
  assert.equal(none[0].json.company, null);
});

test("Invoices: keeps PDF attachments only", () => {
  const pdf = run("02-ai-invoice-extraction", "PDF attachments only", [
    { json: { subject: "s" }, binary: { attachment_0: { mimeType: "application/pdf", fileName: "a.pdf" }, attachment_1: { mimeType: "image/png", fileName: "b.png" } } },
  ]);
  assert.equal(pdf.length, 1);
  assert.ok(pdf[0].binary.data);
});

test("News digest: keeps the last 7 days", () => {
  const rs = run("06-weekly-news-digest", "Last 7 days", [
    { json: { title: "new", isoDate: new Date().toISOString() } },
    { json: { title: "old", isoDate: "2020-01-01" } },
  ]);
  assert.equal(rs[0].json.count, 1);
});

test("Meeting notes: renders actions with owner and date", () => {
  const mr = run("08-meeting-notes-to-actions", "Format notes", [
    { json: { output: { summary: "S", decisions: ["D"], actions: [{ what: "W", owner: "O", due: "x" }] } } },
  ]);
  assert.match(mr[0].json.html, /W \(O, x\)/);
});
