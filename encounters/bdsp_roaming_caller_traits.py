"""Reference for the two observed native roaming caller trait branches.

Only the parameter selection after the lead ability has been determined is
modeled. Array lookup and upstream ability activation are not modeled.
"""
RANDOM_SEX=255
RANDOM_NATURE=65535

def select_traits(ability,*,sex=255,nature=25):
    if not 0<=sex<=255 or not 0<=nature<=65535:
        raise ValueError("caller input width")
    if ability==28:
        return RANDOM_SEX, RANDOM_NATURE if nature==25 else nature
    if ability==56:
        return sex if sex<2 else RANDOM_SEX,RANDOM_NATURE
    return RANDOM_SEX,RANDOM_NATURE

# Literal instructions read from accepted artifact 15570924901.
ANCHORS={
24761616:{
24763680:("cmp","w8, #0x1c"),24763688:("cmp","w8, #0x38"),
24763712:("cmp","w8, #2"),24763716:("csinv","w8, w8, wzr, lo"),
24763720:("and","w22, w8, #0xff"),24763724:("mov","w4, #0xffff"),
24764052:("cmp","w8, #0x19"),24764056:("csinv","w4, w8, wzr, ne"),
24764060:("mov","w22, #0xff"),24764080:("mov","w4, #0xffff"),
24764084:("mov","w22, #0xff"),24764192:("mov","w3, w22")},
24786208:{
24787520:("cmp","w8, #0x1c"),24787528:("cmp","w8, #0x38"),
24787552:("cmp","w8, #2"),24787556:("csinv","w8, w8, wzr, lo"),
24787560:("and","w23, w8, #0xff"),24787564:("mov","w22, #0xffff"),
24787600:("cmp","w8, #0x19"),24787604:("csinv","w22, w8, wzr, ne"),
24787608:("mov","w23, #0xff"),24787628:("mov","w22, #0xffff"),
24787632:("mov","w23, #0xff"),24787732:("mov","w3, w23"),
24787736:("mov","w4, w22")}}
def verify_anchors(report):
    windows={w["rva"]:w for w in report["windows"]}
    matched=0
    for entry,anchors in ANCHORS.items():
        actual={i["site"]:(i["operation"],i["operands"]) for i in windows[entry]["operands"]}
        for site,want in anchors.items():
            if actual.get(site)!=want:raise ValueError(f"trait caller anchor drift at {site}")
            matched+=1
    return dict(matched=matched,expected=sum(map(len,ANCHORS.values())),
        upstream_ability_activation_verified=False,capture_pid_verified=False)

if __name__=="__main__":
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("report",type=Path);a=p.parse_args()
    print(json.dumps(verify_anchors(json.loads(a.report.read_text())),sort_keys=True))
