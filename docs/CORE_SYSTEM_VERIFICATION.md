# VoiceJob AI core system verification

## Findings and fixes

- **Import.** The base configuration already recognized `Electronics`. A stored alias deletion could suppress that built-in alias, causing the importer to reject rows that otherwise matched legacy categories. The regression test uses the old persisted deletion format. Resetting an override now restores the built-in alias, and deleting a custom alias removes the custom entry. The supplied catalog had no such override when inspected.
- **Taxonomy.** The source files mix broad category names, subcategory spellings, and older field names. The registry now recognizes all 13 category labels and 80 distinct nonblank subcategory labels found across 209,655 rows in the combined workbook. An alias supplies a classification hint. Products with insufficient or conflicting evidence can be accepted uncategorized. Standalone processors, RAM, and graphics cards have their own taxonomy leaves alongside the existing categories.
- **Data integrity.** The importer previews without writing to the catalog, identifies duplicate rows by identity and canonical URL, identifies an existing URL owned by another product, and keeps the original URL separate from its deduplication key. It preserves the raw price, seller information, and extra scraping fields in `source_record`. Existing records are skipped by default in Admin Data and the CLI.
- **Recommendation.** The application already queried `data/products.db`. It discarded complementary vacancy rules for recognized roles and capped uncategorized candidates before checking their specifications. The existing catalog had 25,017 products, of which 24,939 were uncategorized. The recommender now uses the role’s computer tiers with complementary vacancy rules and checks relevant older candidates. CPU benchmarks, RAM, SSD capacity, and dedicated GPU memory require listing evidence. Networking and peripheral matching checks the function of the listing, including managed-switch evidence.
- **Original links.** The card uses its stored product URL, including the source query string, and excludes known browse routes and placeholders from the link button. Products without a usable URL can still be matched using local catalog evidence. Brand, seller, marketplace, image, and specification fields come from the catalog or provider response.
- **Live diagnostics.** The shared error handling had combined HTTP 401 with HTTP 403. Live now distinguishes authentication, forbidden access, timeout, rate limiting, empty responses, and missing configuration. A fresh successful response containing products is required for the provider to appear in the success list. The two modes use independent product sources.

## Import and database evidence

The original XLSX files came from `Teknologi-20261204T122214Z-1-001.zip`. The combined CSV test used a systematic sample of 25,000 of the 95,697 `Electronics` rows from `gabungan_produk_teknologi.xlsx`.

| Input, 25,000 rows each | Inserted | Rejected | Duplicates in file | Existing URL conflicts | Valid rows without a mapped category |
| --- | ---: | ---: | ---: | ---: | ---: |
| `products_20261202_204249.xlsx` | 25,000 | 0 | 0 | 0 | 16,041 |
| `Data_products_20261202_141508.xlsx` | 24,945 | 1 | 0 | 54 | 17,024 |
| `products_20261202_221551.xlsx` | 24,998 | 0 | 0 | 2 | 21,318 |
| Combined workbook CSV sample | 24,933 | 0 | 38 | 29 | 16,794 |

Each run started with a fresh SQLite copy of the 25,017-row catalog. The rejected row was line 12,409 in `Data_products_20261202_141508.xlsx`, where `product_name` was blank. Each retry inserted zero rows. `PRAGMA integrity_check` returned `ok` for every copy, and `foreign_key_check` returned zero rows. A row-for-row comparison against each backup verified the original rows, and each inserted record was checked against its staged product fields and source metadata. Both application database SHA-256 checksums matched their baselines. The existing schema was used throughout.

The computer workbook also imported all 25,000 rows into a fresh copy with an older stored `Electronics` alias deletion. That copy had 50,017 rows after import and passed `PRAGMA integrity_check`.

The combined workbook audit found these category and subcategory values. Four category groups also contained rows with a blank subcategory.

