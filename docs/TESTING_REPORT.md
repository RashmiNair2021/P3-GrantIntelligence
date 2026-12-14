# P3 – Testing and Validation Report

**Date:** 14 Dec 2026 · **Environment:** Python 3.13, Linux, CPU only, no Ollama/Whisper/IndicTrans2 (free-hosting configuration)
**Result:** 52 automated tests passed, 0 failed (`python -m pytest -q`).

## Scope versus the requirement checklist

| Requirement | How verified | Result |
|---|---|---|
| Expired grants excluded from active results | `test_expired_grants_excluded_from_active`, `test_expired_call_is_red`, `test_eight_ideas` (asserts every active rec is active on the test date) | ✅ |
| Missing eligibility information never invented | `test_unknown_info_is_yellow_not_invented`, `test_missing_info_not_invented`, `test_validation_removes_unsupported_values` | ✅ |
| Deadline extensions processed | `test_deadline_extension_wins`, `test_poultry_ranked_first_and_semantic` (corrigendum moved the deadline from +40 to +55 days), `test_change_detection_messages` | ✅ |
| Duplicates removed, annual editions kept | `test_dedup_merges_same_call_not_editions`, `test_dedup_by_scheme_id_and_hash` | ✅ |
| Research-only grants categorised | `test_academic_only_never_direct_for_startup`, `test_research_only_grant_categorised` | ✅ |
| Unverified calls labelled | `test_expired_excluded_and_unknown_needs_verification`, `test_rolling_requires_verification_timestamp`, `test_no_extracted_criteria_is_grey` | ✅ |
| High relevance never overrides failed eligibility | `test_failed_mandatory_is_red_and_never_overridden_by_relevance` | ✅ |
| Robots, login and CAPTCHA respected | `test_dst_listing_and_robots`, `test_login_and_captcha_pages_not_bypassed` | ✅ |
| PDF extraction with page numbers, OCR on scanned pages | `test_digital_pdf_extraction_pages_and_tables`, `test_scanned_pdf_ocr`, `test_extraction_has_page_references` | ✅ |
| Prompt injection from documents | `test_prompt_injection_neutralised` | ✅ |
| Multilingual queries (en, hi, mr, ml, ta) and code-mixing | `test_multilingual_queries[...]`, `test_code_mixed_detection` | ✅ (glossary fallback; see limits) |
| API, authentication, admin RBAC, input validation | `test_api_flow`, `test_auth_and_admin_rbac`, `test_input_validation` | ✅ |
| Exports include required fields | `test_exports` (generation date, startup summary, findings, official sources, last verified, demo label) | ✅ |
| Notification duplicate prevention | `test_reminders_and_dedup_notifications` | ✅ |
| Empty database / source failures handled | Home shows an "empty database" notice; scraper failures are logged per source without crashing (`run_source` try/except, `test_login_and_captcha_pages_not_bypassed`) | ✅ |
| Mobile responsiveness | Headless Chrome at 390×844 (`docs/screenshots/01_home_mobile.png`) plus desktop captures of all 9 pages | ✅ visual check |
| Official links functional | **Not verifiable here.** Government sites were unreachable from the build sandbox. Run `scripts/verify_sources.py` after deployment. | ⚠️ pending |
| Production deployment / works with laptop off | **Not performed.** No GitHub or cloud credentials were available. Steps are in README. | ⚠️ pending |
| Real audio transcription (Whisper) | **Not performed.** Model downloads were blocked. Browser speech path built; server path implemented and feature-flagged. | ⚠️ pending |

## Recommendation relevance – the 8 required ideas (demonstration data, test date 14 Dec 2026)

