# SchemeSathi implementation report

Reviewed the handoff and the project at `3b912a4`. This branch retains Flutter, FastAPI, PyMongo, Atlas configuration, Clerk and the separate updater. [Setup and restart instructions](README.md) cover both services, tests and the optional local model.

## Audit and changes

| Area | Before | Result and files |
| --- | --- | --- |
| Startup and storage | Existing API, forms, worker and MongoDB collections. Database settings diverged and a successful web response did not prove database access. | Shared configuration in `schemesathi_backend/database.py`, explicit connection timeouts, redacted failures and a separate ping in `main.py`. Verified Atlas reads, profile writes and reviewed publication. Integration tests use isolated MongoDB databases. |
| Profiles and authentication | Partial. Clerk and profile persistence existed. Caller-supplied identities, development bypasses and unscoped reads could expose data. Web sign-in could lead to an Android-only path. | `auth_security.py`, `user_profile_service.py`, `form.py`, `lib/auth/auth.dart` and `lib/citizen_form/form_service.dart` now bind requests to signed sessions or random guest credentials. Reviewer routes require allowlisted Clerk identities. |
| Citizen form | Existing multi-step UI included assumptions about unanswered fields. Draft, optional answers and successful guest submission were incomplete. | `lib/citizen_form/form.dart` supports saving and resuming, reviewing, editing, optional sensitive answers and a server-generated document preview. Profile updates and form submission use the same owner record. |
| Eligibility | The engine and extractor existed. Nested alternatives, unknown answers, income ranges and document handling could produce misleading decisions. | `eligibility_engine.py` and `main.py` evaluate structured conditions, keep readiness and the application window separate and rank evaluated results within outcome groups. Scheme follow-up answers can be checked without modifying the full profile. |
| Discovery and publication | Partial scraper, search and review endpoints. Unpublished records and client-generated matches could reach public views. | `scraper.py`, `scheme_updater_worker.py` and `main.py` handle pending candidates, stable keys on slug-preserving renames, source changes, reviewer decisions, revisions and withdrawals. New document services and schemes share the publication path. Flutter home, category and scheme screens use the API. |
| Evidence and local model | No enforced condition-to-passage verification or grounded question flow. | `evidence.py` verifies quoted HTML or PDF text and binds citations to reviewed rules, documents, jurisdiction, content and revision. It rejects mismatched evidence and supports source rechecks. Question answering retrieves the best matching reviewed passage by word overlap. FLAN-T5 can highlight an exact substring. Only Python rules decide the guidance outcome. |
| Citizen tools | Saved records, reminders, readiness and scheme detail interactions were incomplete or used placeholders. | `lib/schemes/guidance.dart`, `lib/profile/profile_page.dart` and `lib/home/home_page.dart` connect bookmarks, personal application notes, checklists, in-app notifications, age milestones and personal dates. Land records appear when a reviewed requirement calls for them. |
| Language and accessibility | Language preferences existed. Many screens were English-only. | Core navigation and outcome explanations support English, Hindi, Marathi, Bengali, Gujarati and Tamil. Other controls and detailed reasons still include English. Quoted source text retains the original wording. |

Flutter paths above are relative to `schemesathi_app`. Python files are under `schemesathi_backend`.

## API coverage

