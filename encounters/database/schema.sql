PRAGMA foreign_keys=ON;
PRAGMA user_version=8;
CREATE TABLE source (
 id INTEGER PRIMARY KEY, game TEXT NOT NULL, edition TEXT NOT NULL,
 layer TEXT NOT NULL CHECK(layer IN ('native','reference','mapping_evidence','derived_catalog','native_generated')),
 repository TEXT NOT NULL, revision TEXT NOT NULL, path TEXT NOT NULL,
 git_blob TEXT NOT NULL, bytes INTEGER NOT NULL CHECK(bytes>=0),
 sha256 TEXT NOT NULL, UNIQUE(repository,revision,path)
);
CREATE TABLE area (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 source_index INTEGER NOT NULL, native_zone_hex TEXT,
 native_zone_label TEXT, native_area TEXT, native_description TEXT,
 location_candidate INTEGER, reference_location INTEGER,
 mapping_status TEXT NOT NULL, zone_evidence_id INTEGER REFERENCES source(id),
 debug_evidence_id INTEGER REFERENCES source(id), text_evidence_id INTEGER REFERENCES source(id),
 raw_json TEXT NOT NULL CHECK(json_valid(raw_json)),
 UNIQUE(source_id,source_index)
);
CREATE TABLE encounter_group (
 id INTEGER PRIMARY KEY, area_id INTEGER NOT NULL REFERENCES area(id),
 method TEXT NOT NULL, native_spawn_allowed INTEGER, native_spawn_count_max INTEGER,
 native_spawn_duration INTEGER, native_encounter_rate INTEGER,
 native_level_min INTEGER, native_level_max INTEGER, native_probability_total INTEGER,
 reference_slot_type INTEGER, reference_reserved INTEGER,
 crossover_to1 INTEGER, crossover_to2 INTEGER,
 UNIQUE(area_id,method)
);
CREATE TABLE slot (
 id INTEGER PRIMARY KEY, group_id INTEGER NOT NULL REFERENCES encounter_group(id),
 source_index INTEGER NOT NULL, native_species INTEGER, native_form INTEGER,
 reference_species INTEGER, reference_form INTEGER,
 level_min INTEGER, level_max INTEGER, probability INTEGER,
 crossover_flags INTEGER, reserved_bit10 INTEGER,
 evidence_status TEXT NOT NULL,
 CHECK((native_species IS NULL) != (reference_species IS NULL)),
 UNIQUE(group_id,source_index)
);
CREATE TABLE event (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 source_index INTEGER NOT NULL, kind TEXT NOT NULL,
 native_species INTEGER NOT NULL, native_form INTEGER NOT NULL,
 level INTEGER NOT NULL, event_hash_hex TEXT NOT NULL,
 properties_json TEXT NOT NULL CHECK(json_valid(properties_json)),
 raw_hex TEXT NOT NULL, evidence_status TEXT NOT NULL,
 UNIQUE(source_id,source_index)
);
CREATE INDEX slot_native_species ON slot(native_species,native_form);
CREATE INDEX slot_reference_species ON slot(reference_species,reference_form);
CREATE INDEX area_location_candidate ON area(location_candidate);
CREATE INDEX area_reference_location ON area(reference_location);
CREATE VIEW reference_location_slots AS
 SELECT a.reference_location AS location, s.id AS slot_id, 0 AS crossover_bit
 FROM slot s JOIN encounter_group g ON g.id=s.group_id JOIN area a ON a.id=g.area_id
 WHERE a.reference_location IS NOT NULL
 UNION ALL
 SELECT g.crossover_to1,s.id,1 FROM slot s JOIN encounter_group g ON g.id=s.group_id
 WHERE g.crossover_to1>0 AND (s.crossover_flags & 1)!=0
 UNION ALL
 SELECT g.crossover_to2,s.id,2 FROM slot s JOIN encounter_group g ON g.id=s.group_id
 WHERE g.crossover_to2>0 AND (s.crossover_flags & 2)!=0;

CREATE TABLE catalog_record (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 source_group INTEGER NOT NULL, source_index INTEGER NOT NULL,
 kind TEXT NOT NULL, native_id TEXT, native_dev_no INTEGER,
 native_species INTEGER, native_form INTEGER, national_species_candidate INTEGER,
 level_min INTEGER, level_max INTEGER, category TEXT,
 native_record_id INTEGER REFERENCES catalog_record(id),
 evidence_status TEXT NOT NULL, properties_json TEXT NOT NULL CHECK(json_valid(properties_json)),
 UNIQUE(source_id,source_group,source_index)
);
CREATE INDEX catalog_dev ON catalog_record(native_dev_no,native_form);
CREATE INDEX catalog_species_candidate ON catalog_record(national_species_candidate,native_form);

