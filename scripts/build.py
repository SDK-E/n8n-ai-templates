"""Generates n8n workflow templates. Every template starts with a 'Settings' node so users edit one place."""

import json
import os
import uuid
from itertools import pairwise

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "workflows")
# Extra horizontal room after an LLM chain node, which n8n draws wider than other nodes.
LLM_EXTRA_WIDTH = 80
BUILT = "Built for n8n 3.5 and n8n 2.50."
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
        self.sections = []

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

    def overview(self, title, how, setup, customize=""):
        """The yellow overview note in the top-left corner (n8n sticky note guidelines: 100-300 words)."""
        text = f"## {title}\n\n### How it works\n{how}\n\n### Setup\n{setup}\n"
        if customize:
            text += f"\n### Customization\n{customize}\n"
        text += "\nMade by SDK Enterprises · sdk.enterprises"
        lines = sum(1 + len(line) // 80 for line in text.splitlines())
        self.add(
            "Overview",
            "n8n-nodes-base.stickyNote",
            {"content": text, "height": max(320, 20 * lines + 60), "width": 480, "color": 1},
            pos=[-560, 0],
        )

    def section(self, heading, body, *names):
        """A white note behind a group of nodes; placed when the workflow is written (dump)."""
        self.sections.append((heading, body, names))

    def _place_sections(self):
        pos = {n["name"]: n["position"] for n in self.nodes}
        for heading, body, names in self.sections:
            members = [m for m in pos if m in names or any(m.startswith(n + " ") for n in names)]
            xs = [pos[m][0] for m in members]
            has_sub = any(pos[m][1] > 300 for m in members)
            self.add(
                f"Section: {heading}",
                "n8n-nodes-base.stickyNote",
                {
                    "content": f"## {heading}\n{body}",
                    "height": 520 if has_sub else 300,
                    "width": max(xs) - min(xs) + 180,
                    "color": 7,
                },
                pos=[min(xs) - 40, 140],
            )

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
        self.x += LLM_EXTRA_WIDTH  # chain nodes are drawn wider than other nodes
        return name

    def dump(self, slug):
        self._place_sections()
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


def schedule(wf, cron, name):
    return wf.add(
        name,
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


def webhook(wf, path, name):
    return wf.add(
        name,
        "n8n-nodes-base.webhook",
        {"httpMethod": "POST", "path": path, "responseMode": "responseNode", "options": {}},
        extra={"webhookId": str(uuid.uuid5(uuid.NAMESPACE_URL, wf.name + "hook"))},
    )


def respond(wf, body, name):
    return wf.add(name, "n8n-nodes-base.respondToWebhook", {"respondWith": "json", "responseBody": body, "options": {}})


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
wf.overview(
    "AI email triage",
    "Checks an IMAP mailbox for new emails. For each one, the model returns a category from your list, an urgency flag, a one-line summary and a short reply draft. A structured output parser checks the answer against a JSON schema, so later nodes always get the same fields. Urgent emails trigger an alert email to you with the summary and the draft; nothing is sent to the original sender. Useful for founders and small teams who share one inbox and need to spot what can't wait.",
    "1. Add IMAP credentials to **New email** and SMTP credentials to **Email urgent alert**.\n2. Add an Anthropic credential to the model node, or swap it for any chat model.\n3. In **Settings**, set the alert sender and recipient, your categories and the summary language.\n4. Activate the workflow.",
    "Route non-urgent emails to a sheet or your CRM from the false branch of **Urgent?**. Limits: emails longer than 6,000 characters are cut before classification, and attachments are ignored. "
    + BUILT,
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
    "Email urgent alert",
    "=Urgent {{ $json.output.category }}: {{ $('New email').item.json.subject }}",
    "=<p><b>From:</b> {{ $('New email').item.json.from }}<br><b>Summary:</b> {{ $json.output.summary }}</p><p><b>Draft reply:</b></p><pre style='white-space:pre-wrap'>{{ $json.output.reply_draft }}</pre>",
)
wf.chain(t, s, ai, i)
wf.link(i, e, 0)
wf.section("Read new email", "Picks up each new email and loads your settings.", "New email", "Settings")
wf.section(
    "Classify and alert",
    "The model labels the email. Urgent ones reach you with a reply draft.",
    "Classify email",
    "Urgent?",
    "Email urgent alert",
)
wf.dump("01-ai-email-triage")

# ---------------------------------------------------------------- 2. Invoice extraction
wf = WF("AI invoice data extraction", "")
wf.overview(
    "AI invoice data extraction",
    "Watches a mailbox for emails with PDF attachments. Each PDF is turned into text, and the model extracts the supplier, VAT number, invoice number, dates, currency and amounts. A structured output parser enforces the format, and the model is told to leave a field empty rather than guess. Documents that are not invoices stop at **Is an invoice?**; real invoices are emailed to accounting as a clean summary. Helps small businesses stop retyping supplier invoices.",
    "1. Add IMAP credentials to **New email** and SMTP credentials to **Send to accounting**.\n2. Add an Anthropic credential to the model node, or use another chat model.\n3. In **Settings**, set the sender, the accounting address and your default currency.\n4. Activate the workflow.",
    "Replace **Send to accounting** with Google Sheets, a database or your accounting tool. Limits: scanned PDFs without a text layer give no text, so nothing is extracted from them. Check amounts before booking them. "
    + BUILT,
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
wf.section("Collect invoices", "Picks up new emails and loads your settings.", "New email", "Settings")
wf.section("Read the PDFs", "Keeps PDF attachments only and extracts their text.", "PDF attachments only", "Read PDF")
wf.section(
    "Extract and send",
    "The model fills in the invoice fields. Other documents are dropped.",
    "Extract fields",
    "Is an invoice?",
    "Send to accounting",
)
wf.dump("02-ai-invoice-extraction")

# ---------------------------------------------------------------- 3. Lead enrichment (French register)
wf = WF("Lead enrichment with the French company register", "")
wf.overview(
    "Lead enrichment with the French company register",
    "Your website form posts a lead as JSON (`company`, `email`, `message`) to the webhook. The workflow searches the official French company register (recherche-entreprises.api.gouv.fr, free, no key) and keeps the best match: SIREN, legal name, activity code, size band, city and latest revenue. The model then writes a short brief for sales, rates the fit against your offer and suggests questions for the first call. Sales receive the brief by email, and the form gets a JSON answer with the fit. Useful for French B2B teams who want context before calling back.",
    "1. Add SMTP credentials to **Email sales** and an Anthropic credential to the model node.\n2. In **Settings**, set the sender, the sales address and a one-line description of your offer.\n3. Activate the workflow and point your form at the production URL of **Receive lead**.",
    "Add a CRM node after **Write lead brief** to create the contact. Limits: only companies registered in France are found. Without a match, the brief relies on the lead's own message. "
    + BUILT,
)
w = webhook(wf, "lead-enrichment", "Receive lead")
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
    {"q": "={{ $('Receive lead').item.json.body.company }}", "per_page": "3", "etat_administratif": "A"},
)
c = code(
    wf,
    "Best match",
    r"""// Keep the best register match and the fields sales cares about.
const BANDS = {NN:'not an employer','00':'0','01':'1-2','02':'3-5','03':'6-9','11':'10-19','12':'20-49','21':'50-99','22':'100-199','31':'200-249','32':'250-499','41':'500-999','42':'1000-1999','51':'2000-4999','52':'5000-9999','53':'10000+'};
const lead = $('Receive lead').first().json.body ?? {};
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
r = respond(wf, "={{ { ok: true, fit: $('Write lead brief').first().json.output.fit } }}", "Return enriched lead")
wf.chain(w, s, h, c, ai, e, r)
wf.section("Receive the lead", "Takes the form submission and loads your settings.", "Receive lead", "Settings")
wf.section(
    "Look up the company", "Searches the French register and keeps the best match.", "Find in register", "Best match"
)
wf.section(
    "Brief sales",
    "The model writes the brief. Sales get it by email and the form gets an answer.",
    "Write lead brief",
    "Email sales",
    "Return enriched lead",
)
wf.dump("03-lead-enrichment-france")

# ---------------------------------------------------------------- 4. BODACC watch
wf = WF("BODACC watch: legal events on your clients and suppliers", "")
wf.overview(
    "BODACC watch for your clients and suppliers",
    "Every weekday at 7:00, reads the official BODACC open data (free, no key) for each SIREN on your list: clients, suppliers or prospects. It keeps announcements published in the last few days, such as insolvency proceedings, sales, changes, removals and filed accounts. When anything new appears, you get one digest email with a link to each announcement. When nothing changed, no email is sent. Useful for finance and sales teams who want early warning about a partner's legal events.",
    "1. Add SMTP credentials to **Send digest**.\n2. In **Settings**, list your SIRENs separated by commas, then set the sender, the recipient and how many days back to look.\n3. Activate the workflow.",
    "Change the timing in **Every weekday at 7:00**. Limits: invalid SIRENs are skipped, BODACC publishes announcements a few days after the event, and a lookback longer than the schedule gap can repeat an alert. "
    + BUILT,
)
t = schedule(wf, "0 7 * * 1-5", "Every weekday at 7:00")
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
wf.section(
    "Start and settings", "Runs each weekday morning and loads your watch list.", "Every weekday at 7:00", "Settings"
)
wf.section("Read BODACC", "One query per SIREN on the official open data.", "One item per SIREN", "Read BODACC")
wf.section(
    "Send the digest",
    "Builds one email and sends it only when there is news.",
    "Build digest",
    "Anything new?",
    "Send digest",
)
wf.dump("04-bodacc-watch")

# ---------------------------------------------------------------- 5. BOAMP tender watch
wf = WF("Public tender watch (BOAMP) with AI shortlist", "")
wf.overview(
    "Public tender watch (BOAMP) with an AI shortlist",
    "Every weekday at 8:00, searches the BOAMP open data (French public tenders, free, no key) for notices whose subject matches your keywords and that were published in the last few days. Notices whose answer deadline has passed are dropped. The model then shortlists the tenders that fit your company profile and explains each choice in one line. You receive one email with the shortlist and links to the full notices. Useful for small suppliers who can't read the BOAMP every day.",
    "1. Add SMTP credentials to **Send shortlist** and an Anthropic credential to the model node.\n2. In **Settings**, set your keywords (comma separated), a short company profile, the lookback in days, the sender and the recipient.\n3. Activate the workflow.",
    "Add EU tenders (TED) with a second HTTP Request node. Limits: keywords are matched against the notice subject only, so always read the full notice before bidding. "
    + BUILT,
)
t = schedule(wf, "0 8 * * 1-5", "Every weekday at 8:00")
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
wf.section(
    "Start and settings", "Runs each weekday morning and loads your keywords.", "Every weekday at 8:00", "Settings"
)
wf.section(
    "Search BOAMP",
    "Builds the query, searches and keeps open tenders.",
    "Build query",
    "Search BOAMP",
    "Open tenders only",
)
wf.section(
    "Shortlist and send",
    "The model picks the best fits, sent to you in one email.",
    "Any tenders?",
    "Shortlist",
    "Render email",
    "Send shortlist",
)
wf.dump("05-boamp-tender-watch")

# ---------------------------------------------------------------- 6. News digest
wf = WF("Weekly AI news digest from RSS feeds", "")
wf.overview(
    "Weekly AI news digest from RSS feeds",
    "Every Monday at 7:00, reads each RSS feed in your list, keeps the articles from the last seven days and sends their titles and snippets to the model. The model writes a short digest in your language with the five items that matter most for your focus, each with a link and a line on why it matters. You get the digest by email. Useful for owners and teams who want to follow a topic, such as AI regulation, without reading every feed.",
    "1. Add SMTP credentials to **Send digest** and an Anthropic credential to the model node.\n2. In **Settings**, list your feed URLs (comma separated), your focus, the digest language, the sender and the recipient.\n3. Activate the workflow.",
    "Change the day in **Every Monday at 7:00**, or post the digest to Slack or Teams instead of email. Limits: articles without a publication date are skipped, and a feed that fails to load stops the run. "
    + BUILT,
)
t = schedule(wf, "0 7 * * 1", "Every Monday at 7:00")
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
wf.section("Start and settings", "Runs every Monday morning and loads your feeds.", "Every Monday at 7:00", "Settings")
wf.section(
    "Collect articles",
    "Reads every feed and keeps last week's articles.",
    "One item per feed",
    "Read feed",
    "Last 7 days",
)
wf.section("Write and send", "The model writes the digest, which goes out by email.", "Write digest", "Send digest")
wf.dump("06-weekly-news-digest")

# ---------------------------------------------------------------- 7. Support reply drafts
wf = WF("AI support reply drafts from a web form", "")
wf.overview(
    "AI support reply drafts from a web form",
    "Your support form posts JSON (`name`, `email`, `message`) to the webhook. The model answers using only the FAQ you paste in **Settings** and lists anything it could not answer. Your team receives the customer's message and the draft by email, flagged when a human is needed. Nothing is sent to the customer automatically, so a person always reviews the answer. Useful for small teams who answer the same questions every day.",
    "1. Add SMTP credentials to **Email draft to team** and an Anthropic credential to the model node.\n2. In **Settings**, paste your FAQ and set the sender and the team address.\n3. Activate the workflow and point your form at the production URL of **Receive support request**.",
    "Send the draft to your helpdesk or Slack instead of email. Limits: answers are only as good as your FAQ, and the form receives a simple acknowledgement, not the answer. "
    + BUILT,
)
w = webhook(wf, "support-draft", "Receive support request")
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
    "=Our FAQ:\n{{ $('Settings').first().json.faq }}\n\nCustomer {{ $('Receive support request').item.json.body.name }} wrote:\n{{ $('Receive support request').item.json.body.message }}\n\nUse only facts from the FAQ.",
    obj(
        answerable=flag("True only if the FAQ covers the question"),
        reply=text("Friendly reply in the customer's language"),
        missing=text("What a person must add or check, or empty"),
    ),
)
e = email(
    wf,
    "Email draft to team",
    "=Draft reply for {{ $('Receive support request').item.json.body.email }}{{ $json.output.answerable ? '' : ' (needs a human)' }}",
    "=<p><b>Customer:</b> {{ $('Receive support request').item.json.body.name }} &lt;{{ $('Receive support request').item.json.body.email }}&gt;</p><blockquote>{{ $('Receive support request').item.json.body.message }}</blockquote><p><b>Draft:</b></p><pre style='white-space:pre-wrap'>{{ $json.output.reply }}</pre><p><b>To check:</b> {{ $json.output.missing }}</p>",
)
r = respond(wf, "={{ { ok: true } }}", "Confirm receipt")
wf.chain(w, s, ai, e, r)
wf.section(
    "Receive the request", "Takes the form submission and loads your FAQ.", "Receive support request", "Settings"
)
wf.section(
    "Draft and hand over",
    "The model drafts from your FAQ, then your team reviews it.",
    "Draft reply",
    "Email draft to team",
    "Confirm receipt",
)
wf.dump("07-support-reply-drafts")

# ---------------------------------------------------------------- 8. Meeting notes
wf = WF("Meeting transcript to summary and action items", "")
wf.overview(
    "Meeting transcript to summary and action items",
    "POST a meeting transcript as JSON (`title`, `transcript`, `attendees`) to the webhook, from your recording tool or by hand. The model returns a short summary, the decisions taken and the action items with an owner and a due date, using only what was said. The notes are formatted as an email and sent to the address you set, and the caller gets the action items back as JSON. Useful for teams who lose decisions between meetings.",
    "1. Add SMTP credentials to **Email notes** and an Anthropic credential to the model node.\n2. In **Settings**, set the sender, the recipient list and the notes language.\n3. Activate the workflow and send transcripts to the production URL of **Receive transcript**.",
    "Create tasks in your project tool from the action items. Limits: transcripts longer than 30,000 characters are cut, and an action shows 'unassigned' or 'no date' when nobody said who or when. "
    + BUILT,
)
w = webhook(wf, "meeting-notes", "Receive transcript")
s = settings(wf, {"alert_from": "n8n@example.com", "alert_to": "team@example.com", "language": "English"})
ai = wf.llm(
    "Summarise meeting",
    "=Meeting: {{ $('Receive transcript').item.json.body.title }}\nAttendees: {{ $('Receive transcript').item.json.body.attendees }}\nTranscript:\n{{ String($('Receive transcript').item.json.body.transcript || '').slice(0, 30000) }}\n\nWrite in {{ $('Settings').first().json.language }}. Only include what was actually said.",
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
    "Format notes",
    r"""const d = $input.first().json.output ?? {};
const li = a => (a ?? []).map(x => `<li>${typeof x === 'string' ? x : `${x.what} (${x.owner}, ${x.due})`}</li>`).join('');
return [{ json: { ...d, html: `<p>${d.summary ?? ''}</p><h3>Decisions</h3><ul>${li(d.decisions)}</ul><h3>Actions</h3><ul>${li(d.actions)}</ul>` } }];""",
)
e = email(wf, "Email notes", "=Notes: {{ $('Receive transcript').first().json.body.title }}", "={{ $json.html }}")
r = respond(wf, "={{ { ok: true, actions: $('Format notes').first().json.actions } }}", "Return action items")
wf.chain(w, s, ai, p, e, r)
wf.section("Receive the transcript", "Takes the transcript and loads your settings.", "Receive transcript", "Settings")
wf.section(
    "Summarise and share",
    "The model extracts decisions and actions. Notes go out by email.",
    "Summarise meeting",
    "Format notes",
    "Email notes",
    "Return action items",
)
wf.dump("08-meeting-notes-to-actions")
print("built", len(os.listdir(OUT)))
