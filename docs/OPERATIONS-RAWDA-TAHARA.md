# Jurista — al-Rawda al-Bahiyya / Kitab al-Tahara: Human Operations Guide

> Owner runbook, v1.0 — 2026-12-21. Companion to `docs/ARCHITECTURE.md`;
> nothing here overrides the architecture. Scope: the classical-fiqh pilot —
> *al-Rawda al-Bahiyya fi Sharh al-Lum'a al-Dimashqiyya* (الروضة البهية في شرح اللمعة الدمشقية),
> starting from Kitab al-Tahara (كتاب الطهارة).

## 0. Status snapshot (main @ 2b403cd5)

| Item | State |
|---|---|
| Landed tickets | #23 (PR #24), #25 (PR #27), #26 (PR #28) — merged; issues closed with evidence comments |
| Registry | 4 contract-complete entries: `risalah.sistani.minhaj.1445` (L6); `fiqh.shahid-thani.rawda-bahiyya` (L8, eshia كلانتر); `fiqh.shahid-thani.rawda-bahiyya.majma-1424` (L8, ghbook cross-check); `usul.ansari.faraid-al-usul.majma-1419` (L5, ghbook) |
| CI | Green on main and every PR (ruff ×2, backend + ingestion tests incl. pgvector, golden eval gate 1.0, `next build`) |
| Ingestion state | Quotation-scale fixtures only; **full-text ingestion is gated on open item O-2** (§15 risk 2) |

## 1. Verified text-source findings (resolves the earlier "only J…" open question)

The question left open in earlier planning — is the ghbook.ir source for
al-Rawda al-Bahiyya (الطبعة الحديثة) a set of scanned images or selectable
text, and does it cover the whole work? — was settled by direct inspection
of the reader during tickets #25–#26:

**al-Rawda al-Bahiyya fi Sharh al-Lum'a al-Dimashqiyya (الطبعة الحديثة) — ghbook book_id 6725**

- The online reader is a **full text rendering** (structured HTML:
  `content_paragraph` / `content_text`), **not page scans** — the
  scanned-image toggle is not provisioned for this title. The truncated
  planning note ("only J…") therefore resolves to: **the complete text is
  readable online, while the downloadable containers for this title remain
  APK / GHB / GHM / JAR** — the HTML and PDF download formats were removed
  at the publisher's request (the platform serves that notice in place of
  the removed formats).
- Coverage is the **complete multi-volume run**: 2,419 reader pages; reader
  navigation carries جلد کلی + جلد 1–5, and each volume is separately
  cataloged on the platform (جلد 1 = book_id 1006725001 … جلد 5 =
  1006725005 — all five entries verified live on 2026-12-21). Neither
  suspected gap ("scans only", "partial volumes") holds.
- Catalog pin (verbatim from the شناسنامه page): قم: مجمع الفکر الاسلامی؛
  1424ق = 1382؛ فروست مجمع الفکر الاسلامی 40–43؛ شابک (دوره) 964-5662-44-3؛
  شابک ج1 964-5662-45-1 … ج4 964-5662-48-6؛ کتابشناسی ملی م 82-9694.
- **Kitab al-Tahara coverage** (reader pages of the set entry 6725): کتاب
  الطهارة from p47 — تعریف الطهارة p49؛ بعض احکام الماء p50؛ الکلام فی الکر
  p53؛ الماء القلیل p54؛ البئر و نزحه p54؛ مسائل النجاسة p65؛ المطهِّر عشرة
  p72؛ الطهارات ثلاثة p75؛ **الفصل الأول فی الوضوء pp. 75–88** (واجبات p76؛
  سنن p79؛ الشک فی الطهارة p81؛ مسائل التخلی p83)؛ الفصل الثانی فی الغسل p89.
- Pagination anchor: embedded «ص :N» markers confirm **reader page =
  printed page** of this edition in the captured run — real volume:page
  citation anchors.
- Extraction quality: footnote apparatus (`content_note`), TOC pointers
  («اشارة»/«اشاره») and page markers strip cleanly; matn phrases are
  consistently wrapped in «…» guillemets (print pass pending, Step 3).

### Cross-checks already merged in the repo

- `lib.eshia.ir` (كلانتر edition, book 10102): وضوء fasl pp. 317–328
  captured (11 page-flow units) — ticket #23.
- ghbook Majma' edition: same fasl captured (7 units, pp. 75–81) —
  ticket #25.
- **Cross-edition agreement**: 86.35% normalized token-sequence similarity;
  longest verbatim shared run 144 tokens (pinned in
  `backend/tests/test_rawda_crosscheck.py`).
- Fara'id al-Usul (ghbook book 12191): text reader + PDF/HTML/EPUB downloads
  offered; committee edition 1419ق = 1377; opening fixture (pp. 25–30)
  merged (L5) — ticket #26.

