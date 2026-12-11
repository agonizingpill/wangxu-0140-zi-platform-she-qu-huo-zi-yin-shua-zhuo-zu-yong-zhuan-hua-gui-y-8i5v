-- Current desk-offer and immutable revision evidence.
CREATE TABLE desk_offers (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    table_code TEXT NOT NULL REFERENCES press_tables(code) CHECK (length(table_code) BETWEEN 1 AND 500),
    channel TEXT NOT NULL CHECK (channel IN ('public', 'members')),
    starts INTEGER NOT NULL CHECK (starts BETWEEN 0 AND 10000000),
    duration INTEGER NOT NULL CHECK (duration BETWEEN 1 AND 360),
    stock INTEGER NOT NULL CHECK (stock BETWEEN 1 AND 20),
    placement TEXT NOT NULL CHECK (length(placement) BETWEEN 1 AND 500)
);
CREATE INDEX desk_offers_lookup
    ON desk_offers (table_code, withdrawn, code);
CREATE TABLE desk_offers_revisions (
    code TEXT NOT NULL
        REFERENCES desk_offers(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER desk_offers_revision_increments
BEFORE UPDATE ON desk_offers
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER desk_offers_no_restore_on_update
BEFORE UPDATE ON desk_offers
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
