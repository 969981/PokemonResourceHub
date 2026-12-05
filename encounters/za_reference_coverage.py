"""Species/form presence comparison, never an encounter legality verdict."""
def coverage(native_pairs,normal_pairs,hyperspace_pairs):
    native,normal,hyper=map(set,(native_pairs,normal_pairs,hyperspace_pairs))
    union=normal|hyper
    return {"scope":"derived_national_candidate_species_form_only",
            "derived_pairs":len(native),"normal_pairs":len(normal),"hyperspace_pairs":len(hyper),
            "normal_only":len(normal-hyper),"hyperspace_only":len(hyper-normal),
            "both":len(normal&hyper),"reference_union":len(union),
            "matched":len(union&native),"derived_only":sorted(native-union),
            "reference_only":sorted(union-native)}

def from_db(db):
    native=[tuple(r) for r in db.execute("""SELECT c.national_species_candidate,c.native_form
        FROM catalog_record c JOIN source s ON s.id=c.source_id
        WHERE s.game='ZA' AND s.layer='derived_catalog' AND c.kind='encounter_crosswalk'
        AND c.national_species_candidate IS NOT NULL""")]
    def refs(kind):
        return [tuple(r) for r in db.execute("""SELECT p.species_national,p.form_raw
        FROM pkl_record p JOIN source s ON s.id=p.source_id
        WHERE s.game='ZA' AND s.layer='reference' AND p.kind=?""",(kind,))]
    if not native:
        raise ValueError("ZA crosswalk unavailable")
    return coverage(native,refs("wild"),refs("hyperspace"))
