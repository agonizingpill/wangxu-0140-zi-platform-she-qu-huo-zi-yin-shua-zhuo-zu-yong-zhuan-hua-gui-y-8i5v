-- Current offer-model and immutable revision evidence.
CREATE TABLE promotion_models (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    revision INTEGER NOT NULL DEFAULT 1
        CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0
        CHECK (withdrawn IN (0, 1)),
    channel TEXT NOT NULL CHECK (channel IN ('public', 'members')),
    prior_click INTEGER NOT NULL CHECK (prior_click BETWEEN 1 AND 1000),
    prior_no_click INTEGER NOT NULL CHECK (prior_no_click BETWEEN 1 AND 1000),
    prior_rent INTEGER NOT NULL CHECK (prior_rent BETWEEN 1 AND 1000),
    prior_no_rent INTEGER NOT NULL CHECK (prior_no_rent BETWEEN 1 AND 1000),
    horizon INTEGER NOT NULL CHECK (horizon BETWEEN 1 AND 10000),
    minimum_views INTEGER NOT NULL CHECK (minimum_views BETWEEN 1 AND 1000)
);
CREATE INDEX promotion_models_lookup
    ON promotion_models (channel, withdrawn, code);
CREATE TABLE promotion_models_revisions (
    code TEXT NOT NULL
        REFERENCES promotion_models(code),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL
        CHECK (actor_role IN ('admin','operator','viewer')),
    action TEXT NOT NULL
        CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);
CREATE TRIGGER promotion_models_revision_increments
BEFORE UPDATE ON promotion_models
FOR EACH ROW
WHEN NEW.revision <> OLD.revision + 1 OR NEW.code <> OLD.code
BEGIN
    SELECT RAISE(ABORT, 'invalid revision step');
END;
CREATE TRIGGER promotion_models_no_restore_on_update
BEFORE UPDATE ON promotion_models
FOR EACH ROW
WHEN OLD.withdrawn = 1
BEGIN
    SELECT RAISE(ABORT, 'withdrawn references are read-only');
END;
