# GeoNames US postal data

`US.txt` is the repository-supplied snapshot from the GeoNames postal-code
download at <https://download.geonames.org/export/zip/US.zip>.
The original retrieval date was not recorded. Its SHA-256 is:

```text
7e361d9b0bf25d32d5cd591460f12d98151b6a0563f4f578eb96696b1e6f16b6
```

Data source and attribution: [GeoNames](https://www.geonames.org/), licensed
under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/).
See the [upstream format and license](https://download.geonames.org/export/zip/readme.txt).
GeoNames provides the data without guarantees of completeness or freshness.
Retain attribution when publishing this data in the application.

The snapshot contains 41,490 tab-separated records with 12 fields per record.
The importer reads country code, postal code, place name, and state code.
It keeps postal codes as text, deduplicates city/state/ZIP combinations, and
adds city/state rows with no postal code. As selected for this application,
records without a supplied state code are skipped and counted, including the
511 military-mail records in this snapshot; their state is not inferred.

The seed reads this bundled file rather than downloading live data. To update
the snapshot, replace `US.txt`, update this checksum and provenance, validate
with `python -m seeds.regions --dry-run`, and rebuild the marketplace image.
Existing database rows and UUIDs are preserved; seed reruns insert missing
keys and do not delete or rename older regions.
