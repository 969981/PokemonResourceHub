PRAGMA foreign_keys=ON;
BEGIN;
CREATE TABLE catalog_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE catalog_source(id TEXT PRIMARY KEY,version TEXT NOT NULL,revision TEXT NOT NULL,prefix TEXT NOT NULL UNIQUE);
CREATE TABLE content_asset(
 sha256 TEXT PRIMARY KEY CHECK(length(sha256)=64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
 byte_size INTEGER NOT NULL CHECK(byte_size>=0),
 width INTEGER CHECK(width>0),height INTEGER CHECK(height>0)
);
CREATE TABLE asset_file(
 id INTEGER PRIMARY KEY,source_id TEXT NOT NULL REFERENCES catalog_source(id),
 relative_path TEXT NOT NULL UNIQUE,source_path TEXT NOT NULL,
 sha256 TEXT NOT NULL REFERENCES content_asset(sha256),
 category TEXT NOT NULL,usage TEXT NOT NULL,status TEXT NOT NULL,
 UNIQUE(source_id,source_path),UNIQUE(source_id,id)
);
CREATE TABLE resource_lookup(
 id INTEGER PRIMARY KEY,source_id TEXT NOT NULL REFERENCES catalog_source(id),
 namespace TEXT NOT NULL,kind TEXT NOT NULL,business_key TEXT NOT NULL,variant TEXT NOT NULL,
 file_id INTEGER NOT NULL,status TEXT NOT NULL,evidence TEXT NOT NULL,metadata TEXT NOT NULL,
 FOREIGN KEY(source_id,file_id) REFERENCES asset_file(source_id,id),
 UNIQUE(source_id,namespace,kind,business_key,variant,file_id)
);
CREATE INDEX resource_lookup_exact ON resource_lookup(source_id,namespace,kind,business_key,variant);
CREATE INDEX asset_reverse ON asset_file(sha256);
CREATE INDEX lookup_reverse ON resource_lookup(file_id);
CREATE VIEW resolved_resource AS
 SELECT l.source_id,s.version,s.revision,l.namespace,l.kind,l.business_key,l.variant,l.status AS mapping_status,
 l.evidence,l.metadata,f.relative_path,f.source_path,f.category,f.usage,f.status AS file_status,
 a.sha256,a.byte_size,a.width,a.height
 FROM resource_lookup l JOIN asset_file f ON f.id=l.file_id
 JOIN content_asset a ON a.sha256=f.sha256 JOIN catalog_source s ON s.id=l.source_id;
PRAGMA user_version=2;
COMMIT;
