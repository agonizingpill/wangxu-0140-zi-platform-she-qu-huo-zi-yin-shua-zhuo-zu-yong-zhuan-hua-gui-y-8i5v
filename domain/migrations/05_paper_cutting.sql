-- 按桌卡与日期登记的两份导流走法，以及纸行只接一刀的裁纸单。
-- 走法（route）是父记录，每个触点（surface）一行估计；走法一经登记即作为
-- 当天估计证据，不做修订。裁纸单下刀张数固定，领队准信晚到时只补登最终
-- 走法，不改已下刀的张数。
CREATE TABLE paper_plan_routes (
    offer TEXT NOT NULL
        REFERENCES desk_offers(code)
        CHECK (length(offer) BETWEEN 1 AND 500),
    day TEXT NOT NULL
        CHECK (day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    plan_code TEXT NOT NULL
        CHECK (length(plan_code) BETWEEN 1 AND 60),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (offer, day, plan_code)
);
CREATE TABLE paper_plan_surfaces (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    offer TEXT NOT NULL
        CHECK (length(offer) BETWEEN 1 AND 500),
    day TEXT NOT NULL
        CHECK (day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    plan_code TEXT NOT NULL
        CHECK (length(plan_code) BETWEEN 1 AND 60),
    surface TEXT NOT NULL
        CHECK (length(surface) BETWEEN 1 AND 60),
    expected_views INTEGER NOT NULL
        CHECK (expected_views BETWEEN 1 AND 1000000),
    rate REAL NOT NULL
        CHECK (rate BETWEEN 0 AND 1),
    needed_sheets INTEGER NOT NULL
        CHECK (needed_sheets BETWEEN 0 AND 1000000),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (offer, day, plan_code, surface),
    FOREIGN KEY (offer, day, plan_code)
        REFERENCES paper_plan_routes (offer, day, plan_code)
);
CREATE INDEX paper_plan_surfaces_lookup
    ON paper_plan_surfaces (offer, day, plan_code);
CREATE TABLE paper_cutting_orders (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    offer TEXT NOT NULL
        CHECK (length(offer) BETWEEN 1 AND 500),
    day TEXT NOT NULL
        CHECK (day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    selected_batch INTEGER NOT NULL
        CHECK (selected_batch BETWEEN 1 AND 1000000),
    allowed_batches TEXT NOT NULL,
    chosen_plan TEXT
        CHECK (chosen_plan IS NULL OR length(chosen_plan) BETWEEN 1 AND 60),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finalized_at TEXT,
    UNIQUE (offer, day),
    FOREIGN KEY (offer, day, chosen_plan)
        REFERENCES paper_plan_routes (offer, day, plan_code)
);
CREATE INDEX paper_cutting_orders_lookup
    ON paper_cutting_orders (offer, day);
