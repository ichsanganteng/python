# Dynamic Product Discovery

## What changed
- Job detail now derives product-search queries from the detected job needs.
- It presents direct live search links to Google Shopping, Tokopedia, and Shopee.
- Local catalog recommendations remain intact and are shown alongside external discovery.
- Added Data Analyst / BI role mapping and expanded IT support role/skill signals.

## Important limitation
This implementation does not scrape or ingest external marketplace results into product cards.
It opens live search results on provider sites. Automatic structured product retrieval requires
an approved marketplace API or a separately configured search API and credentials. The app
does not fabricate product names, prices, stock, images, or specifications.

## Apply
Extract this ZIP over the existing VoiceJob AI project, preserving the existing database files.
Run `python -m pytest tests/test_product_discovery.py -q`, then `streamlit run app/main.py`.
