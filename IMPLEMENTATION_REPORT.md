# SchemeSathi implementation report

Reviewed the handoff and the project at `3b912a4`. This branch retains Flutter, FastAPI, PyMongo, Atlas configuration, Clerk and the separate updater. [Setup and restart instructions](README.md) cover both services, tests and the optional local model.

## Audit and changes

| Area | Before | Result and files |
| --- | --- | --- |
| Startup and storage | Existing API, forms, worker and MongoDB collections. Database settings diverged and a successful web response did not prove database access. | Shared configuration in `schemesathi_backend/database.py`, explicit connection timeouts, redacted failures and a separate ping in `main.py`. Local MongoDB verified. Atlas access remains unverified. |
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
- `/eligibility/check` and `/eligibility/recommendations` accept an explicit profile or evaluate the session owner's profile. Incomplete evidence produces uncertainty. Unreviewed candidates stay private.
- `/users/sync` needs a signed session. `/profile`, `/profiles/me`, `/submit`, `/submissions`, `/documents/checklist`, `/notifications` and `/upcoming-milestones` are owner-scoped. `/documents/preview` evaluates supplied fields without saving them.
- Reviewer operations under `/admin/schemes` support candidate submission, pending review, rule extraction and review decisions. See the [review workflow](README.md#catalogue-and-review).
- The app provides guidance. It does not verify identity documents, issue cards, file applications or obtain an authority's decision. Application status entries are personal records.

## Verification on Windows

| Check | Observed result |
| --- | --- |
| Python 3.10, `python -m pip check` and Python module compilation | Passed. Installed user-level setuptools 81 to satisfy the installed Torch dependency. No virtual environment used. |
| `python -m pytest -q --tb=short` | 32 passed. One Starlette warning about the TestClient HTTPX dependency. The initial suite had 18 passes and two failures. Legacy checks now exercise current behavior. |
| `flutter analyze --no-pub` | No issues. |
| `flutter test --no-pub --reporter expanded` | Five passed covering empty results, unsupported claims, guest session reuse, readiness and completion of the draft and review flow. Flutter HTTP responses are simulated in these tests. |
| `flutter build web --no-pub --no-web-resources-cdn --no-wasm-dry-run` | Passed with Flutter 3.47.6 and Dart 3.13.5. |
| Local service and browser checks | Frontend returned HTTP 200, API schema loaded, database ping succeeded and the catalogue reported zero public entries. Guest onboarding reached step two with unanswered fields and no browser console errors. |
| Local inference | Local FLAN-T5-small returned a matching span from a synthetic passage. Model loading warned about separate checkpoint embedding weights. The full passage remained visible in the response. |

Backend tests use temporary MongoDB databases, synthetic records, local signing keys and controlled source responses. They cover profile ownership, edits, validation, database failures, nested rules, boundaries, state matching, ranking, conditional publication, changed evidence and withdrawal. The live catalogue received no fixtures.

## Release dependencies and remaining limits

1. **Atlas and existing data** — No Atlas credentials were present. The running development instance uses an explicit loopback MongoDB URI. No Atlas data was changed. Verify DNS, network access, permissions, indexes and an authorized profile round trip in staging. Review existing records before rollout. Records lacking publication approval will disappear from public results until reviewed.
2. **Real content** — No live source was approved. Configure authorized reviewers and verify the meaning, currency and completeness of each source, including application windows and any exceptions. A hash or exact quote cannot establish semantic correctness. Direct HTTPS sources under `.gov.in` and `.nic.in` are supported. Scanned PDFs without extractable text, redirects and other domains need separate review. Schedule evidence rechecks. The live scraper and Redis integration were not exercised.
3. **Authentication and devices** — Live Clerk Google login, physical Android, iOS and desktop builds were not tested. Windows blocked desktop plugin symlinks during `flutter pub get`. Downloaded packages sufficed for the web build and tests. Check device accessibility, screen sizes and remaining translations before release.
4. **Operations** — Alerts are in-app. The rate limiter is per API process. Guest access depends on the local session token, with no cross-device recovery. Plan retention, account recovery and shared rate limiting for production. Catalogue-wide scoring and the local model have not been load-tested.