CREATE TABLE za_spawner (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 source_group INTEGER NOT NULL, source_index INTEGER NOT NULL, native_id TEXT NOT NULL,
 condition_count INTEGER NOT NULL, ui_condition_count INTEGER NOT NULL,
 properties_json TEXT NOT NULL CHECK(json_valid(properties_json)),
 UNIQUE(source_id,source_group,source_index), UNIQUE(source_id,native_id)
);
CREATE TABLE za_transform (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 source_group INTEGER NOT NULL, source_index INTEGER NOT NULL, native_name TEXT NOT NULL,
 position_hex TEXT, rotation_hex TEXT, attach_enabled INTEGER NOT NULL,
 UNIQUE(source_id,source_group,source_index)
);
CREATE TABLE za_target (
 id INTEGER PRIMARY KEY, spawner_id INTEGER NOT NULL REFERENCES za_spawner(id),
 target_index INTEGER NOT NULL, encounter_native_id TEXT NOT NULL,
 encounter_record_id INTEGER REFERENCES catalog_record(id),
 weight INTEGER NOT NULL, max_count INTEGER NOT NULL, additional_level INTEGER NOT NULL,
 time_raw INTEGER NOT NULL, weather_raw INTEGER NOT NULL,
 condition_count INTEGER NOT NULL, ui_condition_count INTEGER NOT NULL,
 properties_json TEXT NOT NULL CHECK(json_valid(properties_json)),
 UNIQUE(spawner_id,target_index)
);
CREATE TABLE za_dimension_ref (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 source_group INTEGER NOT NULL, source_index INTEGER NOT NULL,
 rank_index INTEGER NOT NULL, pattern_index INTEGER NOT NULL, target_index INTEGER NOT NULL,
 dimension_type INTEGER NOT NULL, rank_raw INTEGER NOT NULL, pattern_raw INTEGER NOT NULL,
 pattern_weight INTEGER NOT NULL, weight INTEGER NOT NULL,
 spawner_native_id TEXT NOT NULL, spawner_id INTEGER REFERENCES za_spawner(id),
 UNIQUE(source_id,source_group,source_index,rank_index,pattern_index,target_index)
);
CREATE INDEX za_target_encounter ON za_target(encounter_record_id);
CREATE INDEX za_dimension_spawner ON za_dimension_ref(spawner_id);
CREATE INDEX za_transform_name ON za_transform(native_name);

CREATE TABLE pkl_record (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 kind TEXT NOT NULL, area_index INTEGER, slot_index INTEGER, record_index INTEGER NOT NULL,
 species_national INTEGER NOT NULL, form_raw INTEGER NOT NULL,
 level_min INTEGER NOT NULL, level_max INTEGER NOT NULL,
 properties_json TEXT NOT NULL CHECK(json_valid(properties_json)),
 UNIQUE(source_id,record_index)
);
CREATE TABLE generation_evidence (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL UNIQUE REFERENCES source(id),
 proof_scope TEXT NOT NULL, proof_json TEXT NOT NULL CHECK(json_valid(proof_json))
);
CREATE INDEX pkl_species ON pkl_record(species_national,form_raw);

-- Only the explicit reference namespace is eligible for this national-ID view.
-- No native or generated layer is promoted to verified legality.
CREATE VIEW reference_encounter_index AS
 SELECT 'slot' AS record_table, sl.id AS record_id, src.id AS source_id,
 src.game, src.edition, g.method AS kind, sl.reference_species AS species_national,
 sl.reference_form AS form_raw, sl.level_min, sl.level_max
 FROM slot sl JOIN encounter_group g ON g.id=sl.group_id
 JOIN area a ON a.id=g.area_id JOIN source src ON src.id=a.source_id
 WHERE src.layer='reference' AND sl.reference_species IS NOT NULL
 UNION ALL
 SELECT 'pkl_record', p.id, src.id, src.game, src.edition, p.kind,
 p.species_national,p.form_raw,p.level_min,p.level_max
 FROM pkl_record p JOIN source src ON src.id=p.source_id
 WHERE src.layer='reference';

CREATE VIEW reference_species_index AS
 SELECT * FROM reference_encounter_index WHERE species_national>0;

