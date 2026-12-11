-- Current desk-rental and immutable revision evidence.
CREATE TABLE table_bookings (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    offer TEXT NOT NULL REFERENCES desk_offers(code) CHECK (length(offer) BETWEEN 1 AND 500),
    anon TEXT NOT NULL CHECK (length(anon) BETWEEN 1 AND 500),
    confirmed_at INTEGER NOT NULL CHECK (confirmed_at BETWEEN 0 AND 10000000),
    state TEXT NOT NULL CHECK (state IN ('confirmed', 'completed', 'refunded')),
    receipt TEXT NOT NULL UNIQUE CHECK (length(receipt) BETWEEN 1 AND 500),
    stamp TEXT NOT NULL CHECK (length(stamp) BETWEEN 1 AND 500)
);
CREATE INDEX table_bookings_lookup
    ON table_bookings (offer, withdrawn, code);
CREATE TABLE table_bookings_revisions (
    code TEXT NOT NULL
        REFERENCES table_bookings(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER table_bookings_revision_increments
BEFORE UPDATE ON table_bookings
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER table_bookings_no_restore_on_update
BEFORE UPDATE ON table_bookings
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
