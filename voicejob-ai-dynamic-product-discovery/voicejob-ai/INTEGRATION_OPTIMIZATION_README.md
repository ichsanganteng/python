# VoiceJob AI — integrated optimized package

This package combines the VoiceJob AI project with the Stage 2 product-scraper integration patch.

## Size optimization
The bundled Faster-Whisper `small` model weights (`model.bin`, approximately 461 MB)
were excluded to reduce the ZIP size. The existing application code is configured to
download the model automatically into `models/` when speech recognition first loads.
The first speech-recognition startup therefore requires an internet connection and
will download the model (roughly the same size). If you already have the model cache,
you can copy it into the project's `models/` folder.

SQLite database files were preserved. Temporary SQLite `-shm` and `-wal` sidecar
files were excluded; SQLite recreates them as needed.

## Apply / run
1. Extract this ZIP to a normal writable folder.
2. Open PowerShell in the extracted `voicejob-ai` folder.
3. Install dependencies: `python -m pip install -r requirements.txt`
4. Set `TECH_SCRAPER_ROOT` to the actual extracted Tech Scraper source folder, e.g.
   `$env:TECH_SCRAPER_ROOT = "E:\path\to\tech_scraper_v4_1"`
5. Run the project's existing startup script/command (see README.md).

## Important validation note
The Stage 2 bridge tests were validated using a fixture SQLite database. A real live
scrape has not yet been run against the user's Tech Scraper installation. Verify the
Tech Scraper path, CLI arguments, and output database location before relying on live
product scraping. Keep a backup of the original project and database.
