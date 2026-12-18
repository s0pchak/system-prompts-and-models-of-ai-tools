---
name: docuseal
description: Create, send, track and download e-signature contracts through the DocuSeal cloud API (Pro plan). Use when the user wants to draft a contract or agreement for signature, turn a PDF/DOCX into a signable template, send a document to someone to sign, check which contracts are pending/signed/declined, resend or archive a request, or download signed copies.
---

# DocuSeal contracts

Drive DocuSeal (hosted, Pro plan) via its REST API using `scripts/ds.sh`, which
adds the auth header and base URL. Always call it by its path relative to this
skill, e.g. `bash .claude/skills/docuseal/scripts/ds.sh GET /templates`
(or `~/.claude/skills/docuseal/scripts/ds.sh` if installed globally).

## Setup (one time, by the user)
- Local: `DOCUSEAL_API_KEY` exported in the user's shell (DocuSeal console → API).
- Claude Code cloud: the key is saved as a network secret for `api.docuseal.com`
  (header `X-Auth-Token`); the proxy injects it, so no variable is needed.
- `DOCUSEAL_API_URL` only if the account is on the EU server: `https://api.docuseal.eu`.
- Never print, echo, log or write the key into any file. If it is missing,
  tell the user to set it; do not ask them to paste it into chat.

## Ground rules
- **Sending is irreversible and costs money** ($0.20 per document signed via API).
  Before any `POST /submissions*` that emails people, show the user a summary
  (document, each signer's role/name/email, signing order, pre-filled values,
  email subject) and get an explicit "yes". For dry runs use `"send_email": false`.
- **Notifications are always on.** Every send uses `"send_email": true` (top
  level and never overridden per submitter), so each signer is emailed when it
  is their turn and all parties get the signed copy on completion. Only turn
  emails off if the user explicitly asks, or for a dry run they approved.
- **BCC on completion:** if `DOCUSEAL_BCC_COMPLETED` is set (a non-secret
  environment variable on the cloud environment), `ds.sh` adds it as
  `bcc_completed` to every real `POST /submissions*` send, so that address gets
  the signed PDF. If it's missing in a session, ask the user rather than guess.
- Signing order: default `"order": "preserved"`, with `submitters` listed in
  the order the user wants them to sign (first signer first).
- Write request bodies to a temp JSON file (or pipe via `-`), never inline huge base64.
- IDs: templates and submissions have integer `id`s. Look them up; don't guess.

## Workflows

### 1. Find templates / inspect fields and roles
```bash
ds.sh GET "/templates?q=NDA&limit=10"         # search by name
ds.sh GET /templates/123                      # fields[], submitters[] (roles), documents
```
Use the template's `submitters[].name` values as `role` when sending, and its
`fields[].name` values as keys in `values`.

### 2. Create a template from a DOCX or PDF
Fields come from text tags written into the document itself:
`{{Field Name;role=Client;type=signature}}`. Common types: `text` (default),
`signature`, `initials`, `date`, `number`, `checkbox`, `select`, `phone`,
`image`, `stamp`. DOCX also supports `[[variable]]` placeholders filled per send
via `variables`. Tags are removed from the rendered document.

Tag pitfalls (learned the hard way):
- **Role names must have no spaces** (`role=RhodeLabs`, not `role=Rhode Labs`).
  DocuSeal drops spaces wherever a tag wraps onto a new line, silently creating
  an extra signer role. Keep tags short so they fit on one line.
- **Existing contracts with blank lines** (`By: ______`): copy the DOCX and
  replace each underscore run with a tag by editing `word/document.xml`
  directly (python-docx misses text inside content controls). Never modify the
  user's original file.
- Blanks that the *sender* decides (fees, prices, dates) must not be left for the
  signer: assign them to the sender's own role and pre-fill them on that submitter with
  `fields: [{"name": ..., "default_value": ..., "readonly": true}]`. Ask the user
  for any such value; never guess a commercial term.
