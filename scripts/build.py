"""Generates n8n workflow templates. Every template starts with a 'Settings' node so users edit one place."""

import json
import os
import uuid
from itertools import pairwise

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "workflows")
MODEL = {"__rl": True, "mode": "id", "value": "claude-sonnet-5-5"}

# One place for node versions: always the newest version n8n ships (scripts/validate.py fails otherwise).
NODE_VERSIONS = {
    "n8n-nodes-base.code": 2,
    "n8n-nodes-base.emailReadImap": 2.2,
    "n8n-nodes-base.emailSend": 2.1,
    "n8n-nodes-base.extractFromFile": 1.2,
    "n8n-nodes-base.httpRequest": 4.5,
    "n8n-nodes-base.if": 2.4,
    "n8n-nodes-base.respondToWebhook": 1.5,
    "n8n-nodes-base.rssFeedRead": 1.2,
    "n8n-nodes-base.scheduleTrigger": 1.4,
    "n8n-nodes-base.set": 3.5,
    "n8n-nodes-base.stickyNote": 1,
    "n8n-nodes-base.webhook": 2.2,
    "@n8n/n8n-nodes-langchain.chainLlm": 1.9,
    "@n8n/n8n-nodes-langchain.lmChatAnthropic": 1.6,
    "@n8n/n8n-nodes-langchain.outputParserStructured": 1.3,
}
# Filter (If node conditions) format version that goes with the If node version above.
IF_FILTER_VERSION = 4


class WF:
    def __init__(self, name, description):
        self.name, self.description, self.nodes, self.conn = name, description, [], {}
        self.x = 0

    def add(self, name, type_, params, creds=None, pos=None, extra=None):
        n = {
            "parameters": params,
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, self.name + name)),
            "name": name,
            "type": type_,
            "typeVersion": NODE_VERSIONS[type_],
            "position": pos or [self.x, 300],
        }
        if creds:
            n["credentials"] = creds
        if extra:
            n.update(extra)
        self.nodes.append(n)
        if not pos:
            self.x += 240
        return name

    def link(self, a, b, out=0, kind="main"):
        lst = self.conn.setdefault(a, {}).setdefault(kind, [])
        while len(lst) <= out:
            lst.append([])
        lst[out].append({"node": b, "type": kind, "index": 0})

    def chain(self, *names):
        for a, b in pairwise(names):
            self.link(a, b)

    def note(self, text, pos=(-40, 20), w=520, h=260):
        self.add("Read me", "n8n-nodes-base.stickyNote", {"content": text, "height": h, "width": w}, pos=list(pos))

    def llm(self, name, prompt, schema=None):
        """Basic LLM chain + Anthropic model sub-node (swap the model node for any other chat model).

        With a JSON Schema, a Structured Output Parser sub-node validates the answer and the
        chain outputs it as `$json.output`, so no custom parsing code is needed.
        """
        params = {"promptType": "define", "text": prompt}
        if schema:
            params["hasOutputParser"] = True
        self.add(name, "@n8n/n8n-nodes-langchain.chainLlm", params)
        model = f"{name} model"
        self.add(
            model,
            "@n8n/n8n-nodes-langchain.lmChatAnthropic",
            {"model": MODEL, "options": {"maxTokensToSample": 1500}},
            creds={"anthropicApi": {"id": "", "name": "Anthropic account"}},
            pos=[self.x - 240, 520],
        )
        self.link(model, name, kind="ai_languageModel")
        if schema:
            parser = f"{name} format"
            self.add(
                parser,
                "@n8n/n8n-nodes-langchain.outputParserStructured",
                {"schemaType": "manual", "inputSchema": json.dumps(schema, indent=2)},
                pos=[self.x - 40, 520],
            )
            self.link(parser, name, kind="ai_outputParser")
        return name

    def dump(self, slug):
        wf = {
            "name": self.name,
            "nodes": self.nodes,
            "connections": self.conn,
            "active": False,
            "settings": {"executionOrder": "v1"},
            "meta": {"templateCredsSetupCompleted": False},
            "tags": [],
            "pinData": {},
        }
        with open(os.path.join(OUT, slug + ".json"), "w") as f:
            json.dump(wf, f, indent=2, ensure_ascii=False)
        return slug


