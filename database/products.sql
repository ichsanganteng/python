CREATE TABLE IF NOT EXISTS products (
    source_id TEXT NOT NULL,
    source_product_id TEXT NOT NULL,
    product_name TEXT NOT NULL,
    marketplace TEXT NOT NULL,
    category TEXT,
    brand TEXT,
    price REAL CHECK (price IS NULL OR price > 0),
    currency TEXT,
    description TEXT,
    specifications TEXT,
    product_url TEXT,
    canonical_url TEXT UNIQUE,
    image_url TEXT,
    scraped_at TEXT,
    source_record TEXT NOT NULL,
    PRIMARY KEY (source_id, source_product_id)
);
