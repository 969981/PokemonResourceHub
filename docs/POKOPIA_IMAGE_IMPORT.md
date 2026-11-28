# Pokopia 2.0.1 native image import

Source: [poko_resources / pinned snapshot](https://github.com/969981/poko_resources/tree/b6e9bdb390a7e50657e425436b4c50f5fe301db7/UnPack/2.0.1/Resources).

Target: `image-assets/POKOPIA/2.0.1/`. The import is explicitly requested by the repository owner; independent redistribution rights have not been verified and the existing eight-source rights record is unchanged. Do not publish a separate release or claim license verification.

The workflow copies 6,546 selected native PNG paths, retaining original filenames and relative paths, dimensions, SHA256, original evidence CSVs and source revision. Duplicate paths with identical content remain separate. Original ROM, ExeFS, third-party PokoHex reference icons, contact sheets and ambiguous alternate-layout samples are excluded. Candidate mappings are not verified species/form or item IDs.

The eight-source SQLite schema and acceptance contracts remain unchanged. A future nine-source database extension must use explicit POKOPIA namespaces and evidence-backed identities. Successful import requires the actual Git commit containing PNGs and manifests, not only a green staging job.