def settings(wf, fields):
    """A Set node holding every value a user must change."""
    assignments = [
        {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, wf.name + k)),
            "name": k,
            "value": v,
            "type": "number"
            if isinstance(v, (int, float)) and not isinstance(v, bool)
            else "boolean"
            if isinstance(v, bool)
            else "string",
        }
        for k, v in fields.items()
    ]
    return wf.add(
        "Settings",
        "n8n-nodes-base.set",
        {"assignments": {"assignments": assignments}, "includeOtherFields": True, "options": {}},
    )


def email(wf, name, subject, html, to="={{ $('Settings').first().json.alert_to }}"):
    return wf.add(
        name,
        "n8n-nodes-base.emailSend",
        {
            "fromEmail": "={{ $('Settings').first().json.alert_from }}",
            "toEmail": to,
            "subject": subject,
            "emailFormat": "html",
            "html": html,
            "options": {"appendAttribution": False},
        },
        creds={"smtp": {"id": "", "name": "SMTP account"}},
    )


def schedule(wf, cron):
    return wf.add(
        "Schedule",
        "n8n-nodes-base.scheduleTrigger",
        {"rule": {"interval": [{"field": "cronExpression", "expression": cron}]}},
    )


def code(wf, name, js):
    return wf.add(name, "n8n-nodes-base.code", {"jsCode": js})


def http_get(wf, name, url, query):
    return wf.add(
        name,
        "n8n-nodes-base.httpRequest",
        {
            "url": url,
            "sendQuery": True,
            "queryParameters": {"parameters": [{"name": k, "value": v} for k, v in query.items()]},
            "options": {"timeout": 20000},
        },
    )


def if_true(wf, name, left):
    return wf.add(
        name,
        "n8n-nodes-base.if",
        {
            "conditions": {
                "options": {
                    "caseSensitive": True,
                    "leftValue": "",
                    "typeValidation": "loose",
                    "version": IF_FILTER_VERSION,
                },
                "conditions": [
                    {
                        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, wf.name + name)),
                        "leftValue": left,
                        "rightValue": "",
                        "operator": {"type": "boolean", "operation": "true", "singleValue": True},
                    }
                ],
                "combinator": "and",
            },
            "options": {},
        },
    )


def webhook(wf, path):
    return wf.add(
        "Webhook",
        "n8n-nodes-base.webhook",
        {"httpMethod": "POST", "path": path, "responseMode": "responseNode", "options": {}},
        extra={"webhookId": str(uuid.uuid5(uuid.NAMESPACE_URL, wf.name + "hook"))},
    )


def respond(wf, body):
    return wf.add(
        "Respond", "n8n-nodes-base.respondToWebhook", {"respondWith": "json", "responseBody": body, "options": {}}
    )


def obj(**props):
    """JSON Schema object whose properties are all required. Values are JSON Schema fragments."""
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def text(description):
    return {"type": "string", "description": description}


def flag(description):
    return {"type": "boolean", "description": description}


def number(description):
    return {"type": "number", "description": description}


def items(of, description=""):
    return {"type": "array", "items": of, "description": description}


# ---------------------------------------------------------------- 1. Email triage
wf = WF("AI email triage (IMAP)", "")
wf.note(
    "## AI email triage\nReads new emails from any IMAP mailbox, asks the model for a category, urgency, one-line summary and a draft reply, then emails you an alert for urgent ones.\n\n**Setup:** IMAP, SMTP and Anthropic credentials; edit **Settings**. Swap the model node for any chat model.\n\nMade by SDK Enterprises · sdk.enterprises"
)
t = wf.add(
    "New email",
    "n8n-nodes-base.emailReadImap",
    {"mailbox": "INBOX", "postProcessAction": "nothing", "options": {}},
    creds={"imap": {"id": "", "name": "IMAP account"}},
)
s = settings(
    wf,
    {
        "alert_from": "n8n@example.com",
        "alert_to": "you@example.com",
        "categories": "sales lead, customer support, invoice or payment, partner, newsletter, spam, other",
        "language": "English",
    },
)
ai = wf.llm(
    "Classify email",
    "=Classify this email. Categories: {{ $('Settings').first().json.categories }}. Write the summary in {{ $('Settings').first().json.language }}.\n\nFrom: {{ $('New email').item.json.from }}\nSubject: {{ $('New email').item.json.subject }}\n\n{{ ($('New email').item.json.textPlain || $('New email').item.json.textHtml || '').slice(0, 6000) }}",
    obj(
        category=text("One of the categories given"),
        urgent=flag("Needs an answer today"),
        summary=text("One sentence"),
        reply_draft=text("Short, polite reply in the email's language; empty for spam or newsletters"),
    ),
)
i = if_true(wf, "Urgent?", "={{ $json.output.urgent }}")
e = email(
    wf,
    "Alert",
    "=Urgent {{ $json.output.category }}: {{ $('New email').item.json.subject }}",
    "=<p><b>From:</b> {{ $('New email').item.json.from }}<br><b>Summary:</b> {{ $json.output.summary }}</p><p><b>Draft reply:</b></p><pre style='white-space:pre-wrap'>{{ $json.output.reply_draft }}</pre>",
)
wf.chain(t, s, ai, i)
wf.link(i, e, 0)
wf.dump("01-ai-email-triage")

