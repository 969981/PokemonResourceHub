PRAGMA foreign_keys = ON;
BEGIN;
CREATE TABLE game_family (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE game_release (
 id TEXT PRIMARY KEY, game_id TEXT NOT NULL REFERENCES game_family(id),
 edition TEXT NOT NULL, platform TEXT NOT NULL, region TEXT NOT NULL,
 revision TEXT NOT NULL, dlc TEXT NOT NULL DEFAULT '',
 UNIQUE(game_id, edition, platform, region, revision, dlc)
);
CREATE TABLE source (
 id TEXT PRIMARY KEY, uri TEXT NOT NULL, revision TEXT NOT NULL,
 license_status TEXT NOT NULL DEFAULT 'unknown' CHECK(license_status IN ('unknown','allowed','restricted')),
 UNIQUE(uri, revision)
);
CREATE TABLE evidence (
 id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES source(id),
 locator TEXT NOT NULL, method TEXT NOT NULL, notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE entity (
 id TEXT PRIMARY KEY, kind TEXT NOT NULL, canonical_key TEXT NOT NULL,
 UNIQUE(kind,canonical_key)
);
CREATE TABLE native_mapping (
 release_id TEXT NOT NULL REFERENCES game_release(id), namespace TEXT NOT NULL,
 native_id TEXT NOT NULL, entity_id TEXT NOT NULL REFERENCES entity(id),
 evidence_id TEXT NOT NULL REFERENCES evidence(id),
 status TEXT NOT NULL CHECK(status IN ('verified','inferred','conflict')),
 PRIMARY KEY(release_id,namespace,native_id,entity_id)
);
CREATE TABLE asset (
 sha256 TEXT PRIMARY KEY CHECK(length(sha256)=64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
 byte_size INTEGER NOT NULL CHECK(byte_size>=0),
 width INTEGER CHECK(width>0), height INTEGER CHECK(height>0),
 media_type TEXT NOT NULL, storage_path TEXT NOT NULL
);
CREATE TABLE asset_origin (
 id TEXT PRIMARY KEY, sha256 TEXT NOT NULL REFERENCES asset(sha256),
 source_id TEXT NOT NULL REFERENCES source(id), original_path TEXT NOT NULL,
 native_locator TEXT NOT NULL DEFAULT '',
 UNIQUE(sha256,source_id,original_path,native_locator)
);
CREATE TABLE asset_derivation (
 child_sha256 TEXT NOT NULL REFERENCES asset(sha256),
 parent_sha256 TEXT NOT NULL REFERENCES asset(sha256),
 tool_revision TEXT NOT NULL, parameters TEXT NOT NULL,
 CHECK(child_sha256<>parent_sha256),
 PRIMARY KEY(child_sha256,parent_sha256,tool_revision,parameters)
);
CREATE TABLE resource_mapping (
 id TEXT PRIMARY KEY, release_id TEXT REFERENCES game_release(id),
 entity_id TEXT NOT NULL REFERENCES entity(id), usage TEXT NOT NULL,
 variant_key TEXT NOT NULL, origin_id TEXT NOT NULL REFERENCES asset_origin(id),
 evidence_id TEXT NOT NULL REFERENCES evidence(id),
 status TEXT NOT NULL CHECK(status IN ('verified','inferred','conflict'))
);
CREATE INDEX resource_lookup ON resource_mapping(release_id,entity_id,usage,variant_key);
CREATE INDEX resource_reverse ON resource_mapping(origin_id);
CREATE TABLE pkhex_alias (
 source_id TEXT NOT NULL REFERENCES source(id), project TEXT NOT NULL,
 resource_key TEXT NOT NULL, origin_id TEXT NOT NULL REFERENCES asset_origin(id),
 PRIMARY KEY(source_id,project,resource_key)
);
CREATE TABLE audit_issue (
 id INTEGER PRIMARY KEY, source_id TEXT REFERENCES source(id),
 kind TEXT NOT NULL, locator TEXT NOT NULL, detail TEXT NOT NULL
);
PRAGMA user_version=1;
COMMIT;
