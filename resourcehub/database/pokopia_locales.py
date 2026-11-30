"""M41 accepted human-reviewed content locale labels, joined to exact M40 native object links.
No native runtime language enum or fallback is inferred.
"""
import json
from collections import Counter
from resourcehub.database.unified import compact
REV="9a3f1847c3f37ddef335415a202ac3106d8dfe8f"
GRADE="REVIEWED_TEXT_ANCHORS_AND_EXACT_NATIVE_DB"
# M41 reviewed-locale-groups.csv, SHA256 6b8c44006cdf18a42dc3edcf16325694257a3d1b89cdee8820884ad9a0ed5fbd.
# source hash, SHA256, content locale, links, RNK hash, clear PNG SHA256, failure PNG SHA256
REVIEW=[
("24b83555","63c9df3c9c14026f9003e015d7f5fe698fec28319b1fb078c232e9365a65a685","ja",48,"3d645d4e","4b2bca019069aca64a8b6649bdd20aa480291ccd304c00ed7f88935e95cd4e07","879f2a3cf95ea1e4d4c61a6caef77c28dd7e12435761311ea0e4d4bad3394cf2"),
("28f8bf29","09dbda947e606dbacfac324700cd2fbe613f475273b4ca5eaa1c0ae95e739ffc","de",48,"41a4e722","107eb2bf0052fad63290abb51b989ea91ce31f76e177e4cc436cf360e340947e","0a8c561e00a4f35dc19f633be0724fef807348312768e184c911bfe09b086d28"),
("33020c2f","2226e12a03f40390dee376e1e4731749198faa22df7995a44ac75126e9265efc","ko",50,"4bae3428","9601202dcf15594b383f7933a7fb0b464622aaba51b9e646b7a0fc750e3748b2","556cc4585d6e15e6b87468b3b2d273d23b7f84faac41e055727d7b4b2af9a971"),
("35dfd067","c5951cae85f1f7fd25c5bf947ae1bc3e3a25db99199c59f64055a06b94fbb49e","it",50,"4e8bf860","b3d6451a60806c951e7b33bc7c1e2dd843853e60a127927121a1db535c162fd6","6b63000571151e252f19a5f4ab6ba8a541ea31934cda4da724d26214e5d86419"),
("6c61fd52","b3af8f39170670b3832c1cbeb12602f03f8eff86a7420cc54ad9a7eed93a8716","zh-Hant",50,"850e254b","7a2b5b3baddcd9107f764d1dc26f4a18d78510ea570ee8065fb42b03c6434860","1ff4c89b4fd614c9f38c2cd476982973d7e72fa198456822f5f6a95eff38e0bc"),
("90a5b54f","6271d975a8080ee5ddc28fa9e740bacf3954a96fc2d7fc241f4fdc7b06227ae0","zh-Hans",50,"a951dd48","45026cacab0d9127340962964b95a6675f4f2be2cb8db3d8fdc0303317e2aa03","dc5272174768d8eb24916d91deba83f22fcb3c4b938da33c3d5b51d8a862ffca"),
("a11c0799","b4ef1be638b6887e2d1bd9e98dc4163f6b8294fb575c45ef9622eff197b7326e","es",50,"b9c82f92","a81811006b98d3793b8a2e8409e2ae42d42589d6522c97e24fbb855faea45225","1c70348b699c33dc98f2253853b084d8b03a84d0983a9c11bce7d28b5f6e78b8"),
("dc8f9f08","438e80b8c64525c3e1be80614c428fa4505b0bf1b5c12564fb5984b31602a4f8","fr",45,"f53bc701","a4a54c56714fa6a3772529ce4e91f835e54ad5a8ac1084d445dbfff7beea9737","0c84485daaac0740bcb8976a65c23ae0b88e1d3906b86e8b4a00eea446e7fa9a"),
("dcaf5f9f","6f7e054747b2c73fd1230645a0405205edcf38ec0dacf153242b3015876a7c0a","en",50,"f55b8798","431a6f0205b8c58308477773cf4426004b8e56767449f0620c95f4f2b1e4518c","f8521cbb97690fd55b3f77ae384dca3985bce0f3370b5f1b2eeaa0859cd2c065")]
def add_locales(db):
    db.executescript("""
    CREATE TABLE pokopia_locale_db(
      db_sha256 TEXT PRIMARY KEY,db_hash TEXT NOT NULL UNIQUE,locale TEXT NOT NULL UNIQUE,
      db_path TEXT NOT NULL,original_name_resource_hash TEXT NOT NULL,
      name_resource_status TEXT NOT NULL,clear_png_sha256 TEXT NOT NULL,failure_png_sha256 TEXT NOT NULL,
      evidence_grade TEXT NOT NULL,runtime_language_enum_verified INTEGER NOT NULL CHECK(runtime_language_enum_verified=0));
    CREATE TABLE pokopia_locale_missing(
      locale TEXT NOT NULL REFERENCES pokopia_locale_db(locale),texinfo_hash TEXT NOT NULL,record_index INTEGER NOT NULL,
      PRIMARY KEY(locale,texinfo_hash,record_index));
    CREATE VIEW pokopia_localized_variant AS
      SELECT g.file_id,g.db_sha256,g.object_oid,l.locale,v.texture_name,v.texinfo_hash,v.record_index,v.g1t_hash,l.evidence_grade
      FROM pokopia_variant_db_group g JOIN pokopia_locale_db l USING(db_sha256)
      JOIN pokopia_native_variant v ON v.file_id=g.file_id;
    """)
    n=db.execute("SELECT count(*) FROM pokopia_variant_db_group").fetchone()[0]
    if n==0:return {"published":False,"links":0}
    assert n==441
    for h,d,l,count,rnk,clear,fail in REVIEW:
        links=db.execute("SELECT g.db_path,v.texture_name,f.sha256 FROM pokopia_variant_db_group g JOIN pokopia_native_variant v ON v.file_id=g.file_id JOIN asset_file f ON f.id=g.file_id WHERE g.db_sha256=?",(d,)).fetchall()
        assert len(links)==count and len({x[0] for x in links})==1
        path=links[0][0]
        assert "_"+h+"." in path
        assert sum(x[1:] == ("8000_minigame_clear",clear) for x in links)==1
        assert sum(x[1:] == ("8000_minigame_failure",fail) for x in links)==1
        db.execute("INSERT INTO pokopia_locale_db VALUES (?,?,?,?,?,?,?,?,?,0)",(d,h,l,path,rnk,"RDB_MATCH_PAYLOAD_UNVERIFIED",clear,fail,GRADE))
    assert db.execute("SELECT count(*) FROM pokopia_localized_variant").fetchone()[0]==441
    assert db.execute("SELECT count(DISTINCT file_id) FROM pokopia_localized_variant").fetchone()[0]==426
    db.execute("""INSERT INTO pokopia_locale_missing
      SELECT l.locale,s.texinfo_hash,s.record_index FROM pokopia_locale_db l
      CROSS JOIN (SELECT DISTINCT texinfo_hash,record_index FROM pokopia_native_variant) s
      WHERE NOT EXISTS (SELECT 1 FROM pokopia_localized_variant v WHERE v.locale=l.locale AND v.texinfo_hash=s.texinfo_hash AND v.record_index=s.record_index)""")
    assert db.execute("SELECT count(*) FROM pokopia_locale_missing").fetchone()[0]==9
    for name,digest in [
      ("reviewed-locale-groups.csv","6b8c44006cdf18a42dc3edcf16325694257a3d1b89cdee8820884ad9a0ed5fbd"),
      ("locale-qualified-variant-links.csv","d98ae94e2f31ed894e7980a1a03e833e33e1c6110ba18e5b4c01565e3ce3e299"),
      ("companion-rnk-audit.csv","ef4a1a8b3f59431c2f69927894c95e892c6762e024bdeb057e0245583479cc29"),
      ("missing-locale-links.csv","f9de754d74ff149c9edb9e27384b4f34e4c0c667d92fbc82d9fc60168c12fc87")]:
        db.execute("INSERT INTO pokopia_evidence VALUES (?,?)",("M41/accepted/"+name,digest))
    return {"published":True,"revision":REV,"content_locales":9,"links":441,"missing_links":9,"runtime_language_enum_verified":0,"fallback_verified":False}