| Idea | Detected domains (top 4) | Stage | Top verified-active match (eligibility, relevance) | Other sections |
|---|---|---|---|---|
| poultry | Artificial Intelligence, Computer Vision, Animal Healthcare, Data Analytics | Working Prototype | Call for Proposals 2026: AgriTech and Animal  (YELLOW, 95), Biotech Ignition Seed Support 2026 (YELLOW, 30) | – |
| waste | Waste Management, Computer Vision, Smart Cities, Environment | Working Prototype | None → “No verified active funding opportunities…” + alert offer | recently closed: Smart Cities Waste and Public Safety Innov (RED, 52) |
| sanitary | Women's Health & Hygiene, Internet of Things, Fintech, Digital Public Infrastructure | Working Prototype | Women Health and Hygiene Innovation Grant 202 (YELLOW, 82), Call for Proposals 2026: AgriTech and Animal  (YELLOW, 36) | recently closed: Smart Cities Waste and Public Safety Innov (RED, 31) |
| drone | Artificial Intelligence, Agriculture, Healthcare, Drones | – | Call for Proposals 2026: AgriTech and Animal  (YELLOW, 60), Biotech Ignition Seed Support 2026 (YELLOW, 49) | – |
| crowd | Computer Vision, Public Safety, Artificial Intelligence, Data Analytics | – | None → “No verified active funding opportunities…” + alert offer | recently closed: Smart Cities Waste and Public Safety Innov (RED, 63) |
| biotech | Biotechnology, Healthcare, Life Sciences, Medical Devices | Proof of Concept | Biotech Ignition Seed Support 2026 (YELLOW, 67), Call for Proposals 2026: AgriTech and Animal  (YELLOW, 33) | – |
| energy | Renewable Energy, Energy Storage, Clean Technology | MVP | Clean Energy and Battery Storage Challenge 20 (YELLOW, 76) | – |
| robotics | Robotics, Manufacturing, Industry 4.0 | – | None → “No verified active funding opportunities…” + alert offer | upcoming: Robotics and Industry 4.0 Prototype Fund 2 (ORANGE, 76) |

Observations:
* Conceptual matching works. The poultry idea is expanded to Animal Healthcare, Agritech and Precision Agriculture, and matches the
  AgriTech/Animal Health call (relevance 95) even though the call never says "poultry disease detection".
* When only off-sector calls exist (waste, crowd counting, robotics), P3 shows no misleading top pick. It shows the
  "No verified active funding opportunities…" message and the alert sign-up, and lists the relevant call under Recently Closed or Upcoming.
* Every match is YELLOW for the bare text descriptions because registration and DPIIT status were not stated, so the engine asks
  rather than assumes. Answering the follow-up questions moves results to GREEN, ORANGE or RED.