# ---------------------------------------------------------------- 2. Invoice extraction
wf = WF("AI invoice data extraction", "")
wf.note(
    "## AI invoice data extraction\nWatches a mailbox for PDF invoices, extracts the text, asks the model for supplier, number, dates, amounts and VAT, and emails a clean summary to accounting.\n\n**Setup:** IMAP, SMTP and Anthropic credentials; edit **Settings**. Replace the last node with Google Sheets, your accounting tool or a database if you prefer.\n\nMade by SDK Enterprises · sdk.enterprises"
)
t = wf.add(
    "New email",
    "n8n-nodes-base.emailReadImap",
    {"mailbox": "INBOX", "postProcessAction": "nothing", "downloadAttachments": True, "options": {}},
    creds={"imap": {"id": "", "name": "IMAP account"}},
)
s = settings(wf, {"alert_from": "n8n@example.com", "alert_to": "accounting@example.com", "currency_default": "EUR"})
c = code(
    wf,
    "PDF attachments only",
    r"""// Emit one item per PDF attachment, with the binary renamed to 'data'.
const out = [];
for (const item of $input.all()) {
  for (const [key, bin] of Object.entries(item.binary ?? {})) {
    if ((bin.mimeType || '').includes('pdf') || (bin.fileName || '').toLowerCase().endsWith('.pdf')) {
      out.push({ json: { subject: item.json.subject, from: item.json.from, file: bin.fileName }, binary: { data: bin } });
    }
  }
}
return out;""",
)
x = wf.add("Read PDF", "n8n-nodes-base.extractFromFile", {"operation": "pdf", "options": {}})
ai = wf.llm(
    "Extract fields",
    "=Extract invoice data from this text. Use empty strings or 0 when a value is missing; never guess. "
    "Default currency: {{ $('Settings').first().json.currency_default }}.\n\n{{ String($json.text || '').slice(0, 12000) }}",
    obj(
        is_invoice=flag("The document is an invoice"),
        supplier=text("Supplier name"),
        supplier_vat_id=text("Supplier VAT number, or empty"),
        invoice_number=text("Invoice number"),
        invoice_date=text("YYYY-MM-DD"),
        due_date=text("YYYY-MM-DD, or empty"),
        currency=text("ISO 4217 code"),
        total_excl_vat=number("Total excluding VAT"),
        vat=number("VAT amount"),
        total_incl_vat=number("Total including VAT"),
    ),
)
i = if_true(wf, "Is an invoice?", "={{ $json.output.is_invoice }}")
e = email(
    wf,
    "Send to accounting",
    "=Invoice {{ $json.output.invoice_number }} from {{ $json.output.supplier }}: {{ $json.output.total_incl_vat }} {{ $json.output.currency }}",
    "=<table><tr><td>Supplier</td><td>{{ $json.output.supplier }} ({{ $json.output.supplier_vat_id }})</td></tr><tr><td>Number</td><td>{{ $json.output.invoice_number }}</td></tr><tr><td>Date / due</td><td>{{ $json.output.invoice_date }} / {{ $json.output.due_date }}</td></tr><tr><td>Excl. VAT</td><td>{{ $json.output.total_excl_vat }}</td></tr><tr><td>VAT</td><td>{{ $json.output.vat }}</td></tr><tr><td>Total</td><td>{{ $json.output.total_incl_vat }} {{ $json.output.currency }}</td></tr><tr><td>File</td><td>{{ $('PDF attachments only').item.json.file }}</td></tr></table><p>Check the figures against the PDF before booking.</p>",
    to="={{ $('Settings').first().json.alert_to }}",
)
wf.chain(t, s, c, x, ai, i)
wf.link(i, e, 0)
wf.dump("02-ai-invoice-extraction")

