CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;

CREATE INDEX IF NOT EXISTS idx_route_segments_geom
ON route_segments USING GIST (geom);

CREATE INDEX IF NOT EXISTS idx_dump_sites_geom
ON dump_sites USING GIST (geom);

CREATE INDEX IF NOT EXISTS idx_gps_positions_assignment
ON gps_positions (assignment_id, created_at);

CREATE INDEX IF NOT EXISTS idx_collection_zones_geom
ON collection_zones USING GIST (geom);
