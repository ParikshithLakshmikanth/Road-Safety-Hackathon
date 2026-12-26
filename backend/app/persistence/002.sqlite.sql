CREATE TABLE oq_site (
    collection TEXT NOT NULL,
    name TEXT NOT NULL,
    lat DOUBLE PRECISION NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lon DOUBLE PRECISION NOT NULL CHECK (lon BETWEEN -180 AND 180),
    PRIMARY KEY (collection,name)
);
CREATE INDEX oq_site_bounds ON oq_site(collection,lat,lon);