## Automated test list
### `test_api_exports.py` – 5 passed
- ✅ `test_api_flow`
- ✅ `test_auth_and_admin_rbac`
- ✅ `test_input_validation`
- ✅ `test_exports`
- ✅ `test_reminders_and_dedup_notifications`
### `test_eligibility.py` – 9 passed
- ✅ `test_green_when_all_verified`
- ✅ `test_unknown_info_is_yellow_not_invented`
- ✅ `test_conditional_is_orange`
- ✅ `test_failed_mandatory_is_red_and_never_overridden_by_relevance`
- ✅ `test_expired_call_is_red`
- ✅ `test_geography_mismatch_red`
- ✅ `test_academic_only_never_direct_for_startup`
- ✅ `test_no_extracted_criteria_is_grey`
- ✅ `test_unknown_relevance_inputs_reduce_coverage`
### `test_pipeline.py` – 21 passed
- ✅ `test_eight_ideas[poultry]`
- ✅ `test_eight_ideas[waste]`
- ✅ `test_eight_ideas[sanitary]`
- ✅ `test_eight_ideas[drone]`
- ✅ `test_eight_ideas[crowd]`
- ✅ `test_eight_ideas[biotech]`
- ✅ `test_eight_ideas[energy]`
- ✅ `test_eight_ideas[robotics]`
- ✅ `test_poultry_ranked_first_and_semantic`
- ✅ `test_expired_grants_excluded_from_active`
- ✅ `test_research_only_grant_categorised`
- ✅ `test_upcoming_section`
- ✅ `test_extraction_has_page_references`
- ✅ `test_missing_info_not_invented`
- ✅ `test_profile_extraction_fields`
- ✅ `test_multilingual_queries[en-We are building drones for crop monitoring with a working prototype.-Drones]`
- ✅ `test_multilingual_queries[hi-\u0939\u092e \u0915\u0902\u092a\u094d\u092f\u0942\u091f\u0930 \u0935\u093f\u091c\u093c\u0928 \u0938\u0947 \u0920\u094b\u0938 \u0915\u091a\u0930\u0947 \u0915\u094b \u0905\u0932\u0917 \u0915\u0930\u0928\u0947 \u0935\u093e\u0932\u0940 \u092e\u0936\u0940\u0928 \u092c\u0928\u093e \u0930\u0939\u0947 \u0939\u0948\u0902\u0964 \u092a\u094d\u0930\u094b\u091f\u094b\u091f\u093e\u0907\u092a \u0939\u0948 \u0914\u0930 30 \u0932\u093e\u0916 \u0930\u0941\u092a\u092f\u0947 \u091a\u093e\u0939\u093f\u090f\u0964-Waste Management]`
- ✅ `test_multilingual_queries[mr-\u0906\u092e\u094d\u0939\u0940 \u0915\u0943\u0924\u094d\u0930\u093f\u092e \u092c\u0941\u0926\u094d\u0927\u093f\u092e\u0924\u094d\u0924\u0947\u0935\u0930 \u0906\u0927\u093e\u0930\u093f\u0924 \u0915\u094b\u0902\u092c\u0921\u094d\u092f\u093e\u0902\u091a\u094d\u092f\u093e \u0906\u091c\u093e\u0930 \u0913\u0933\u0916\u0923\u093e\u0930\u0940 \u092a\u094d\u0930\u0923\u093e\u0932\u0940 \u0935\u093f\u0915\u0938\u093f\u0924 \u0915\u0930\u0924 \u0906\u0939\u094b\u0924. \u092a\u094d\u0930\u094b\u091f\u094b\u091f\u093e\u0907\u092a \u0924\u092f\u093e\u0930 \u0906\u0939\u0947.-Animal Healthcare]`
- ✅ `test_multilingual_queries[ml-\u0d1e\u0d19\u0d4d\u0d19\u0d7e \u0d15\u0d4b\u0d34\u0d3f \u0d30\u0d4b\u0d17\u0d02 \u0d15\u0d23\u0d4d\u0d1f\u0d46\u0d24\u0d4d\u0d24\u0d3e\u0d7b \u0d15\u0d4d\u0d2f\u0d3e\u0d2e\u0d31 \u0d09\u0d2a\u0d2f\u0d4b\u0d17\u0d3f\u0d15\u0d4d\u0d15\u0d41\u0d28\u0d4d\u0d28 \u0d0e\u0d10 \u0d38\u0d02\u0d35\u0d3f\u0d27\u0d3e\u0d28\u0d02 \u0d35\u0d3f\u0d15\u0d38\u0d3f\u0d2a\u0d4d\u0d2a\u0d3f\u0d15\u0d4d\u0d15\u0d41\u0d28\u0d4d\u0d28\u0d41.-Animal Healthcare]`
- ✅ `test_multilingual_queries[ta-\u0ba8\u0bbe\u0b99\u0bcd\u0b95\u0bb3\u0bcd \u0bb5\u0bbf\u0bb5\u0b9a\u0bbe\u0baf\u0bae\u0bcd \u0b95\u0ba3\u0bcd\u0b95\u0bbe\u0ba3\u0bbf\u0baa\u0bcd\u0baa\u0bc1\u0b95\u0bcd\u0b95\u0bbe\u0ba9 \u0b9f\u0bcd\u0bb0\u0bcb\u0ba9\u0bcd \u0b85\u0bae\u0bc8\u0baa\u0bcd\u0baa\u0bc8 \u0b89\u0bb0\u0bc1\u0bb5\u0bbe\u0b95\u0bcd\u0b95\u0bc1\u0b95\u0bbf\u0bb1\u0bcb\u0bae\u0bcd. \u0bae\u0bc1\u0ba9\u0bcd\u0bae\u0bbe\u0ba4\u0bbf\u0bb0\u0bbf \u0ba4\u0baf\u0bbe\u0bb0\u0bbe\u0b95 \u0b89\u0bb3\u0bcd\u0bb3\u0ba4\u0bc1.-Drones]`
- ✅ `test_code_mixed_detection`
### `test_processing.py` – 12 passed
- ✅ `test_date_formats`
- ✅ `test_deadline_extension_wins`
- ✅ `test_expired_excluded_and_unknown_needs_verification`
- ✅ `test_rolling_requires_verification_timestamp`
- ✅ `test_withdrawn_and_rolling_cues`
- ✅ `test_amount_parsing`
- ✅ `test_validation_removes_unsupported_values`
- ✅ `test_prompt_injection_neutralised`
- ✅ `test_dedup_merges_same_call_not_editions`
- ✅ `test_dedup_by_scheme_id_and_hash`
- ✅ `test_canonical_url_and_title`
- ✅ `test_change_detection_messages`
### `test_scrapers_extractors.py` – 5 passed
- ✅ `test_dst_listing_and_robots`
- ✅ `test_login_and_captcha_pages_not_bypassed`
- ✅ `test_anrf_and_dbt_parsers`
- ✅ `test_digital_pdf_extraction_pages_and_tables`
- ✅ `test_scanned_pdf_ocr`