-- BDSP native-only tables: no reference location or interpreted runtime probability.
CREATE TABLE bdsp_ug_asset (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 name TEXT NOT NULL, path TEXT NOT NULL, path_id TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('region','position','special','randmark','pokemon','level')),
 object_offset INTEGER NOT NULL CHECK(object_offset>=0),
 object_bytes INTEGER NOT NULL CHECK(object_bytes>0),
 type_index INTEGER NOT NULL,
 metadata_json TEXT NOT NULL CHECK(json_valid(metadata_json)),
 UNIQUE(source_id,path), UNIQUE(source_id,path_id), UNIQUE(source_id,name)
);
CREATE TABLE bdsp_ug_row (
 id INTEGER PRIMARY KEY, asset_id INTEGER NOT NULL REFERENCES bdsp_ug_asset(id),
 source_index INTEGER NOT NULL CHECK(source_index>=0),
 species_raw INTEGER, version_raw INTEGER, zukanflag_raw INTEGER,
 zone_raw INTEGER, group_raw INTEGER, target_name TEXT,
 level_min INTEGER, level_max INTEGER,
 properties_json TEXT NOT NULL CHECK(json_valid(properties_json)),
 UNIQUE(asset_id,source_index)
);
CREATE INDEX bdsp_ug_species ON bdsp_ug_row(species_raw);
CREATE INDEX bdsp_ug_target ON bdsp_ug_row(target_name);
CREATE VIEW bdsp_ug_region_species AS
 SELECT a.source_id,a.name AS region_name,r.id AS region_row_id,
 r.source_index,r.species_raw,r.version_raw,r.zukanflag_raw,
 p.id AS pokemon_row_id,json_extract(p.properties_json,'$.flagrate') AS flagrate_raw,
 json_extract(p.properties_json,'$.rateup') AS rateup_raw
 FROM bdsp_ug_asset a JOIN bdsp_ug_row r ON r.asset_id=a.id
 JOIN bdsp_ug_asset pa ON pa.source_id=a.source_id AND pa.kind='pokemon'
 JOIN bdsp_ug_row p ON p.asset_id=pa.id AND p.species_raw=r.species_raw
 JOIN source s ON s.id=a.source_id AND s.layer='native'
 WHERE a.kind='region';
CREATE VIEW bdsp_ug_randmark_region AS
 SELECT a.source_id,r.id AS randmark_row_id,r.group_raw,r.target_name,
 target.id AS region_asset_id
 FROM bdsp_ug_asset a JOIN bdsp_ug_row r ON r.asset_id=a.id
 JOIN bdsp_ug_asset target ON target.source_id=a.source_id AND target.kind='region' AND target.name=r.target_name
 JOIN source s ON s.id=a.source_id AND s.layer='native'
 WHERE a.kind='randmark';
CREATE VIEW bdsp_ug_position_vector AS
 SELECT a.source_id,r.id AS position_row_id,r.zone_raw,CAST(v.key AS INTEGER) AS locator_index,
 json_extract(v.value,'$[0]') AS x,json_extract(v.value,'$[1]') AS y,json_extract(v.value,'$[2]') AS z
 FROM bdsp_ug_asset a JOIN bdsp_ug_row r ON r.asset_id=a.id
 JOIN json_each(r.properties_json,'$.Locator') v
 JOIN source s ON s.id=a.source_id AND s.layer='native'
 WHERE a.kind='position';

-- Schema 8: separate native objects and generated output from reference rows.
CREATE TABLE bdsp_native_object (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 name TEXT NOT NULL, path_id TEXT NOT NULL, edition TEXT NOT NULL,
 object_offset INTEGER NOT NULL, object_bytes INTEGER NOT NULL,
 metadata_json TEXT NOT NULL CHECK(json_valid(metadata_json)),
 UNIQUE(source_id,path_id)
);
CREATE TABLE bdsp_native_sheet_row (
 id INTEGER PRIMARY KEY, object_id INTEGER NOT NULL REFERENCES bdsp_native_object(id),
 sheet TEXT NOT NULL, source_index INTEGER NOT NULL,
 zone_raw INTEGER, properties_json TEXT NOT NULL CHECK(json_valid(properties_json)),
 UNIQUE(object_id,sheet,source_index)
);
CREATE TABLE bdsp_field_slot (
 id INTEGER PRIMARY KEY, region_row_id INTEGER NOT NULL REFERENCES bdsp_native_sheet_row(id),
 field TEXT NOT NULL, slot_index INTEGER NOT NULL, species_raw INTEGER NOT NULL,
 level_min INTEGER NOT NULL, level_max INTEGER NOT NULL, rate_raw INTEGER,
 UNIQUE(region_row_id,field,slot_index)
);
CREATE TABLE bdsp_generated_area (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES source(id),
 area_index INTEGER NOT NULL, zone_id INTEGER NOT NULL, slot_type INTEGER NOT NULL,
 reserved INTEGER NOT NULL, UNIQUE(source_id,area_index)
);
CREATE TABLE bdsp_generation_input (
 id INTEGER PRIMARY KEY, output_source_id INTEGER NOT NULL REFERENCES source(id),
 input_source_id INTEGER NOT NULL REFERENCES source(id),
 UNIQUE(output_source_id,input_source_id)
);
CREATE INDEX bdsp_field_species ON bdsp_field_slot(species_raw);
CREATE INDEX bdsp_native_zone ON bdsp_native_sheet_row(zone_raw);
CREATE INDEX bdsp_generated_zone ON bdsp_generated_area(zone_id,slot_type);
CREATE VIEW bdsp_generated_encounter AS
 SELECT s.edition,p.kind,a.zone_id,a.slot_type,p.source_id,p.area_index,p.slot_index,
 p.species_national,p.form_raw,p.level_min,p.level_max,p.properties_json
 FROM pkl_record p JOIN source s ON s.id=p.source_id
 JOIN bdsp_generated_area a ON a.source_id=p.source_id AND a.area_index=p.area_index
 WHERE s.game='BDSP' AND s.layer='native_generated';