# ---------------------------------------------------------------- 3. Lead enrichment (French register)
wf = WF("Lead enrichment with the French company register", "")
wf.note(
    "## Lead enrichment (France)\nReceives a lead from your website form (POST JSON with `company`, `email`, `message`), finds the company in the official French register (free, no key), and asks the model for a short lead brief. Returns the enriched lead and emails it to sales.\n\n**Setup:** SMTP and Anthropic credentials; edit **Settings**; point your form at the webhook URL.\n\nMade by SDK Enterprises · sdk.enterprises"
)
w = webhook(wf, "lead-enrichment")
s = settings(
    wf,
    {
        "alert_from": "n8n@example.com",
        "alert_to": "sales@example.com",
        "our_offer": "AI agents, automation and custom software",
    },
)
h = http_get(
    wf,
    "Find in register",
    "https://recherche-entreprises.api.gouv.fr/search",
    {"q": "={{ $('Webhook').item.json.body.company }}", "per_page": "3", "etat_administratif": "A"},
)
c = code(
    wf,
    "Best match",
    r"""// Keep the best register match and the fields sales cares about.
const BANDS = {NN:'not an employer','00':'0','01':'1-2','02':'3-5','03':'6-9','11':'10-19','12':'20-49','21':'50-99','22':'100-199','31':'200-249','32':'250-499','41':'500-999','42':'1000-1999','51':'2000-4999','52':'5000-9999','53':'10000+'};
const lead = $('Webhook').first().json.body ?? {};
const r = ($input.first().json.results ?? [])[0];
if (!r) return [{ json: { lead, company: null } }];
const years = Object.keys(r.finances ?? {}).sort();
const last = years.at(-1);
return [{ json: { lead, company: {
  siren: r.siren, name: r.nom_complet, naf: r.activite_principale, category: r.categorie_entreprise,
  headcount: BANDS[r.tranche_effectif_salarie] ?? r.tranche_effectif_salarie, created: r.date_creation,
  city: r.siege?.libelle_commune, revenue: last ? r.finances[last].ca : null, revenue_year: last ?? null,
  register_url: `https://annuaire-entreprises.data.gouv.fr/entreprise/${r.siren}`,
} } }];""",
)
ai = wf.llm(
    "Write lead brief",
    "=You help a sales team. Our offer: {{ $('Settings').first().json.our_offer }}.\nLead message: {{ $json.lead.message }}\nLead email: {{ $json.lead.email }}\nRegister data: {{ JSON.stringify($json.company) }}\n\nBase your answer only on the data above.",
    obj(
        fit={"type": "string", "enum": ["high", "medium", "low"], "description": "How well the lead fits our offer"},
        brief=text("3 sentences max: who they are, what they want, suggested next step"),
        questions=items({"type": "string"}, "Two questions to ask on the first call"),
    ),
)
e = email(
    wf,
    "Email sales",
    "=New lead ({{ $json.output.fit }} fit): {{ $('Best match').item.json.company?.name || $('Best match').item.json.lead.company }}",
    "=<p>{{ $json.output.brief }}</p><p><b>Questions to ask:</b> {{ $json.output.questions.join(' / ') }}</p><p>Register: <a href='{{ $('Best match').item.json.company?.register_url }}'>{{ $('Best match').item.json.company?.siren }}</a> · {{ $('Best match').item.json.company?.headcount }} staff · NAF {{ $('Best match').item.json.company?.naf }}</p><p>From: {{ $('Best match').item.json.lead.email }}</p>",
)
r = respond(wf, "={{ { ok: true, fit: $('Write lead brief').first().json.output.fit } }}")
wf.chain(w, s, h, c, ai, e, r)
wf.dump("03-lead-enrichment-france")