| Legacy category | Observed nonblank subcategories |
| --- | --- |
| Automotive | Braking & Suspension, Commercial Vehicles, Engine Parts, Motorcycles, Off-road Vehicles, Passenger Cars, Tires & Wheels, Transmission Systems, Vehicle Modification |
| CCTV & Video Surveillance | Analog CCTV, DVR, IP Camera, NVR, PTZ Camera, Thermal Camera |
| Computer & Laptop | Desktop & PC, Laptop & Notebook, Laptop Business, Laptop Consumer, Laptop Gaming, Mini PC, Workstation Desktop |
| Cybersecurity & Network Defense | Cloud & Application Security, Data & Encryption, Endpoint Protection, Identity & Access Management (IAM), Security Operations |
| Drone & Anti-Drone Technology | Autonomous Security, Counter-UAS (Anti-Drone) |
| Electronics | Cameras & Photography, Computer Components, Computing Devices, Home Appliances, Mobile Devices, Navigation Devices, Printing Equipment, Smart Home & IoT, Storage Devices, Telecommunication Devices |
| Emergency, Communication & Safety | Emergency Communication, Environmental & Hazard Sensors, Guard Tour & Tracking |
| IoT & Smart Home | Industrial IoT & Automation, IoT & Smart Home, IoT Gateways & Edge Devices, Microcontrollers & Development Boards, Sensors & Detectors, Smart Home Devices, Smart Metering & Energy Monitoring, Wireless & RF Modules |
| Networking Equipment | Kabel, Transceiver & Fiber Optic, Router & Access Point, Switch & Network Appliance, firewall, modem, switch |
| Physical Access & Entrance Control | Intercom & Visitor Management, Key & Asset Management, Pedestrian Barriers, Vehicle Barriers |
| Screening & Threat Detection | Trace & Substance Detection, Under-Vehicle Inspection, X-Ray & Metal Detection |
| Security | Access Control, Biometric Security, CCTV & Video Surveillance, Electronic Locking System |
| Security & Surveillance | Biometric access, CCTV & Surveillance, Electronic lock, Fire detection, Intrusion alarm, Monitoring infrastructure, Network firewall, Perimeter security, RFID access control, Thermal camera, Vehicle security, alarm, biometric |

## Recommendation and listing evidence

The Streamlit workflow searched the real vacancy database in Offline mode, selected **Network Engineer F5** (`kalibrr-264047`), displayed Minimum and Standard requirements, and rendered four product cards. Each link exactly matched its SQLite product URL. A second Python process reran the same Streamlit workflow with the same persisted database and got the same four cards and links. Both sessions ran with HTTP requests disabled.

The four archived listings qualified as Partial Match. The laptop listings lacked evidence needed to verify the full hardware tier. The network switch and firewall matched supporting functions. Regression tests with documented listing specifications verified Minimum Match, Standard Match, and Partial Match independently. The archived **IT Support Project Base Jakarta**, **Freelance Graphic Designer**, and **Software Engineer** vacancies also returned four recommendations each against the imported copy.

Public URL checks confirmed HTTP 200, matching product metadata, and product-detail canonical URLs for all four Tokopedia cards. One request timed out and succeeded on retry. The Plaza IT listing returned HTTP 200 and structured metadata for the [Acer Aspire Lite 14](https://www.plazait.co.id/product/acer-aspire-lite-14-al14-53m-36gd-core-i3-1315u-intel-uhd-graphics-light-silver).

## Live provider results

| Provider | Fresh result on 2026-12-24 |
| --- | --- |
| Plaza IT | Public robots.txt and the permitted laptop catalog were reachable. One uncached search fetched 10 products, and 2 passed the tested recommendation filter. The reported HTTP 403 did not recur on this request. |
| Tokopedia | The partner-feed URL/token configuration was absent or incomplete. The provider made zero feed requests. Public product-link checks were separate from the feed. |
| Google Shopping via SerpAPI | API key configuration was missing. The provider made zero requests. |
| Google Shopping via Serper.dev | API key configuration was missing. The provider made zero requests. |
| eBay Browse API | OAuth client configuration was missing. The provider made zero requests. |

Regression tests exercised HTTP 401, HTTP 403, timeouts, rate limiting, an empty provider response, and the absence of an Offline fallback. Verification was performed against public routes allowed by robots.txt and the configured provider rate limits.

The full suite passed **350 tests** with `python -m pytest -q`.

## Files modified

- Import and taxonomy — `config/product_categories.yaml`, `src/products/categories.py`, `src/products/classification.py`, `src/products/dataset_import.py`, `src/products/importer.py`, `src/products/normalization.py`, `scripts/import_products.py`, `app/pages/admin_data.py`, `docs/PRODUCT_DATA_SCHEMA.md`.
- Offline matching and cards — `src/database/roles.py`, `src/products/hardware.py`, `src/products/recommendation.py`, `src/products/repository.py`, `src/products/service.py`, `app/components/job_detail.py`.
- Live diagnostics — `src/scraper/http_client.py`, `src/products/live/base.py`, `src/products/live/ebay_browse.py`, `src/products/live/serpapi_shopping.py`, `src/products/live/serper_shopping.py`, `src/products/live/service.py`, `src/products/live/tokopedia.py`.
- Regression coverage — `tests/test_additive_product_taxonomy.py`, `tests/test_dataset_import.py`, `tests/test_job_hardware.py`, `tests/test_live_products.py`, `tests/test_product_categories.py`, `tests/test_tokopedia_provider.py`.
- Verification report — `docs/CORE_SYSTEM_VERIFICATION.md`.

## Remaining constraints

- Verified hardware tiers require values absent from most of the archived listings. The source files also contain inconsistent brand labels and some missing or expired image URLs.
- The verification imports were written to isolated copies. The application catalog still contains its original listings, so coverage for computer-heavy vacancies depends on adding the appropriate product files.
- The four credential-dependent providers require valid configuration before their search endpoints can be verified.
