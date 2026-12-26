CREATE TABLE oq_site (
    collection TEXT NOT NULL,
    name TEXT NOT NULL,
    lat DOUBLE PRECISION NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lon DOUBLE PRECISION NOT NULL CHECK (lon BETWEEN -180 AND 180),
    geom geometry(Point,4326) GENERATED ALWAYS AS
         (ST_SetSRID(ST_MakePoint(lon,lat),4326)) STORED,
    PRIMARY KEY (collection,name)
);
CREATE INDEX oq_site_geom ON oq_site USING GIST(geom);
