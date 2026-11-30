"""Download only pinned public PKHeX reference files, verify blobs and byte replay."""
import hashlib
import urllib.request
import lgpe_pkl
import bdsp_pkl

PIN = lgpe_pkl.PIN
FILES = [
 ("Gen7","gp", "f3b8995289a4c7b8b365c5d8b7b9f599fd55304e",3040),
 ("Gen7","ge", "1100bf54b859a2e0555087194708ceac27348130",3040),
 ("Gen8","bd", "25f2c8cf7bc3ab93bce8612bfa6176ff36cb76e9",26784),
 ("Gen8","sp", "66cb1fc24f8eacc57e4937986e8e155a52085989",26780),
 ("Gen8","bd_underground", "a3e67576a9fafba57a9b3f50b779572d546c14a4",94124),
 ("Gen8","sp_underground", "66329667bba95d59942ba06c0f87aee2d1cae790",97184),
]
def main():
    for gen, name, expected, size in FILES:
        url=f"https://raw.githubusercontent.com/kwsch/PKHeX/{PIN}/PKHeX.Core/Resources/legality/wild/{gen}/encounter_{name}.pkl"
        with urllib.request.urlopen(url,timeout=45) as response:
            raw=response.read(size+1)
        sha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        if len(raw)!=size or sha!=expected:
            raise ValueError("reference blob mismatch "+name)
        codec=lgpe_pkl if gen=="Gen7" else bdsp_pkl
        doc=codec.decode(raw)
        if codec.encode(doc)!=raw:
            raise ValueError("reference roundtrip mismatch "+name)
        print(f"PASS {name}: {len(raw)} bytes, {len(doc['areas'])} areas, {sum(len(a['slots']) for a in doc['areas'])} slots, sha256={hashlib.sha256(raw).hexdigest()}")
    print("PASS all six reference PKL byte roundtrips; not native regeneration or legality")

if __name__=="__main__":
    main()