- **Inline fields (a number mid-sentence, like a fee %):** a box's width and the
  gap it leaves in the text both come from the tag's length, so a normal-size tag
  leaves a huge hole. Put the tag in its own run at tiny type
  (`<w:sz w:val="1"/>`), raised with `<w:position w:val="12"/>`, no spacer, and
  size the box explicitly:
  `{{Referral Fee;role=RhodeLabs;width=16;height=12;font_size=10}}`.
  Then measure the template PDF (box vs. the next word's x/y, using pymupdf)
  and screenshot a dry-run before calling it done.
- **Blank last page:** Word always adds an empty paragraph after a final table.
  If the table ends near the bottom margin, that paragraph becomes a blank page.
  Check the page count of the template PDF. To fix it, make that paragraph 1pt
  (`<w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/>` and
  `<w:sz w:val="2"/>`) and re-upload.
- Date fields default to DD/MM/YYYY. For US contracts, add
  `preferences.format: "MM/DD/YYYY"` to each date field in the send body.
- After uploading, verify the response: role list = intended signers only, and
  every field has the right name, type and role. If wrong, fix, re-upload, and
  archive the bad template (`DELETE /templates/{id}`).

When drafting a contract for the user, generate a DOCX (python-docx or the docx
skill) containing these tags — e.g. a signature block per party:
```
Client: {{Client Name;role=Client}}   Signature: {{Client Sig;role=Client;type=signature}}   Date: {{Client Date;role=Client;type=date}}
Company: {{Company Signer;role=Company}} Signature: {{Company Sig;role=Company;type=signature}}
```

Upload (file may be base64 or a public download URL):
```bash
python3 - "Consulting Agreement" path/to/contract.docx > /tmp/ds_tpl.json <<'EOF'
import sys, json, base64, os
name, f = sys.argv[1], sys.argv[2]
print(json.dumps({"name": name, "documents": [{
  "name": os.path.basename(f),
  "file": base64.b64encode(open(f, "rb").read()).decode()}]}))
EOF
ds.sh POST /templates/docx /tmp/ds_tpl.json   # or /templates/pdf for a PDF
```
Optional body keys: `folder_name`, `external_id`, `documents[].dynamic`.
Without tags you can pass `documents[].fields[]` with `areas` (`x,y,w,h,page`),
but tags are far easier. Confirm the response has non-empty `fields`.

### 2b. House workflow: dynamic master, fee as a [[variable]] (printed text)
- **Never put deal terms in fill-in fields.** A fee field owned by the sender's
  role shows as an **empty box** to a counterparty who signs first unless it was
  pre-filled at send time, and web-app sends often aren't. Terms must be
  printed document text.
- The master is a **dynamic** DOCX template (`documents[].dynamic: true`) where
  the fee reads `[[referral_fee]]% of ...`. Its `variables_schema` must list
  `referral_fee`, and it must have **no** fee field.
- To send to a counterparty: clone the master
  (`POST /templates/{master}/clone`, name `<Agreement> – <Counterparty>`), then
  `POST /submissions` with `"variables": {"referral_fee": "20"}` (number only;
  the `%` is in the text). The fee is printed into the document.
- **A send without the variable is NOT blocked.** The page then shows the raw
  `[[referral_fee]]%`. Always pass it, and check the submission's document text
  (`GET /submissions/{id}/documents`) before telling the user it went out.
- Teammates sending from the DocuSeal web app: copy the master, edit the
  document text in the template editor to replace `[[referral_fee]]` with the
  number, then send.
- New versions may arrive as a Google Docs link: export it as DOCX with the
  Google Drive connector (`download_file_content`, exportMimeType
  `application/vnd.openxmlformats-officedocument.wordprocessingml.document`).
  The tagger works on Google Docs exports. Diff the text against the previous
  version and report the changes before building.
- Building a new master version: run
  `scripts/tag_referral_agreement.py <clean.docx> tmp.docx 999`, replace the
  printed `999%` with `[[referral_fee]]%`, upload with `dynamic: true`, then
  verify the variables schema, field count and page count.
- Test with `send_email: false` and placeholder emails, screenshot on a phone
  (Playwright `devices['iPhone 13']`), then send.

### 2c. Updating a master to a new version of the contract
1. Cancel (archive) any pending submissions that used the old wording, if the
   user asks. Check `opened_at`/`completed_at` first and report them.
2. Diff the new DOCX text against the previous version and tell the user what
   changed.
3. Re-tag it. For the Rhode Labs Referral Agreement, run
   `python3 scripts/tag_referral_agreement.py <clean.docx> <tagged.docx>`.
   It applies every tag, sizes the fee box, and shrinks the paragraphs after the
   final table. Upload it as `[Template] <name>` and check the page count, the
   fee box against the "%", and the roles and fields.
4. Archive the old master and every per-counterparty copy made from it, and
   re-clone fresh copies for any deals that are still in progress.

### 2c-bis. Contracts with an addendum or several signature sections
- `scripts/tag_two_column_signatures.py <in.docx> <out.docx>` tags a contract
  whose signature tables are two columns (Rhode Labs left, counterparty right),
  repeated for the agreement and an addendum, plus a company-name blank
  (`_{30} ("Company")`) and an addendum name line (`_{60}`). Tags with the
  **same name and role become one field shown in several places**, so the
  signer types the name and signs once and it appears in every section
  (DocuSeal shows "Appears on: Page X, Page Y"). Adapt the label/role order to
  the document; it asserts if any blank is left.
- **Long tags in narrow table cells wrap**, which drops spaces from field names
  and anchors the box at the start of the line, covering the label. Fix: put
  signature/date tags in their own run, printed tiny and raised
  (`<w:position w:val="44"/><w:sz w:val="1"/>`), with explicit
  `width=170;height=26` (signature) or `width=120;height=13` (date). Add
  `w:spacing w:before="160"` to the By: paragraph so the signature box sits
  between the header row and the By: line.
- **Signature block split across pages** (heading and header row on one page,
  By/Name lines on the next): DocuSeal's renderer ignores keepNext/cantSplit.
  Add `<w:pageBreakBefore/>` to that "Signatures" heading.
- Verify by drawing the stored field areas onto the template PDF (pymupdf),
  checking every box against its label, then screenshot the signer view.

### Before every send from a Drive master
- **Re-download the master for each send.** Never reuse a copy cached earlier in
  the session. Check its Drive `modifiedTime`. If it changed since the last copy
  you used, diff the text against what earlier sends used and tell the user what
  changed, including whether agreements already sent are now out of date.

### 2c-ter. Advisory agreement + exclusions addendum (from the master)
- Source the **current** master from the shared Drive (newest
  "[TEMPLATE] ... Data Licensing Advisory Agreement" DOCX; check its modified
  date) unless the user attaches a file. Its "Excluded Activities" definition
  points to "an exclusions addendum signed by both parties", so adding the
  addendum doesn't change the master's wording.
- If the master has no addendum, transplant one from a previous deal's DOCX:
  copy the XML from the paragraph holding "ADDENDUM A" up to that document's
  `<w:sectPr>`, insert it before the master's `<w:sectPr>`, and replace only the
  counterparty-names run and the scope run ("None." when there are no
  carve-backs). Check that no previous counterparty's name or terms remain.
- Then run `scripts/tag_two_column_signatures.py` and
  `scripts/finish_signature_boxes.py in.docx out.docx [--break-first]`. Upload,
  and if the first "Signatures" heading lands on a different page from its
  table, rebuild with `--break-first`.
- **Reduced rate for a named counterparty, not an exclusion.** Addendum
  Sections 1 and 3 treat listed counterparties as Excluded Activities with no fee
  payable, so a reduced-rate carve-back must override them explicitly. Wording an
  independent review approved: "Notwithstanding Sections 1 and 3 of this
  Addendum, <X> is not an Excluded Activity and Section 3 does not apply to it.
  Transactions with <X> remain Transactions under the Agreement, and the Advisory
  Fee for each Covered Transaction with <X> is <N> percent (<N>%) of its
  Transaction Value, in place of the twenty percent (20%) stated in the
  Engagement Terms. All other terms of the Agreement apply." Don't write "each
  Transaction with <X> is a Covered Transaction": that widens coverage beyond
  the master's 4.1 and 5.2.
- When the user asks for an agent review, give a read-only reviewer the master
  text, the draft text, the template PDF, field-overlay images and the template
  JSON, and ask for PASS or ISSUES. Apply the fixes, re-confirm with the same
  agent, then send.
- Use what the user gave verbatim for the commercial terms (fee, exclusions).
  Don't add affiliates or carve-backs on your own; mention open questions
  instead.

### 2c-quater. Signature blocks with bare labels (no underscore lines)
- Some versions have just "By:", "Name:" ... with nothing after them.
  `scripts/tag_label_only_signatures.py in.docx out.docx` adds a 3-space
  normal-size gap and then a tiny, raised, explicitly sized tag after each label
  (Rhode Labs block first, then Partner), adds room above By:, and tags the
  partner-name underscore blank. Check the result the usual way: field overlay
  on the template PDF, no box overlapping a label or the other column.
- When a counterparty-specific version already prints the fee, upload it as its
  own (non-dynamic) template and send without `variables`.
- Replacing an agreement that's already out: build and test the new one first,
  re-check the old one is still unsigned, archive it, then send the new one
  right away. Say in the invite that it replaces the earlier version.

### 2c-quinquies. Nonexclusive advisory template
- Source: "[TEMPLATE] Rhode Labs - Data Licensing Advisory Agreement -
  Nonexclusive" in the shared Drive. It already has 5.4 Non-circumvention. Its fee
  is printed as "20% of Transaction Value for each Covered Transaction."; change
  only that run for a different rate, and check no other "20%" exists.
- One signature section (no addendum). Run `tag_two_column_signatures.py` with
  the addendum-name line removed and the role list cut to one RL + Co pair, then
  `finish_signature_boxes.py` (it now accepts `<w:t>` runs without
  `xml:space`).
- **Schedule A (Exclusions and carveouts)** is a 3x3 empty table that the
  Company must fill before signing, or write "None". Add a Company field in every
  empty cell (tiny raised tag, `width` about the cell width minus 10pt,
  `height=16`). Make row 1 col 1 `required=true` and the rest `required=false`
  (tag attributes are honoured), and give that first field a send-time `title`
  and `description` telling them to enter "None" if there are no exclusions.

### 2d. Signing a PDF (no tags possible)
- First check the source. If it's a DOCX, look for unaccepted tracked changes
  (`<w:ins`, `<w:del`) and comments (`word/comments.xml`). If there are any,
  stop and ask for a clean copy; never send a redline for signature.
- Find the blanks with pymupdf: `page.get_text('words')`, matching words that
  contain `___`, with the nearest word to the left as the label.
- Upload with `POST /templates/pdf` and `documents[].fields[]`. Area `x,y,w,h` are
  in **PDF points** (DocuSeal converts them to page fractions) and `page` starts
  at 1. Put each box's bottom on the underline. Text fields are about 14pt tall,
  signatures about 24pt. Set the date format with `preferences.format`.
- Check placement by drawing the stored areas back onto the PDF, then do a test
  run and screenshot it before sending.
- Name these templates `<Agreement> – <Counterparty>`, in a folder that fits the
  deal type (e.g. "Advisory Clients").

### 2e. Mutual NDA
- The team's NDA is a generic 4-page PDF ("Mutual_Nondisclosure_Agreement_Template.pdf",
  Rhode Labs LLC printed as Party 1). The older per-company copies were made in
  the web app and have **Party 2's signature box on the "Party 2:" company-name
  line and a text box on the "Signature:" line**. Don't clone them.