## 2. Steps that require the owner (in order)

### Step 1 — O-2 license review (the single hard gate)

Review the platforms' terms of use for **ghbook.ir** and **lib.eshia.ir**
(and the underlying publishers: مجمع الفکر الاسلامی; جامعة النجف الدينية) as
they apply to full-text ingestion of these specific titles. Record the
decision in a repo issue (four-step method, step ①) and flip the registry
license strings from `UNVERIFIED` in the same review-visible commit.

- Until this lands: quotation-scale fixtures only (the current state is
  compliant).
- The owner's report that the Qa'emiyeh Book Market publishes with
  publisher permission for free digital distribution is recorded verbatim
  in the registry; O-2 stays open until formally reviewed.

### Step 2 — Print verification of the three edition pins

Each registered citation chain resolves through a printed-edition pin;
check each against a physical copy once, then annotate the registry:

1. **كلانتر edition** (eshia source): تحقيق السيد محمد كلانتر؛ الطبعة
   الأولى-الثانية؛ سنة الطبع ١٣٨٦-١٣٩٨ هـ — publisher recorded via library
   catalogs as جامعة النجف الدينية، النجف (the digitization catalog leaves
   it blank — confirm).
2. **Majma' edition** (ghbook source): الطبعة الحديثة، مجمع الفکر الاسلامی،
   1424ق = 1382 — confirm the جلد count (reader navigation shows 5; the
   catalog records 4 volume ISBNs + a set ISBN) and the reader↔printed page
   mapping beyond the captured run.
3. **Fara'id committee edition**: مجمع الفکر الاسلامی، 1419ق = 1377 —
   confirm against the print.

### Step 3 — Matn/sharh attribution pass

The Majma' rendering wraps matn phrases in «…» guillemets; they are
matn-consistent on inspection but need the print pass. Once verified, the
page-flow `nass` units in both Rawdha fixtures can be refined into `matn` /
`sharh` units (the parser already accepts all three kinds) in a single
review-visible commit.

### Step 4 — Pilot-chapter decision (spawns the next ticket)

Recommendation: make **Kitab al-Tahara → الفصل الأول فی الوضوء** (pp. 75–88
of the Majma' reader; pp. 317–328 of the eshia كلانتر edition) the pilot for
full transcription — both editions' fixtures already overlap it, so the
pipeline is validated on known-good text before expanding to the rest of
Kitab al-Tahara (المیاه pp. 50–75؛ الغسل p89 ff.).

Owner decision points: (a) confirm the pilot chapter; (b) confirm the target
edition (Majma' reader text as primary, كلانتر as cross-check); (c) approve
the extraction rules recorded in the fixtures.

### Step 5 — Full-chapter digitization cycle (gated on Step 1)

Per chapter cycle — the machine does all of it and opens the PR:

1. fetch the ghbook reader pages (walker-script pattern; per-page `chkhashk`
   keys rotate — walk sequentially),
2. strip apparatus (footnotes, pointers, page markers), keep verbatim text,
3. checksum (`sha256:`) + registry entry (§4.3-complete),
4. structure record + parser fixture + tests (backend + ingestion),
5. PR → CI (ruff ×2, tests, golden eval, build) → merge after review.

The owner does: the O-2 sign-off (Step 1), print spot-checks against sample
pages, and the final content review before merge.

### Step 6 — CI workflow files

Rule: any change under `.github/workflows/` is authored and pasted by the
owner only — the automation never writes workflow files. Current state: CI
is green on main and all PRs, so **there is no pending workflow action**;
this rule binds any future workflow edit (four-step method: the owner
pastes at step ③).

## 3. What proceeds without approval

Per the standing directive ("continue with anything that doesn't require
approval"), the automation keeps doing: repo maintenance, source
verification, quotation-scale fixture work, tests, docs, evidence
bookkeeping — all CI-gated. **Full-text ingestion does not proceed** (O-2
gate) and **workflow files are never machine-authored**.

## 4. Appendix — verified links

| Resource | Link |
|---|---|
| ghbook catalog, Rawdha set | https://www.ghbook.ir/index.php?option=com_dbook&task=viewbook&book_id=6725&lang=fa |
| ghbook per-volume catalogs | book_id 1006725001 … 1006725005 (جلد 1–5, verified live) |
| ghbook reader, Rawdha (text) | reached from the catalog page; per-page keys rotate (`chkhashk`) |
| ghbook catalog, Fara'id al-Usul | https://www.ghbook.ir/index.php?option=com_dbook&task=viewbook&book_id=12191&lang=fa |
| eshia, Rawdha كلانتر ج1 | https://lib.eshia.ir/10102/1/317 … /328 |
| PRs / issues | PR #24, #27, #28; issues #23, #25, #26 (all closed with evidence) |