- Public catalogue routes include `/schemes`, `/schemes/latest`, `/schemes/count`, `/schemes/states`, `/schemes/categories`, scheme details, rules and the scheme-specific `/ask` route.
- `/eligibility/check` and `/eligibility/recommendations` accept an explicit profile or evaluate the session owner's profile. Incomplete evidence produces uncertainty. Directory-only entries cannot generate eligibility decisions. Unverified records stay private.
- `/users/sync` needs a signed session. `/profile`, `/profiles/me`, `/submit`, `/submissions`, `/documents/checklist`, `/notifications` and `/upcoming-milestones` are owner-scoped. `/documents/preview` evaluates supplied fields without saving them.
- Reviewer operations under `/admin/schemes` support candidate submission, pending review, rule extraction and review decisions. See the [review workflow](README.md#catalogue-and-review).
- The app provides guidance. It does not verify identity documents, issue cards, file applications or obtain an authority's decision. Application status entries are personal records.

## Verification on Windows

| Check | Observed result |
| --- | --- |
| Python 3.10, `python -m pip check` and Python module compilation | Passed. Installed user-level setuptools 81 to satisfy the installed Torch dependency. No virtual environment used. |
| `python -m pytest -q --tb=short` | 60 passed. One Starlette warning about the TestClient HTTPX dependency. The initial suite had 18 passes and two failures. Legacy checks now exercise current behavior. |
| `flutter analyze --no-pub` | No issues. |
| `flutter test --no-pub --reporter expanded` | Ten passed covering listing scope, pagination, stale searches, empty results, unsupported claims, guest session reuse, scoped follow-up answers, readiness and completion of the draft and review flow. Flutter HTTP responses are simulated in these tests. |
| `flutter build web --no-pub --no-web-resources-cdn --no-wasm-dry-run` | Passed with Flutter 3.47.6 and Dart 3.13.5. |
| Local service and browser checks | The first Atlas-backed catalogue showed nine reviewed entries. The expanded API returned 271 unique visible records. The guest form, document preview, save, recommendations and follow-up refresh succeeded in the browser. |
| Local inference | Local FLAN-T5-small returned a matching span from a synthetic passage. The live assistant returned an exact published excerpt with the matching citation in local mode. Model loading warned about separate checkpoint embedding weights. The full passage remained visible in the response. |

Backend tests use temporary MongoDB databases, synthetic records, local signing keys and controlled source responses. They cover profile ownership, edits, validation, database failures, nested rules, boundaries, state matching, ranking, conditional publication, changed evidence and withdrawal. The live catalogue received no fixtures.

## Live verification on 17 December 2026

The backend connected to the configured Atlas database. Eight existing candidates retained their IDs and a new rural employment entry was imported. The nine published entries carry 38 passages from 11 official URLs. The review used an explicitly labelled Codex database operator session. This was a source comparison and rules check, without independent human sign-off. Nothing in the client embeds this set of schemes.

| Published scope | Sources checked |
| --- | --- |
| Basic bank account and pension savings | [Jan Dhan](https://pmjdy.gov.in/scheme), [Atal Pension FAQ](https://financialservices.gov.in/atal-pension-yojana), [Gazette amendment](https://egazette.gov.in/WriteReadData/2022/238023.pdf), [pension features](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/may/doc202558551701.pdf) |
| Life and accident insurance | [PMJJBY rules](https://jansuraksha.gov.in/Files/PMJJBY/English/Rules.pdf), [PMSBY rules](https://jansuraksha.gov.in/Files/PMSBY/English/Rules.pdf) |
| Old age, widow and family benefit | [Ministry of Rural Development announcement](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2323266&lang=1&reg=1), [programme details](https://www.pib.gov.in/PressNoteDetails.aspx?ModuleId=3&NoteId=155928&lang=1&reg=3) |
| Unorganised worker pension | [Eligibility and documents](https://www.pib.gov.in/Pressreleaseshare.aspx?PRID=2108082&lang=2&reg=48), [2026 update](https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2293891&lang=2&reg=48) |
| Rural employment | [Government FAQ on the Viksit Bharat–G RAM G Act](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2259712&lang=1&reg=1) |

The live API test created a random guest session, previewed documents, submitted the profile, checked Atlas persistence, reloaded it and verified isolation from a second guest. All nine schemes were evaluated. Saving an affirmative follow-up changed an incomplete result to a likely match. A negative answer changed it to conditions unmet. Clearing it restored uncertainty. All six date-of-birth prompts accepted a full date. The test removed its temporary profile and submission. The browser test used a separate temporary guest and verified the same ranking change, then its records were removed as well.

## Automated verification of the remaining 4,793 records

The 17 December run checked 1,528 independent government URLs. It obtained usable text from 642 pages or PDFs. The verifier matched **262 distinct directory entries** to 107 sources on 77 government hosts, including 32 PDF matches. Sources included [DBT Bharat](https://dbtbharat.gov.in/central-scheme/list), [Goa MSME](https://msme.goa.gov.in/Home/state-government-Schemes), [MahaDBT](https://mahadbt.maharashtra.gov.in/Home/Index) and [Haryana's social security directory](https://sewa.haryana.gov.in/social-security-pension-schemes/). The initial myScheme page scan was stopped and its results were excluded. [myScheme terms](https://search.myscheme.gov.in/terms-of-use) require express written authorization for automated page access.

| Result | Records |
| --- | ---: |
| Official listing published in Atlas | 262 |
| No independent link and no corroborating directory match | 2,165 |
| Independent links unavailable or unreadable | 1,100 |
| No sufficiently specific title match | 1,099 |
| Duplicate national or directory record | 97 |
| Short or ambiguous title | 66 |
| Dated or retired title | 4 |
| Total | 4,793 |

Atlas reported 262 modifications and zero conflicting updates. The API returned **271 distinct records** across three pages, 118 central and 153 state entries. Every new listing's URL, text or directory entry, and source digest matched its local snapshot. Search, counts, source details, category and state filters were checked. The Flutter browser test displayed 271 records, found one result for “Krishi Rinn” and showed its government host, date, official text, PDF page and guidance limits. The running web build uses a BACKEND_URL override at http://127.0.0.1:8002 because port 8001 already had the previous API process. A live recommendation request evaluated only the nine records with reviewed rules. No scheme lists were embedded in either client or server.

The new records confirm a name on an official site. Historical references are possible. The app labels this limited scope and points to the source. These 262 records still require rule review. The other 4,531 candidates remain hidden. Additional government links, approved feeds or official exports can expand coverage. See [automated directory verification](README.md#automated-directory-verification) for reruns and report locations.

## Release dependencies and remaining limits

1. **Catalogue coverage** — Only the nine fully reviewed records contribute to recommendations. Other candidates need jurisdiction, eligibility, document, link and currency checks. Direct HTTPS sources under `.gov.in` and `.nic.in` are supported. Scanned PDFs without extractable text, redirects and other domains need separate review.
2. **Review interval** — The nine reviewed entries use a 30-day evidence window through 16 January 2027. Directory listings independently expire 30 days after retrieval. That is a review deadline, independent of scheme deadlines. Refresh the evidence before expiry. The source checker detects changes and cannot extend approval. The live scraper and Redis integration were not exercised.
3. **Authentication and devices** — Live Clerk Google login, physical Android, iOS and desktop builds were not tested. Windows blocked desktop plugin symlinks during `flutter pub get`. Downloaded packages sufficed for the web build and tests. Check device accessibility, screen sizes and remaining translations before release.
4. **Operations** — Alerts are in-app. The rate limiter is per API process. Guest access depends on the local session token, with no cross-device recovery. Plan retention, account recovery and shared rate limiting for production. Catalogue-wide scoring and the local model have not been load-tested.