- Build each NDA with `POST /templates/pdf` from that PDF and explicit fields:
  locate the underscore blanks with pymupdf, bottom of each box on the underline,
  signatures 16pt tall (rows are about 17pt apart), text and dates 12pt. One
  "Company Legal Name" field with two areas (the preamble blank and the
  "Party 2:" line), notice contact and email for each party, and the effective
  date as a Rhode Labs date field pre-filled with the send date, `readonly`.
- Ask who signs for Rhode Labs if the user hasn't said. Counterparty signs first.

### 3. Send a template for signature
```json
{
  "template_id": 123,
  "order": "preserved",
  "send_email": true,
  "message": {"subject": "Please sign: Consulting Agreement",
              "body": "Hi, please review and sign: {{submitter.link}}"},
  "submitters": [
    {"role": "Client", "name": "Jane Doe", "email": "jane@acme.com",
     "values": {"Client Name": "Jane Doe"}},
    {"role": "Company", "email": "me@mycompany.com"}
  ]
}
```
```bash
ds.sh POST /submissions /tmp/ds_send.json
```
- `order: "preserved"` = sign in array order; `"random"` = all at once.
- Other useful keys: `expire_at` (ISO date), `bcc_completed`, `reply_to`,
  `variables` (for `[[...]]`), per-submitter `fields[]` with `readonly: true`
  to lock pre-filled values, `completed: true` to auto-sign the user's own side.
