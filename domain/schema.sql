-- Current print-table and immutable revision evidence.
CREATE TABLE press_tables (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    room TEXT NOT NULL CHECK (room IN ('east', 'west')),
    stations INTEGER NOT NULL CHECK (stations BETWEEN 1 AND 20),
    opens INTEGER NOT NULL CHECK (opens BETWEEN 0 AND 10000000),
    closes INTEGER NOT NULL CHECK (closes BETWEEN 1 AND 10000000),
    maintenance INTEGER NOT NULL CHECK (maintenance IN (0, 1)),
    specialty TEXT NOT NULL CHECK (specialty IN ('ticket', 'card', 'poster'))
);
CREATE INDEX press_tables_lookup
    ON press_tables (room, withdrawn, code);
CREATE TABLE press_tables_revisions (
    code TEXT NOT NULL
        REFERENCES press_tables(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER press_tables_revision_increments
BEFORE UPDATE ON press_tables
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER press_tables_no_restore_on_update
BEFORE UPDATE ON press_tables
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
