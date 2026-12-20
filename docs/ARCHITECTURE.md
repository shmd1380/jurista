# Jurista — Architecture Document

| Field | Value |
|---|---|
| Product name | Jurista |
| Repository | https://github.com/shmd1380/jurista |
| Document version | 1.0.0 |
| Date | 2026-12-19 |
| Status | Approved baseline |
| Scope | Complete system architecture, methodology rules, editions model, evaluation plan, and decision log |
| Language of record | English (fa/ar translations to follow) |

> This document is the single authoritative reference for the Jurista project. It consolidates every decision made during the research and design phase and applies the latest revisions of the architecture. Where a decision superseded an earlier one, the decision log in Section 16 records the evolution. Nothing in this document is advisory; anything not written here is not part of the specification.

---

## Table of contents

1. [Project overview](#1-project-overview)
2. [Audience modes](#2-audience-modes)
3. [Language policy](#3-language-policy)
4. [Knowledge corpus](#4-knowledge-corpus)
5. [Authority and methodology rules](#5-authority-and-methodology-rules)
6. [Feature set](#6-feature-set)
7. [System architecture](#7-system-architecture)
8. [Editions model](#8-editions-model)
9. [Hosting and platforms](#9-hosting-and-platforms)
10. [Model layer](#10-model-layer)
11. [Retrieval design](#11-retrieval-design)
12. [Evaluation](#12-evaluation)
13. [Ingestion pipeline](#13-ingestion-pipeline)
14. [Roadmap](#14-roadmap)
15. [Risk register](#15-risk-register)
16. [Decision log](#16-decision-log)
17. [Open items](#17-open-items)
18. [References](#18-references)

---

## 1. Project overview

### 1.1 Mission

Jurista is a research assistant for Shiite jurists, scholars in training, and students. It provides: a specialized juristic-analytical dictionary of terms; an appropriate research solution for each problem posed; structured presentation of opinions in favor of and against each position (ikhtilaf analysis); full-text hadith search; narrator (rijal) lookup; and a topic browser organized like a fiqh manual.

### 1.2 Positioning

Jurista is a research assistant operating within the general scope of Shia sources. It is used by a person pursuing their own field of research; it does not position itself as an issuing authority. Two related policies:

- **No prominent disclaimer.** Early versions do not display a prominent "this is a research assistant, not a fatwa" statement, and do not refuse to phrase outputs in useful research form. This policy is recorded as deferred: it must be revisited and finalized after several stable releases (Decision D-12, Open Item O-1).
- **Neutral stance toward external rulings.** The project neither follows nor categorically opposes rulings such as Dar al-Ifta's fatwa against reliance on AI for fatwas, or academic positions on AI and the mufti's role. The above positioning statement is Jurista's entire posture on this question.

### 1.3 Background constraints that shaped the design

- The canonical sources of Twelver jurisprudence are, in order: the Quran; the Sunnah (the hadiths of the infallible Imams of Ahl al-Bayt being transmitters of the Prophet's Sunnah, not an independent source); consensus (ijma'); and reason ('aql). The inclusion of 'aql is the distinctive Usuli feature and must be respected by any reasoning the system presents.
- Marja opinions are tied to specific living authorities. Jurista deliberately refuses to treat any single marja as the criterion (Section 5.1).
- Sanctions reality: OpenAI's API supported-country list includes Iraq but not Iran, and the OFAC Iran sanctions program is comprehensive. A service built on US-hosted LLM APIs cannot reliably serve the Iranian half of the intended audience. This fact, more than any ideological consideration, drives the editions model (Section 8) and the model layer (Section 10).

---

## 2. Audience modes

Three selectable modes, switchable per session:

| Mode | Intended user | Response profile |
|---|---|---|
| **Jurist** | Practicing jurists and mujtahids | Full technical usul vocabulary; raw hadith text with isnad; complete chains of reasoning; unrestricted access to comparative material |
| **Scholar in training** | Talaba and advanced students | Technical vocabulary with brief glosses on first use; methodological pointers; intermediate depth |
| **Beginner student** | New students | Simplified phrasing; every technical term explained; shorter passages; guidance on where to read further |

Standing rule for all modes: **the Arabic source text is always displayed alongside the interface-language gloss, never replaced by a translation.** Translating sacred or hadith text is itself a scholarly act and is not performed silently by the system.

---

## 3. Language policy

| Layer | Policy |
|---|---|
| Source texts | Arabic primary; Persian secondary |
| User interface | Persian, Arabic, and English — all three first-class, none secondary |

Implications: the retrieval layer must handle mixed fa/ar queries and Arabic/Persian keyboard-script variants (Section 11); the i18n layer carries all three interface languages from v0.3 per the roadmap; narrator names must resolve across Arabic script and Latin transliteration.

---

## 4. Knowledge corpus

### 4.1 Source layers (all are in scope)

| Layer | Works |
|---|---|
| **Core hadith** | The Four Books — al-Kafi (al-Kulayni), Man la Yahduruhu al-Faqih (al-Saduq), Tahdhib al-Ahkam (al-Tusi), al-Istibsar (al-Tusi) — plus Wasa'il al-Shia and its Mustadrak |
| **Wider Imami** | Bihar al-anwar, Nahj al-Balagha, Al-Sahifa al-Sajjadiyya, Al-Wafi |
| **Lexical dictionaries** | Lisan al-Arab (Ibn Manzur, d. 711 AH), Taj al-'Arus min Jawahir al-Qamus (al-Zabidi) — the lexical-root anchor for the analytical dictionary |
| **Rijal (narrator evaluation)** | Rijal al-Tusi, Rijal al-Najashi, Mu'jam Rijal al-Hadith (al-Khoei), and comparable works |
| **Usul (methodology)** | Fara'id al-Usul (al-Murtada al-Ansari, d. 1281 AH), Mabadi al-Wusul (al-Allamah al-Hilli), Risalat al-Dirasat (al-Tabataba'i), and comparable works |
| **Classical fiqh (mutun & shuruh)** | Al-Rawdha al-Bahiyya fi Sharh al-Lum'a al-Dimashqiyya (al-Shahid al-Thani, d. 965 AH); comparable classical manuals and commentaries |

Additional sources beyond these layers are expected. The source registry (Section 4.3) is therefore built as extensible metadata: adding a new source must never require a schema change. The classical-fiqh layer was added by owner directive (2026-12-20, decision D-19): it grounds the ikhtilaf analysis (Section 5.2 names Shahid Thani) and the dictionary's juristic definitions in the classical school, and its matn/sharh interleaving is a first-class structural feature of the parser.

### 4.2 Modern and contemporary material

- **Modern risalahs**: the practical treatises (Tawzih al-Masail / Risalah amaliyyah) of living and recent maraji — including Sistani, Khamenei, Makarim Shirazi, Wahid Khorasani and others — are ingested as **research evidence only**. They serve to prove a qawl mashhur, an ijma', or the shuhra (reputation) of a fatwa; they never function as a taqlidi criterion (Section 5.1).
- **Contemporary issues**: a dedicated layer for new-era rulings — modern finance, bioethics, digital transactions and similar — tagged as "contemporary" in the registry.

### 4.3 Source registry

Every ingested work carries mandatory metadata:

- Work title, author (with death date), subject layer (one of the five plus "modern risalah" / "contemporary")
- **Printed edition pin**: publisher, edition, volume/edition-specific hadith numbering — hadith numbers differ across printed editions, so every citation must pin the exact edition it came from or the full citation chain is unverifiable
- Digitization provenance (source of the digital text, e.g. al-islam.org, wikishia.net, qaf.ai) and license status
- Content checksum per canonical text (integrity guarantee; sacred-text integrity is a stated requirement, Section 15)

### 4.4 Dictionary grounding note

With all five layers present, the analytical dictionary is doubly grounded: lexical roots cite Lisan al-Arab / Taj al-'Arus entries, and juristic definitions cite the hadith corpus, rijal and usul works, and the modern risalahs. This supersedes the earlier core-hadith-only grounding.

---

## 5. Authority and methodology rules

### 5.1 Authority logic (fundamental rule)

Jurista is source-based and comparative. **The opinions of the maraji are used solely in investigation stages, primarily within the scope of proving a famous saying (qawl mashhur), consensus (ijma'), or the reputation of a fatwa (shuhra). No specific marja is the criterion, and no imitative (taqlidi) view is encoded anywhere in the system.**

### 5.2 Ikhtilaf scope

- **Primary scope**: intra-Twelver Imami disagreement (al-Tusi, al-Mufid, al-Saduq, al-Allamah al-Hilli, Shahid Thani, contemporary maraji).
- **Cross-school extension**: the positions of the four Sunni schools (Hanafi, Maliki, Shafi'i, Hanbali) are used **only** where proving a well-known opinion, the reputation of a fatwa, the consensus of Muslims, or a necessity of religion (daruriyyat al-din) requires a broad view — and **the extent of that use is the same as the usage found in Shia scholarly books themselves**. Sunni positions are cited as Shia scholarship cites them, not independently surveyed.
- **Excluded**: Zaydi and Ibadi positions.

### 5.3 Presentation rule (adab al-ikhtilaf)

Pro/contra output follows the ethics of disagreement tradition: the strongest form of each position is stated first, with its usul basis and evidence, before any evaluation. Output structure per disputed question: (1) the question; (2) strongest form of view A with evidence; (3) strongest form of view B with evidence; (4) where each school/marja lands; (5) ikhtilaf type (permissible vs. impermissible disagreement) where determinable.

### 5.4 Citation policy

**Default**: full citation chain — work, volume, page, hadith number, and edition pin. **Summary attribution** is provided only when the user requests it, and only within that same request. Every generated claim about a ruling must pass the citation verifier (Section 7.2); a claim without a retrieved snippet backing it is not emitted.

---

## 6. Feature set

Six features are committed; further features are deferred to the "further development" slot (Decision D-10).

| # | Feature | Description |
|---|---|---|
| 1 | **Analytical dictionary** | Juristic-analytical entry per term: lexical root (Lisan al-Arab / Taj al-'Arus, cited), juristic definition across the corpus, operative rulings, points of ikhtilaf |
| 2 | **Solution per problem** | For each mas'alah posed: the relevant source passages, the positions, and the reasoning structure — shaped by the active audience mode |
| 3 | **Pro/contra (ikhtilaf)** | Structured presentation per Section 5.3, honoring the Section 5.2 scope rules |
| 4 | **Hadith search** | Search across the corpus by topic, narrator, keyword, or hadith number |
| 5 | **Rijal lookup** | On-demand narrator card: names, teachers, students, and the reliability grade given by each rijal author |
| 6 | **Topic browser** | Chapter-tree navigation mirroring a fiqh manual: Kitab → Bab → Mas'alah |

Input modalities: **text only** in demo and early versions (all three interface languages); **voice (fa/ar), printed-page OCR, and manuscript OCR** arrive in later versions after several stable releases (Decision D-11).

---

## 7. System architecture

### 7.1 Components

```
┌──────────────────────────────────────────────────────────────┐
│  Client: Next.js web app (PWA-ready)                         │
│  RTL-first i18n (fa / ar / en); three audience-mode profiles │
└──────────────┬───────────────────────────────────────────────┘
               │  thin API routes: session, auth, proxy only
┌──────────────▼───────────────────────────────────────────────┐
│  Research Backend (Python / FastAPI)  ← all core logic here  │
│  • Orchestrator (routes per feature 1–6)                     │
│  • Retriever (hybrid dense + sparse, Section 11)             │
│  • Citation verifier (Section 7.2 rule 4)                    │
│  • Mode adapters (jurist / scholar / beginner)               │
│  • LLM client (OpenAI-compatible contract)                   │
└──────┬───────────────────────┬───────────────────────────────┘
       │                       │
┌──────▼──────────┐   ┌────────▼─────────────────────────────┐
│ Inference layer │   │ Data layer                           │
│ vLLM (E1/E2)    │   │ PostgreSQL + pgvector                │
│ Ollama (E3)     │   │ (registry, chunks, embeddings,       │
│ Jais 3 + Qwen3  │   │  citations, users)                   │
└─────────────────┘   └──────────────────────────────────────┘
       ▲
┌──────┴───────────────────────────────────────────────────────┐
│ Ingestion pipeline (offline batch, Section 13)               │
│ source registry → structure-aware chunking → normalization   │
│ → embedding → checksums → pgvector                           │
└──────────────────────────────────────────────────────────────┘
```

### 7.2 Architectural rules (binding)

1. **Zero core logic in serverless-only paths.** All intelligence lives in the Research Backend. The Next.js API routes do session, auth, and proxying only — this is what makes the same app runnable on Vercel (E1) and in Docker (E2/E3).
2. **Component locations are environment configuration, never code.** LLM endpoint, vector DB, corpus storage, and app host are config values. This implements the editions model (Section 8).
3. **Display fidelity is separate from match normalization.** Users always see the original, fully diacritized source text; normalization is applied only inside the retrieval index and queries (Section 11).
4. **Citation verifier gate.** Every generated claim must be checked against a retrieved snippet before output. No snippet, no claim. This is what makes the full-chain citation guarantee real rather than decorative.
5. **Structure-aware chunking is a first-class pipeline stage** (Section 13), because hadith-level citation integrity depends on chunk boundaries following the book's own structure.

### 7.3 Request flow (example: pro/contra query)

1. Client sends the question with the active mode and interface language.
2. Orchestrator classifies the request type and invokes the retriever.
3. Retriever runs dense + sparse search (normalized query); results fuse and carry full citation metadata.
4. Citation verifier discards claims not backed by retrieved snippets.
5. Mode adapter shapes the response (vocabulary depth, glosses, length) per Section 2.
6. Response streams to the client with the Arabic source text displayed alongside the gloss, and the full citation chain attached.

---

## 8. Editions model

**Fully local is not a migration phase.** The same product ships as parallel versions. One codebase, one CI pipeline (GitHub Actions) producing one set of Docker images, consumed by three compose profiles. An edition is a release artifact — configuration + compose profile + feature flags — never a code branch.

| | **E1 — Web Demo** | **E2 — Office** | **E3 — Offline** |
|---|---|---|---|
| Code | same repo | same repo | same repo |
| Host | GitHub + Vercel (frontend/thin API) | Office server (Docker) | Workstation (Docker) |
| LLM | vLLM on a rented GPU VM (region-accessible) | Office GPU box, vLLM | Ollama, CPU or consumer GPU |
| Vector DB | pgvector (self-hosted PG on the GPU VM) | pgvector on-prem | pgvector in Docker |
| Corpus | GPU VM storage | On-prem storage | Bundled on disk |
| Users | Public demo | Hawza office | Single jurist |
| Sanctions exposure | Vercel deliverability risk | None | None |

Rationale highlights:

- pgvector over Qdrant for v1: one stateful service instead of two, which matters for Office and Offline operations. Qdrant remains the documented scale-out path, swappable behind the retriever interface.
- The exact same stack (Ollama/vLLM + pgvector + local models) runs unchanged across editions; nothing is rewritten when an Office deployment goes fully offline.

---

## 9. Hosting and platforms

### 9.1 GitHub — used for all editions, indefinitely

GitHub secured an OFAC license in January 2021 to offer services to developers in Iran — "all services for individuals and organizations, private and public, free and paid." **GitHub Copilot is outside the scope of that license** and must not be a project dependency. GitHub hosts the repo, issues, Actions CI, and Releases.

### 9.2 Vercel — demo edition only

Verified constraints:

- Vercel states it "cannot guarantee deliverability for countries under US sanctions" (vercel/vercel discussion #5891); *.vercel.app sites are unreliable from Iran.
- Vercel has a documented pattern of sudden account suspensions without notice.
- Vercel can host only the Next.js app and thin API routes — never GPU inference, the vector index, or the corpus.

Therefore E1 on Vercel is **disposable by design**. The portability rule (Section 7.2 rule 1) guarantees the same frontend redeploys to any region host in minutes.

### 9.3 Inference hosting (E1)

A rented GPU VM in a region accessible to the full audience, running vLLM behind the OpenAI-compatible contract. Region-accessible and self-hosted inference is the safe default; US-hosted managed LLM APIs are excluded by the sanctions reality (Section 1.3).

---

## 10. Model layer

All inference is behind an **OpenAI-compatible API contract**, so swapping or adding models is configuration, never code. vLLM (E1/E2) and Ollama (E3) both satisfy the contract.

| Role | Candidate | Notes |
|---|---|---|
| Arabic primary | **Jais 3** (MBZUAI/Inception, Apache 2.0, released Oct 2026; sizes 0.9B–375B) | Arabic-native. 7B ≈ 5.6 GB quantized (consumer GPU, demo); 32B ≈ 21 GB (24 GB card, production). GGUF available for llama.cpp/Ollama |
| Trilingual interface (fa/ar/en) | **Qwen3-8B** | Strongest trilingual candidate at consumer-hardware size; 119-language support |
| Arabic alternatives | Fanar-2-27B (QCRI/HBKU, Apache 2.0, 32k context) | Documented fallback |
| Persian alternatives | Dorna2 (Part AI), Maral, PersianMind, Hormoz-8B | Evaluated when Persian-generation quality demands a dedicated model |

Model quality is measured, not assumed: candidates run against the evaluation harness (Section 12) before promotion.

---

## 11. Retrieval design

### 11.1 The problem

Arabic text is unstable at the string level:

- **Morphology**: one root yields many surface forms (الوضوء، يتوضأ، توضّأ، وضوؤهما) — exact-token matching treats them as unrelated words.
- **Diacritics and orthography**: tashkeel presence/absence, hamza/alef variants (أ إ ء آ), ta marbuta vs ha (ة/ه), alef maqsura vs ya (ى/ي), tatweel, Persian vs Arabic keyboard letters (ی/ي، ک/ك), and digits (١٢٣ / ۱۲۳ / 123) — the last critical because citation integrity depends on matching hadith and page numbers exactly.
- Digitized editions vary in all of these conventions.

### 11.2 The stack: hybrid dense + sparse with normalization

1. **Arabic normalization pass** (applied identically to corpus at index time and to queries at search time): Unicode normalization → strip tashkeel and tatweel → unify hamza/alef variants → unify ى→ي and ة→ه → unify Persian/Arabic keyboard letters → unify digit forms. Light stemming/lemmatization with guard lists to avoid merging distinct juristic terms that share a root.
2. **Sparse retrieval** (BM25): precision on exact strings — narrator names, hadith numbers, rare juristic terms, page references.
3. **Dense retrieval** (embeddings): semantic matching across morphology, synonyms, and cross-language queries (e.g., a Persian question retrieving Arabic passages).
4. **Fusion**: reciprocal-rank fusion or weighted score fusion; weights tuned on the evaluation harness.
5. **Display rule**: normalized forms are for matching only. Users always see the original diacritized text (Section 7.2 rule 3).

The two engines fail in opposite ways — dense recovers what sparse misses (morphology, paraphrase, fa→ar); sparse recovers what dense misses (exact names, numbers, rare terms). Neither alone is acceptable for this domain.

### 11.3 Known edge cases (tracked)

Narrator names arriving as Latin transliterations ("ibn abi umayr") from the English interface require transliteration-aware matching on the sparse side.

---

## 12. Evaluation

### 12.1 Gold set

A curated set of real questions, each with the passages a competent scholar would expect returned. Tiers:

1. **Exact-quote queries** (gold is unambiguous)
2. **Concept queries** (need jurist validation)
3. **Adversarial queries** (typos, mixed fa/ar, misspelled narrator names, partial hadith phrases — the tier that catches retrieval failures)

### 12.2 Role division (who does what)

| Task | Owner |
|---|---|
| Collecting real questions (consented, anonymized) | Project owner and network (hawza contacts) |
| Recruiting 1–3 jurist validators | Project owner |
| Drafting seed question sets (~100, three tiers, labeled hypotheses) | AI collaborator |
| Annotation tooling (review UI, gold-set versioning) | AI collaborator |
| Validating gold labels | **Jurist validators — the decisive role** |
| Metrics: recall@k, MRR, nDCG; CI regression runs | AI collaborator |
| Error analysis (automated clustering + substantive judgment) | Both, with jurist authority on substance |

### 12.3 Circularity rule

The party that drafts gold labels may never be the sole authority over them. AI-drafted labels are hypotheses for jurist approval, never ground truth. Without jurist sign-off the evaluation proves nothing.

### 12.4 Cadence

Gold v1 (≈100 questions) frozen after first validation round; GitHub Actions runs it on every change to retrieval code or corpus; grows 100 → 300 → 500 as consented, anonymized demo queries replace synthetic drafts.

---

## 13. Ingestion pipeline

Offline batch jobs (Python), per work:

1. Acquire digital text; record provenance and license in the source registry.
2. Pin the printed edition (Section 4.3).
3. **Structure-aware chunking**: chunk boundaries follow the book's own structure (Kitab → Bab → Mas'alah → hadith). Naive paragraph chunking would silently break hadith-level citation.
4. Normalization for the index (Section 11.2 step 1); original text preserved verbatim for display.
5. Embedding (Arabic-capable embedding model; candidates evaluated on the harness).
6. Checksum per canonical text; write to PostgreSQL + pgvector with full citation metadata attached to every chunk.

---

## 14. Roadmap

| Version | Content | Editions |
|---|---|---|
| **v0.1** | Chat + hadith search + full-chain citations; one audience mode; ar/fa UI; evaluation harness live from day one; seed gold set drafted | E1 |
| **v0.2** | Three audience modes; analytical dictionary; structured pro/contra with ikhtilaf scope rules enforced | E1 |
| **v0.3** | Rijal lookup; topic browser; English interface | E1 |
| **v1.0** | First stable releases; voice input (fa/ar) + printed-page OCR begin; E2 distribution | E1 + E2 |
| **Beyond** | Manuscript OCR; further-development features; E3 Offline distribution | E1 + E2 + E3 |

The disclaimer policy review (Section 1.2) is scheduled at the v1.0 checkpoint.

---

## 15. Risk register

| # | Risk | Mitigation |
|---|---|---|
| 1 | Vercel deliverability/suspension (E1) | Portability rule 7.2(1); E1 disposable by design; E2/E3 have no Vercel dependency |
| 2 | Corpus licensing/provenance | Registry fields from day one (Section 4.3); review digitization terms before ingestion |
| 3 | Hadith-number divergence across printed editions | Edition-pinned citations (Section 4.3) |
| 4 | Arabic morphology/diacritics in retrieval | Hybrid dense+sparse + normalization (Section 11); measured on real hawza queries |
| 5 | Citation accuracy | Citation verifier gate (Section 7.2 rule 4) + gold set + jurist review loop |
| 6 | Sacred-text integrity | Checksums per canonical text (Sections 4.3, 13) |

---

## 16. Decision log

Chronological record of every material decision, including superseded ones. **Status: Final** = current specification; **Superseded** = kept for history.

| ID | Decision | Status |
|---|---|---|
| D-01 | Audience: three selectable modes — Jurist / Scholar in training / Beginner student; Arabic source always shown with gloss, never replaced | Final |
| D-02 | Corpus limited to core hadith (Four Books + Wasa'il + Mustadrak) | Superseded by D-09 |
| D-03 | Authority logic: source-based, comparative; marja opinions only as evidence for mashhur / shuhra / ijma'; no specific marja as criterion; no taqlidi view | Final |
| D-04 | Ikhtilaf scope: Imami + four Sunni madhhabs, used only for breadth-required proofs and only as Shia scholarship itself cites them | Final |
| D-05 | Language: sources ar primary / fa secondary; interface fa, ar, en all first-class | Final |
| D-06 | No prominent "not a fatwa" disclaimer; neither following nor opposing external rulings (Dar al-Ifta et al.); positioning = research assistant | Final for early versions; review checkpoint at v1.0 |
| D-07 | Citation: full chain by default (work, volume, page, hadith number); summary attribution only on same-turn request | Final |
| D-08 | Deployment: hybrid, self-hosted open-weight LLM (not US API); vector index in-region | Superseded by D-13 (editions model generalizes it) |
| D-09 | Corpus: all five layers (core hadith, wider Imami, lexical dictionaries, rijal, usul) + extensibility requirement; modern risalahs + contemporary issues layer added | Final |
| D-10 | Features: the six in Section 6, committed; further features deferred to "further development" | Final |
| D-11 | Input: text only in demo/early versions; voice, printed-page OCR, manuscript OCR in later versions after several stable releases | Final |
| D-12 | Disclaimer policy deferred; revisit at v1.0 (Open Item O-1) | Final |
| D-13 | Editions model: fully local is not a migration but a parallel release (E1/E2/E3 = compose profiles + config + feature flags on one codebase); "component locations are config" rule | Final |
| D-14 | Start with GitHub (all editions, permanent) + Vercel (E1 only, disposable); GitHub Copilot excluded (license scope) | Final |
| D-15 | pgvector for v1; Qdrant documented scale-out path | Final |
| D-16 | Models: Jais 3 (Arabic primary) + Qwen3-8B (trilingual interface) behind OpenAI-compatible contract; candidates measured on the harness before promotion | Final |
| D-17 | Evaluation: gold set with jurist validators as authority; circularity rule; CI regression from day one | Final |
| D-18 | Fully local (E3) ships in the "Beyond" phase as another edition, not a migration | Final |
| D-19 | Classical fiqh layer (L8): mutun & shuruh of fiqh al-istidlali added to the corpus scope (owner directive 2026-12-20); first work al-Rawdha al-Bahiyya (Sharh al-Lum'a) — Kitab al-Tahara wudu section as a quotation-scale fixture with a matn/sharh-aware parser | Final |

---

## 17. Open items

| ID | Item | Trigger |
|---|---|---|
| O-1 | Finalize disclaimer policy (Section 1.2) | v1.0 checkpoint |
| O-2 | License review of each digitization source before ingestion | Before each ingestion batch |
| O-3 | Recruit 1–3 jurist validators | Before gold-set validation round 1 |
| O-4 | Region-accessible GPU provider selection for E1 inference | Before v0.1 deployment |
| O-5 | Trademark/domain check for the name "Jurista" (Romance-language word for jurist; similar marks exist in legal-tech spaces) | Before public launch |
| O-6 | Persian dedicated-model decision (Section 10) | After v0.1 harness results |

---

## 18. References

Research sources consulted during the design phase:

1. Dar al-Ifta (Egypt), fatwa on using AI applications to obtain fatwas — https://www.dar-alifta.org/en/fatwa/details/22255/using-ai-applications-to-obtain-fatwas
2. Ahmed, S. (2024), "A Literature-Based Assessment On How AI Impacts the Role of the Muftī", *Journal for Islamic Studies* — https://unisapressjournals.co.za/index.php/JIS/article/view/14400
3. Middle East Forum, "Who Controls the Fatwa in the AI Age?" — https://www.meforum.org/mef-observer/who-controls-the-fatwa-in-the-ai-age
4. Al-Islam.org, "The Shia Rebuts", Q28: sources of Shi'i jurisprudence — https://al-islam.org/shia-rebuts-sayyid-rida-husayni-nasab/question-28-what-are-sources-shii-jurisprudence-fiqh
5. Wikishia, "Four Books" — https://en.wikishia.net/view/Four_Books
6. Wikipedia, "The Four Books" — https://en.wikipedia.org/wiki/The_Four_Books
7. Wikipedia, "Tahrir al-Wasilah" — https://en.wikipedia.org/wiki/Tahrir_al-Wasilah
8. Sistani.org, Islamic Laws (official Risalah) — https://www.sistani.org/english/book/48
9. Wikipedia, "Taj al-'Arus min Jawahir al-Qamus" — https://en.wikipedia.org/wiki/Taj_al-%27Arus_min_Jawahir_al-Qamus
10. Qaf.ai, Lisan al-Arab (digitized) — https://qaf.ai/books/lisan-al-arab
11. Wikipedia, "Al-Allama al-Hilli" (Tadhkirat al-Fuqaha) — https://en.wikipedia.org/wiki/Al-Allama_al-Hilli
12. OpenAI, supported countries and territories — https://help.openai.com/en/articles/7947663-chatgpt-and-openai-api-supported-countries-and-territories
13. OFAC, sanctions programs and country information — https://ofac.treasury.gov/sanctions-programs-and-country-information
14. GitHub Docs, "GitHub and Trade Controls" — https://docs.github.com/en/site-policy/other-site-policies/github-and-trade-controls
15. The Verge (2021-01-05), "GitHub says it will now operate in Iran after receiving sanction exemption" — https://www.theverge.com/2021/1/5/22215588/github-iran-sanction-exemption-license-granted-us-treasury-microsoft
16. GitHub community discussion #47732 (Copilot excluded from the Iran license) — https://github.com/orgs/community/discussions/47732
17. Vercel discussion #5891 (deliverability from Iran) — https://github.com/vercel/vercel/discussions/5891
18. Cerebras, "Jais: a New Pinnacle in Open Arabic NLP" — https://www.cerebras.ai/blog/jais-a-new-pinnacle-in-open-arabic-nlp
19. PromptQuorum (2026), "Best Arabic Local LLMs: Jais, Falcon & Running Arabic AI On-Premise" — https://www.promptquorum.com/local-llms/best-arabic-local-llms-2026
20. Kalvium Labs (2026), "pgvector vs Pinecone vs Qdrant vs Weaviate" — https://www.kalviumlabs.ai/blog/vector-databases-compared-pgvector-pinecone-qdrant-weaviate
21. TigerData, "pgvector vs. Qdrant" — https://www.tigerdata.com/blog/pgvector-vs-qdrant
22. Awesome-Persian-LLM (resource index) — https://github.com/MohammadHeydari/Awesome-Persian-LLM

---

*End of document. Jurista Architecture Document v1.0.0 — maintained in this repository; changes require a new entry in the decision log.*
