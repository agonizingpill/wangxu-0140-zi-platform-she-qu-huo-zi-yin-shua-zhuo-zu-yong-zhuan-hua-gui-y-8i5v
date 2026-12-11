-- Current offer-view and immutable revision evidence.
CREATE TABLE offer_views (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    offer TEXT NOT NULL REFERENCES desk_offers(code) CHECK (length(offer) BETWEEN 1 AND 500),
    anon TEXT NOT NULL CHECK (length(anon) BETWEEN 1 AND 500),
    seen_at INTEGER NOT NULL CHECK (seen_at BETWEEN 0 AND 10000000),
    clicked_at INTEGER NOT NULL CHECK (clicked_at BETWEEN 0 AND 10000000),
    consented INTEGER NOT NULL CHECK (consented IN (0, 1)),
    surface TEXT NOT NULL CHECK (length(surface) BETWEEN 1 AND 500),
    batch_key TEXT NOT NULL UNIQUE CHECK (length(batch_key) BETWEEN 1 AND 500)
);
CREATE INDEX offer_views_lookup
    ON offer_views (offer, withdrawn, code);
CREATE TABLE offer_views_revisions (
    code TEXT NOT NULL
        REFERENCES offer_views(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER offer_views_revision_increments
BEFORE UPDATE ON offer_views
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER offer_views_no_restore_on_update
BEFORE UPDATE ON offer_views
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