- Response is an array of submitters: report `submission_id`, each `email`,
  `status`, and `embed_src` (the signing link).

### 3b. Preview before sending (offer this every time)
1. Re-fetch the template (`GET /templates/{id}`) right before previewing or
   sending. The user may have edited it in the DocuSeal web app (renamed it,
   moved a field to another role), and old assumptions will break the send.
2. Create a **dry-run** submission from the exact send body, changed only to
   `"send_email": false` and placeholder emails (`preview-<role>@example.com`).
   Never use the real signers' emails for a preview.
3. Give the user each role's `embed_src` link so they can see exactly what each
   signer sees. Tell them **not to sign** in the preview: a completed one counts
   as a signed document.
4. Optionally screenshot the first signer's page with Playwright and check that
   pre-filled values actually render.
5. Archive the preview (`DELETE /submissions/{id}`) before the real send.

Pre-fill gotchas:
- `"Unknown field: X"` in a submitter's `fields[]` means X belongs to a
  **different role**. Put the pre-fill on the submitter that owns the field.
- A field whose value the sender decides (fee, price) should belong to the
  sender's role, pre-filled with `default_value` + `readonly: true`. Earlier
  signers still see it on the document.
- `GET /submissions/{id}` doesn't show pre-filled values before signing, so
  check the rendered page instead.

