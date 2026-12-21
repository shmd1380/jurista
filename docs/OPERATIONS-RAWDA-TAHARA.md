# Jurista — al-Rawda al-Bahiyya / Kitab al-Tahara: Human Operations Guide

> **Owner runbook, v1.1 — 2026-12-21 (Tehran time).**
> v1.1 converts the bilingual working manual (delivered 2026-12-21 as a Word/PDF pair) into
> English Markdown and merges it with this runbook's v1.0 evidence base; this in-repo copy is
> the source of truth for future updates. Companion to `docs/ARCHITECTURE.md`;
> nothing here overrides the architecture. Scope: the classical-fiqh pilot —
> *al-Rawda al-Bahiyya fi Sharh al-Lum'a al-Dimashqiyya* (الروضة البهية في شرح اللمعة الدمشقية),
> starting from Kitab al-Tahara (كتاب الطهارة).

## Contents

1. [Summary and the text-source ruling](#1-summary-and-the-text-source-ruling)
2. [Project status and landed results](#2-project-status-and-landed-results)
3. [Text-source verification detail](#3-text-source-verification-detail)
4. [Steps that require the owner (in order)](#4-steps-that-require-the-owner-in-order)
5. [What proceeds without approval — scope and compliance boundaries](#5-what-proceeds-without-approval--scope-and-compliance-boundaries)
6. [Appendix — verified links and page map](#6-appendix--verified-links-and-page-map)

---

## 1. Summary and the text-source ruling

This guide is written for the human executor of the processing project for
*al-Rawda al-Bahiyya fi Sharh al-Lum'a al-Dimashqiyya* (الروضة البهية في شرح اللمعة الدمشقية —
al-Shahid al-Thani's gloss on al-Shahid al-Awwal's al-Lum'a al-Dimashqiyya). It consolidates the
text-source verification conclusions as of 2026-12-21 and gives the full operating sequence
starting from the selected chapters of Kitab al-Tahara (كتاب الطهارة).

**Core ruling.** The ghbook.ir copy of al-Rawda al-Bahiyya (الطبعة الحديثة, book_id 6725) is a
**text-type digital resource** — the online reader renders structured, selectable text (with
font, font-size, margin and vocalization-coloring customization observed on the reader pages) —
**not a set of JPG page scans**; the platform catalogs the work volume by volume. This formally
resolves the open question left dangling in earlier planning notes as "only J…": the resource is
neither "JPG scans only" nor "partial volumes only". The text-acquisition path stands, and the
processing pipeline needs no upfront scan-OCR stage.

**Download formats — reconciled record.** Direct inspection of the reader during tickets #25–#26
established that the downloadable containers offered for this title are **APK / GHB / GHM / JAR**;
the HTML and PDF download formats were removed at the publisher's request (the platform serves
that notice in place of the removed formats). A later working note recorded an **EPUB** digital
version on the جلد 5 catalog entry; that single observation is **unverified** and is carried only
as an owner re-check item (Step 2) — it does not overturn the inspected record. Note the two
titles differ: Fara'id al-Usul (book 12191) verifiably offers PDF/HTML/EPUB downloads. Do not
generalize format availability from one title to the other.

**Verification method.** Two mutually reinforcing evidence classes: (1) the platform's public
catalog pages as indexed by search engines (volume 1 and volume 5 entries, publisher field,
authorization statement); (2) direct reader-page captures made while building the repo's
quotation-scale fixtures — the cross-check sample was extracted from ghbook reader pages 75–81,
so copyable text is directly verified. For transparency: ghbook.ir returns HTTP 408 timeouts to
direct automated requests from the sandbox environment; human browser access is unaffected.

## 2. Project status and landed results

**Table 1 — Project status snapshot (main @ 8d6f220, v1.1 baseline)**

| Item | State |
|---|---|
| Code repository | github.com/shmd1380/jurista (Git object format **SHA-256** — must be preserved, never downgraded to SHA-1) |
| Landed tickets | #23 (PR #24), #25 (PR #27), #26 (PR #28) — merged; issues closed with evidence; runbook v1.0 landed as PR #29 |
| Registry | 4 contract-complete entries: `risalah.sistani.minhaj.1445` (L6); `fiqh.shahid-thani.rawda-bahiyya` (L8, eshia كلانتر edition); `fiqh.shahid-thani.rawda-bahiyya.majma-1424` (L8, ghbook cross-check edition); `usul.ansari.faraid-al-usul.majma-1419` (L5, ghbook) |
| CI | Green on main and every PR (ruff ×2, backend + ingestion tests incl. pgvector, golden eval gate 1.0, `next build`); locally re-verified 2026-12-21: 143 backend + 65 ingestion tests pass, golden eval `EVAL OK`, registry checksums 4/4 match |
| Ingestion state | Quotation-scale fixtures only; **full-text ingestion is gated on open item O-2** |
| Operations guide | This runbook (English authoritative copy in the repo; the bilingual Word/PDF working manual of 2026-12-21 is its converted source) |

The local working mirror of the repository is the base for all operations; keep the Git object
format at SHA-256. The three repository issues (#23, #25, #26) are all closed with complete
evidence chains (four-step method: the issue is authoritative → the local tree proves it →
SHA-256 byte verification → PR and evidence close-out).

## 3. Text-source verification detail

**Table 2 — ghbook.ir resource verification (book_id 6725, الطبعة الحديثة)**

| Item | Result |
|---|---|
| Resource form | Text-type digital resource (not JPG scans): the online reader renders selectable structured text and offers font / size / margin / vocalization-coloring customization |
| Reader scale | 2,419 reader pages; navigation carries جلد کلی + جلد 1–5 |
| Coverage | Complete multi-volume run, cataloged volume by volume: جلد 1 = book_id 1006725001 … جلد 5 = 1006725005 — all five entries verified live on 2026-12-21; navigate from the set entry to the volumes in a browser |
| Download containers | APK / GHB / GHM / JAR (HTML and PDF removed at the publisher's request); an unverified EPUB note exists for the جلد 5 entry — owner re-check (Step 2) |
| Publisher | مجمع الفکر الاسلامی (Majma' al-Fikr al-Islami), Qom — matches the owner's description |
| Authorization | Platform statement: all books are published with written permission of publisher and authors and offered completely free (stated on the front page and App page) |
| Catalog pin (verbatim) | قم: مجمع الفکر الاسلامی؛ 1424ق = 1382؛ فروست مجمع الفکر الاسلامی 40–43؛ شابک (دوره) 964-5662-44-3؛ شابک ج1 964-5662-45-1 … ج4 964-5662-48-6؛ کتابشناسی ملی م 82-9694 |
| Direct capture | ghbook.ir returns 408 timeouts to sandbox-direct requests; human browser access unaffected |

**Ruling note.** Both candidate readings of the historical "only J…" gap (JPG scans only /
partial volumes only) are excluded by the table above. Addressing scheme: the per-volume pages
are cataloged under `100672500N` (جلد 5 = 1006725005) while the owner's early links used the set
entry book_id 6725; both coexist — navigate from the set entry to the volumes.

**Kitab al-Tahara coverage** (reader pages of the set entry 6725): كتاب الطهارة from p47 —
تعریف الطهارة p49؛ بعض احکام الماء p50؛ الکلام فی الکر p53؛ الماء القلیل p54؛ البئر و نزحه p54؛
مسائل النجاسة p65؛ المطهِّر عشرة p72؛ الطهارات ثلاثة p75؛ **الفصل الأول فی الوضوء pp. 75–88**
(واجبات p76؛ سنن p79؛ الشک فی الطهارة p81؛ مسائل التخلی p83)؛ الفصل الثانی فی الغسل p89.

**Pagination anchor.** Embedded «ص :N» markers confirm **reader page = printed page** of this
edition in the captured run — real volume:page citation anchors.

**Extraction quality.** Footnote apparatus (`content_note`), TOC pointers («اشارة»/«اشاره») and
page markers strip cleanly; matn phrases are consistently wrapped in «…» guillemets (print pass
pending, Step 3). The two editions (eshia كلانتر rendering and ghbook Majma' rendering) agree at
**86.35%** normalized token-sequence similarity with a longest verbatim shared run of **144
tokens** — copyable text, controllable quality. The text-acquisition path for processing is
therefore "online reader copy / reader-page fetch" as the primary route, with scan-OCR as
fallback only.

### Cross-checks already merged in the repo

- `lib.eshia.ir` (كلانتر edition, book 10102): وضوء fasl pp. 317–328 captured (11 page-flow
  units) — ticket #23.
- ghbook Majma' edition: same fasl captured (7 units, pp. 75–81) — ticket #25.
- Cross-edition agreement evidence pinned in `backend/tests/test_rawda_crosscheck.py`.
- Fara'id al-Usul (ghbook book 12191): text reader + PDF/HTML/EPUB downloads offered; committee
  edition 1419ق = 1377; opening fixture (pp. 25–30) merged (L5) — ticket #26.

## 4. Steps that require the owner (in order)

The six steps below are **all** the items at the current stage that need a human decision or
human action, in execution order; each states what to do, what it produces, and how to accept it.
Everything else (repo maintenance, fixture work, tests, docs) proceeds autonomously through CI.

### Step 1 — O-2 license review (the single hard gate)

Review the platforms' terms of use for **ghbook.ir** and **lib.eshia.ir** (and the underlying
publishers: مجمع الفکر الاسلامی; جامعة النجف الدينية) as they apply to full-text ingestion of
these specific titles. Record the decision in a repo issue (four-step method, step ①) and flip
the registry license strings from `UNVERIFIED` in the same review-visible commit. Until then,
quotation-scale fixtures only — the current state is compliant. The owner's report that the
Qa'emiyeh Book Market publishes with publisher permission for free digital distribution is
recorded verbatim in the registry; O-2 stays open until formally reviewed.

### Step 2 — Print verification of the three edition pins (plus format re-check)

Each registered citation chain resolves through a printed-edition pin; check each against a
physical copy once, then annotate the registry:

1. **كلانتر edition** (eshia source): تحقيق السيد محمد كلانتر؛ الطبعة الأولى-الثانية؛ سنة الطبع
   ١٣٨٦-١٣٩٨ هـ — publisher recorded via library catalogs as جامعة النجف الدينية (the
   digitization catalog leaves it blank — confirm).
2. **Majma' edition** (ghbook source): الطبعة الحديثة، مجمع الفکر الاسلامی، 1424ق = 1382 —
   confirm the جلد count and the reader↔printed page mapping beyond the captured run. From a
   browser session, also record the **download formats offered per volume entry** — the set
   entry and the جلد sub-entries may differ, and the unverified EPUB note for جلد 5 (§1) needs
   settling either way.
3. **Fara'id committee edition**: مجمع الفکر الاسلامی، 1419ق = 1377 — confirm against the print.

### Step 3 — Matn/sharh attribution pass

The Majma' rendering wraps matn phrases in «…» guillemets; they are matn-consistent on
inspection but need the print pass. Once verified, the page-flow `nass` units in both Rawdha
fixtures can be refined into `matn` / `sharh` units (the parser already accepts all three
kinds) in a single review-visible commit.

### Step 4 — Pilot-chapter decision (spawns the next ticket)

Recommendation: make **Kitab al-Tahara → الفصل الأول فی الوضوء** (pp. 75–88 of the Majma'
reader; pp. 317–328 of the eshia كلانتر edition) the pilot for full transcription — both
editions' fixtures already overlap it, so the pipeline is validated on known-good text before
expanding to the rest of Kitab al-Tahara (المیاه pp. 50–75؛ الغسل p89 ff.).

Owner decision points: (a) confirm the pilot chapter; (b) confirm the target edition (Majma'
reader text as primary, كلانتر as cross-check); (c) approve the extraction rules recorded in
the fixtures.

### Step 5 — Full-chapter digitization cycle (gated on Step 1)

Per chapter cycle — the machine does all of it and opens the PR:

1. fetch the ghbook reader pages (walker-script pattern; per-page `chkhashk` keys rotate — walk
   sequentially),
2. strip apparatus (footnotes, pointers, page markers), keep verbatim text,
3. checksum (`sha256:`) + registry entry (§4.3-complete),
4. structure record + parser fixture + tests (backend + ingestion),
5. PR → CI (ruff ×2, tests, golden eval, build) → merge after review.

The owner does: the O-2 sign-off (Step 1), print spot-checks against sample pages, and the final
content review before merge.

### Step 6 — CI workflow files

Rule: any change under `.github/workflows/` is authored and pasted by the owner only — the
automation never writes workflow files. Current state: CI is green on main and all PRs, so
**there is no pending workflow action**; this rule binds any future workflow edit (four-step
method: the owner pastes at step ③).

## 5. What proceeds without approval — scope and compliance boundaries

Per the standing directive ("continue with anything that doesn't require approval"), the
automation keeps doing: repo maintenance, text-source verification, quotation-scale fixture
work, tests, runbook updates, evidence bookkeeping — all CI-gated.

**Does not proceed:** full-text ingestion (O-2 gate); workflow files are never machine-authored.
**Excluded by owner directive:** no full-text ingestion from sistani.org; completing the fiqh
collection (رساله) of Sistani or any other authority is not a project goal. The project's corpus
pilot is al-Rawda al-Bahiyya only; no modern risalah compilation is in scope.

## 6. Appendix — verified links and page map

**Table 3 — Verified resource links**

| Resource | Link / path |
|---|---|
| ghbook catalog, Rawdha set entry | https://www.ghbook.ir/index.php?option=com_dbook&task=viewbook&book_id=6725&lang=fa |
| ghbook per-volume catalogs | book_id 1006725001 … 1006725005 (جلد 1–5, verified live) |
| ghbook online reader (text) | reached from the catalog page; per-page keys rotate (`chkhashk`) — walk sequentially |
| ghbook catalog, Fara'id al-Usul | https://www.ghbook.ir/index.php?option=com_dbook&task=viewbook&book_id=12191&lang=fa |
| eshia, Rawdha كلانتر ج1 | https://lib.eshia.ir/10102/1/317 … /328 |
| PRs / issues | PR #24, #27, #28, #29 (all merged); issues #23, #25, #26 (closed with evidence) |
| Owner runbook (English authoritative copy) | `docs/OPERATIONS-RAWDA-TAHARA.md` in the repository |

All links and identifiers above were re-verified with live tool calls on 2026-12-21 (the five
ghbook volume entries return the correct title; the repository PR/issue states match the merge
commits cited here). When this guide needs updating, revise this repository copy first and
treat it as the source of truth.
