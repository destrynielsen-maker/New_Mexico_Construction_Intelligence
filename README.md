# New Mexico Construction Intelligence

- **Las Cruces** covers City records with an explicit issue date and the City's NEW permit type, limited to the residential and commercial record groups.
- **Albuquerque** covers a subset of City records with an explicit issue date, the City's Residential - New Construction label, and a description that confirms new single-family dwelling scope. Reissues, accessory structures, accessory dwelling units, multifamily, commercial, and ambiguous descriptions fall outside this coverage.
- **Rio Rancho** covers the City's latest published monthly Single-Family Residential Starts sheet and excludes other work and the aggregate historical workbook.

Albuquerque evidence comes from the [City's Building Permits CSV](https://data.cabq.gov/business/buildingpermits/BuildingPermitsCABQ-en-us.csv). Match the permit in ApplicationPermitNumber and read IssueDate in YYYYMMDD format. The exported valuation is the City's plan-check valuation when populated.

Rio Rancho discovers the current official workbook on the [City's Construction Start Info page](https://www.rrnm.gov/2088/Construction-Start-Info). For primary evidence, open `SFRZA` in the linked workbook. Match the displayed Permit Year and Permit Number, joined with a hyphen in the exports, and read the Issue Date column. Monthly coverage dates come from the report title. A construction start in this report represents permit issuance.

- [Dashboard](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/)
- [Permit JSON](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/data/permits.json)
- [Permit CSV](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/data/permits.csv)
- [Source health](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/data/sources.json)
- [Source health CSV](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/data/source-health.csv)
- [New construction RSS](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/feeds/new-construction.xml)

Read source health for the latest official issue date, last collection attempt, and last successful refresh. The dashboard shows issuer-level coverage. Stable identities use state, issuing jurisdiction, and the official permit number.

Pull requests run read-only source checks. Production runs persist retained data and report collection failures without clearing history.
