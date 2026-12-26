CREATE TABLE oq_incident (
    incident TEXT PRIMARY KEY NOT NULL,
    credential TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 0),
    snapshot TEXT NOT NULL
);
CREATE TABLE oq_event (
    incident TEXT NOT NULL REFERENCES oq_incident(incident),
    revision INTEGER NOT NULL CHECK (revision >= 0),
    idem TEXT NOT NULL,
    command TEXT NOT NULL,
    snapshot TEXT NOT NULL,
    utc TEXT NOT NULL,
    PRIMARY KEY (incident,revision),
    UNIQUE (incident,idem)
);
CREATE TABLE oq_claim (
    incident TEXT PRIMARY KEY NOT NULL REFERENCES oq_incident(incident),
    scope TEXT NOT NULL,
    unit TEXT NOT NULL,
    UNIQUE (scope,unit)
);