# ---------------------------------------------------------------- 4. BODACC watch
wf = WF("BODACC watch: legal events on your clients and suppliers", "")
wf.note(
    "## BODACC watch\nEvery weekday morning, checks the official BODACC for new announcements about the companies you list (clients, suppliers, prospects): insolvency proceedings, sales, changes, removals, accounts filed. Emails you a digest when something new appears.\n\n**Setup:** SMTP credential; put your SIRENs in **Settings** (comma separated). No API key needed.\n\nMade by SDK Enterprises · sdk.enterprises"
)
t = schedule(wf, "0 7 * * 1-5")
s = settings(
    wf,
    {
        "alert_from": "n8n@example.com",
        "alert_to": "you@example.com",
        "sirens": "552100554, 542051180",
        "lookback_days": 3,
    },
)
c = code(
    wf,
    "One item per SIREN",
    r"""const cfg = $('Settings').first().json;
const since = $now.minus({ days: Number(cfg.lookback_days || 3) }).toISODate();
return String(cfg.sirens).split(/[,;\n]+/).map(s => s.replace(/\D/g, '')).filter(s => s.length === 9)
  .map(siren => ({ json: { siren, since } }));""",
)
h = http_get(
    wf,
    "Read BODACC",
    "https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales/records",
    {
        "where": "=registre like \"{{ $json.siren }}\" and dateparution >= date'{{ $json.since }}'",
        "order_by": "dateparution desc",
        "limit": "20",
    },
)
c2 = code(
    wf,
    "Build digest",
    r"""const rows = [];
for (const item of $input.all()) {
  for (const r of item.json.results ?? []) {
    rows.push(`<tr><td>${r.dateparution}</td><td>${r.commercant ?? ''}</td><td>${r.familleavis_lib ?? ''}</td><td><a href="${r.url_complete}">notice</a></td></tr>`);
  }
}
return [{ json: { count: rows.length, has_news: rows.length > 0,
  html: `<table border="1" cellpadding="4"><tr><th>Date</th><th>Company</th><th>Type</th><th></th></tr>${rows.join('')}</table>` } }];""",
)
i = if_true(wf, "Anything new?", "={{ $json.has_news }}")
e = email(wf, "Send digest", "=BODACC: {{ $json.count }} new announcement(s) on your watch list", "={{ $json.html }}")
wf.chain(t, s, c, h, c2, i)
wf.link(i, e, 0)
wf.dump("04-bodacc-watch")