### 4. One-off contract without saving a template
`POST /submissions/docx` (or `/submissions/pdf`, `/submissions/html`) with
`name`, `documents[{name,file}]`, `submitters[]`, plus the same optional keys
as above. Use this when the user won't reuse the document.

### 5. Track status
```bash
ds.sh GET "/submissions?status=pending&limit=20"   # pending|completed|declined|expired
ds.sh GET "/submissions?q=jane@acme.com"
ds.sh GET "/submissions?template_id=123"
ds.sh GET /submissions/456                         # per-submitter status, opened/completed timestamps
```
Paginate with `after=<last id>`. Summarize as a table: contract, signer,
status, sent/opened/completed dates.

### 6. Download signed documents
```bash
ds.sh GET "/submissions/456/documents?merge=true"
```
Returns `documents[].url`; download with `curl -sSL -o <name>.pdf "<url>"`
into the location the user asks for.

### 7. Change / cancel
- Update a signer (fix email, resend): `PUT /submitters/{id}` with e.g.
  `{"email": "new@x.com", "send_email": true}`.
- Archive (cancel) a submission: `DELETE /submissions/{id}`. Archive a
  template: `DELETE /templates/{id}`. Confirm with the user first.
- Clone a template: `POST /templates/{id}/clone` with `{"name": "..."}`.

## Errors
`ds.sh` prints the JSON body and exits non-zero with `HTTP <code>` on stderr.
401 → bad/missing key or wrong region URL. 422 → read the `error` message
(usually an unknown role, missing field name, or template without fields).
Full spec: https://console.docuseal.com/openapi.yml