# ---------------------------------------------------------------- 5. BOAMP tender watch
wf = WF("Public tender watch (BOAMP) with AI shortlist", "")
wf.note(
    "## Public tender watch (France)\nEvery weekday, searches new BOAMP public tenders for your keywords, drops expired ones, asks the model to shortlist the best fits for your company, and emails the shortlist.\n\n**Setup:** SMTP and Anthropic credentials; edit keywords and your profile in **Settings**. No BOAMP key needed.\n\nMade by SDK Enterprises · sdk.enterprises"
)
t = schedule(wf, "0 8 * * 1-5")
s = settings(
    wf,
    {
        "alert_from": "n8n@example.com",
        "alert_to": "you@example.com",
        "keywords": "intelligence artificielle, logiciel, application, automatisation",
        "our_profile": "Small software and AI studio: custom software, AI agents, automation, cloud.",
        "lookback_days": 2,
    },
)
c = code(
    wf,
    "Build query",
    r"""const cfg = $('Settings').first().json;
const since = $now.minus({ days: Number(cfg.lookback_days || 2) }).toISODate();
const words = String(cfg.keywords).split(',').map(w => w.trim()).filter(Boolean);
const search = words.map(w => `search(objet, "${w.replace(/"/g, '')}")`).join(' or ');
return [{ json: { where: `(${search}) and dateparution >= date'${since}'` } }];""",
)
h = http_get(
    wf,
    "Search BOAMP",
    "https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records",
    {
        "where": "={{ $json.where }}",
        "order_by": "dateparution desc",
        "limit": "50",
        "select": "idweb,objet,nomacheteur,dateparution,datelimitereponse,type_marche,nature_libelle,url_avis,code_departement",
    },
)
c2 = code(
    wf,
    "Open tenders only",
    r"""const now = Date.now();
const open = ($input.first().json.results ?? []).filter(r => !r.datelimitereponse || Date.parse(r.datelimitereponse) > now);
return [{ json: { count: open.length, tenders: open } }];""",
)
i = if_true(wf, "Any tenders?", "={{ $json.count > 0 }}")
ai = wf.llm(
    "Shortlist",
    "=Company profile: {{ $('Settings').first().json.our_profile }}\nTenders (JSON): {{ JSON.stringify($json.tenders).slice(0, 15000) }}\n\nPick up to 5 tenders this company could realistically win. Return an empty list if none fit.",
    obj(shortlist=items(obj(idweb=text("Tender idweb, as given"), why=text("One sentence")), "Best fits, at most 5")),
)
p = code(
    wf,
    "Render email",
    r"""const picks = $input.first().json.output?.shortlist ?? [];
const byId = Object.fromEntries(($('Open tenders only').first().json.tenders ?? []).map(t => [t.idweb, t]));
const rows = picks.filter(p => byId[p.idweb]).map(p => { const t = byId[p.idweb];
  return `<li><a href="${t.url_avis}">${t.objet}</a><br>${t.nomacheteur} · deadline ${String(t.datelimitereponse || 'n/a').slice(0, 10)}<br><i>${p.why}</i></li>`; });
return [{ json: { count: rows.length, html: rows.length ? `<ol>${rows.join('')}</ol>` : '<p>No good fit today.</p>' } }];""",
)
e = email(wf, "Send shortlist", "=Tender shortlist: {{ $json.count }} match(es)", "={{ $json.html }}")
wf.chain(t, s, c, h, c2, i)
wf.link(i, ai, 0)
wf.chain(ai, p, e)
wf.dump("05-boamp-tender-watch")

# ---------------------------------------------------------------- 6. News digest
wf = WF("Weekly AI news digest from RSS feeds", "")
wf.note(
    "## Weekly news digest\nEvery Monday, reads your RSS feeds, keeps last week's articles, and asks the model for a short digest with the 5 items that matter for your business.\n\n**Setup:** SMTP and Anthropic credentials; list feeds and your focus in **Settings**.\n\nMade by SDK Enterprises · sdk.enterprises"
)
t = schedule(wf, "0 7 * * 1")
s = settings(
    wf,
    {
        "alert_from": "n8n@example.com",
        "alert_to": "you@example.com",
        "feeds": "https://www.cnil.fr/fr/rss.xml, https://www.anthropic.com/news/rss.xml",
        "focus": "AI regulation and tools for small businesses",
        "language": "English",
    },
)
c = code(
    wf,
    "One item per feed",
    r"""return String($('Settings').first().json.feeds).split(',').map(u => u.trim()).filter(Boolean).map(url => ({ json: { url } }));""",
)
r = wf.add("Read feed", "n8n-nodes-base.rssFeedRead", {"url": "={{ $json.url }}", "options": {"ignoreSSL": False}})
c2 = code(
    wf,
    "Last 7 days",
    r"""const week = Date.now() - 7 * 864e5;
const items = $input.all().map(i => i.json).filter(a => Date.parse(a.isoDate || a.pubDate || 0) >= week)
  .map(a => ({ title: a.title, link: a.link, snippet: String(a.contentSnippet || '').slice(0, 300) }));
return [{ json: { count: items.length, items } }];""",
)
ai = wf.llm(
    "Write digest",
    "=Focus: {{ $('Settings').first().json.focus }}. Write in {{ $('Settings').first().json.language }}.\nArticles (JSON): {{ JSON.stringify($json.items).slice(0, 15000) }}\n\nPick the 5 most useful articles for this focus. For each: a one-sentence takeaway and the link. Output simple HTML (<ul><li>), nothing else. Use only the articles given.",
)
e = email(wf, "Send digest", "=Weekly digest: {{ $('Settings').first().json.focus }}", "={{ $json.text }}")
wf.chain(t, s, c, r, c2, ai, e)
wf.dump("06-weekly-news-digest")

# ---------------------------------------------------------------- 7. Support reply drafts
wf = WF("AI support reply drafts from a web form", "")
wf.note(
    "## Support reply drafts\nYour support form posts JSON (`name`, `email`, `message`) to the webhook. The model answers from YOUR FAQ only, flags what it can't answer, and emails the draft to your team to review and send. Nothing is sent to the customer automatically.\n\n**Setup:** SMTP and Anthropic credentials; paste your FAQ in **Settings**.\n\nMade by SDK Enterprises · sdk.enterprises"
)
w = webhook(wf, "support-draft")
s = settings(
    wf,
    {
        "alert_from": "n8n@example.com",
        "alert_to": "support@example.com",
        "faq": "Q: What are your opening hours? A: Monday to Friday, 9:00 to 18:00.\nQ: How do I get an invoice copy? A: From your account, page Billing.",
    },
)
ai = wf.llm(
    "Draft reply",
    "=Our FAQ:\n{{ $('Settings').first().json.faq }}\n\nCustomer {{ $('Webhook').item.json.body.name }} wrote:\n{{ $('Webhook').item.json.body.message }}\n\nUse only facts from the FAQ.",
    obj(
        answerable=flag("True only if the FAQ covers the question"),
        reply=text("Friendly reply in the customer's language"),
        missing=text("What a person must add or check, or empty"),
    ),
)
e = email(
    wf,
    "Email draft to team",
    "=Draft reply for {{ $('Webhook').item.json.body.email }}{{ $json.output.answerable ? '' : ' (needs a human)' }}",
    "=<p><b>Customer:</b> {{ $('Webhook').item.json.body.name }} &lt;{{ $('Webhook').item.json.body.email }}&gt;</p><blockquote>{{ $('Webhook').item.json.body.message }}</blockquote><p><b>Draft:</b></p><pre style='white-space:pre-wrap'>{{ $json.output.reply }}</pre><p><b>To check:</b> {{ $json.output.missing }}</p>",
)
r = respond(wf, "={{ { ok: true } }}")
wf.chain(w, s, ai, e, r)
wf.dump("07-support-reply-drafts")

# ---------------------------------------------------------------- 8. Meeting notes
wf = WF("Meeting transcript to summary and action items", "")
wf.note(
    "## Meeting notes to actions\nPOST a transcript (`title`, `transcript`, `attendees`) to the webhook, from your recorder or by hand. The model returns a summary, decisions and action items with owners and dates, emailed to the attendees' list you set.\n\n**Setup:** SMTP and Anthropic credentials; edit **Settings**.\n\nMade by SDK Enterprises · sdk.enterprises"
)
w = webhook(wf, "meeting-notes")
s = settings(wf, {"alert_from": "n8n@example.com", "alert_to": "team@example.com", "language": "English"})
ai = wf.llm(
    "Summarise meeting",
    "=Meeting: {{ $('Webhook').item.json.body.title }}\nAttendees: {{ $('Webhook').item.json.body.attendees }}\nTranscript:\n{{ String($('Webhook').item.json.body.transcript || '').slice(0, 30000) }}\n\nWrite in {{ $('Settings').first().json.language }}. Only include what was actually said.",
    obj(
        summary=text("5 sentences max"),
        decisions=items({"type": "string"}),
        actions=items(
            obj(
                what=text("The action"),
                owner=text("Who does it, or 'unassigned'"),
                due=text("When, or 'no date'"),
            )
        ),
    ),
)
p = code(
    wf,
    "Render",
    r"""const d = $input.first().json.output ?? {};
const li = a => (a ?? []).map(x => `<li>${typeof x === 'string' ? x : `${x.what} (${x.owner}, ${x.due})`}</li>`).join('');
return [{ json: { ...d, html: `<p>${d.summary ?? ''}</p><h3>Decisions</h3><ul>${li(d.decisions)}</ul><h3>Actions</h3><ul>${li(d.actions)}</ul>` } }];""",
)
e = email(wf, "Email notes", "=Notes: {{ $('Webhook').first().json.body.title }}", "={{ $json.html }}")
r = respond(wf, "={{ { ok: true, actions: $('Render').first().json.actions } }}")
wf.chain(w, s, ai, p, e, r)
wf.dump("08-meeting-notes-to-actions")
print("built", len(os.listdir(OUT)))
