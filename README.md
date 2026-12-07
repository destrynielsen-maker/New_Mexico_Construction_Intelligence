# New Mexico Construction Intelligence

- **Las Cruces** covers City records with an explicit issue date and the City's NEW permit type, limited to the residential and commercial record groups.
- **Albuquerque** covers a subset of City records with an explicit issue date, the City's Residential - New Construction label, and a description that confirms new single-family dwelling scope. Reissues, accessory structures, accessory dwelling units, multifamily, commercial, and ambiguous descriptions fall outside this coverage.
- **Rio Rancho** covers the City's latest published monthly Single-Family Residential Starts sheet and excludes other work and the aggregate historical workbook.
- **Santa Fe** covers issued new detached single-family homes within the City. The collector requires the City's exact permit type and work class, current Issued status and official issue date. The collection searches the latest 45 local dates in bounded weekly intervals and retains earlier accepted records. Other statuses and permit classes and unincorporated Santa Fe County fall outside this scope.
- **San Juan County** covers verified issuances in the County's dedicated residential new construction permit type, with a 45-day issue-date search. The source supports a residential classification. Dwelling subtype and unit count remain unknown, and Farmington city permits have a separate issuer.

Albuquerque evidence comes from the [City's Building Permits CSV](https://data.cabq.gov/business/buildingpermits/BuildingPermitsCABQ-en-us.csv). Match the permit in ApplicationPermitNumber and read IssueDate in YYYYMMDD format. The exported valuation is the City's plan-check valuation when populated.

Rio Rancho discovers the current official workbook on the [City's Construction Start Info page](https://www.rrnm.gov/2088/Construction-Start-Info). For primary evidence, open `SFRZA` in the linked workbook. Match the displayed Permit Year and Permit Number, joined with a hyphen in the exports, and read the Issue Date column. Monthly coverage dates come from the report title. A construction start in this report represents permit issuance.

Santa Fe uses the [City's signed-out permit search](https://santafenm-energovpub.tylerhost.net/apps/selfservice/SantaFeNMProd#/search) in the GitHub-hosted runner's preinstalled Chrome and ChromeDriver. Each record links to its public permit card. Open Inspections and check the passed Issue Permit entry for the issuing date. Published controls include [2026-51826-BLDR, issued November 18](https://santafenm-energovpub.tylerhost.net/apps/selfservice/SantaFeNMProd#/permit/7941ab3f-109d-4754-9320-d5968ca48bf7) and [2026-52944-BLDR, issued November 30](https://santafenm-energovpub.tylerhost.net/apps/selfservice/SantaFeNMProd#/permit/99572496-666f-417e-be5b-d1d2025194f9). A denied or incomplete search fails collection for Santa Fe and preserves prior published records.

San Juan County uses the [County's signed-out SmartGov search](https://co-sanjuan-nm.smartgovcommunity.com/ApplicationPublic/ApplicationSearchAdvanced). Match the permit number and the dedicated **Residential Building New Construction** case type and read **Issued** in Project Information. The County portal serves unincorporated San Juan County and serves Aztec, Bloomfield, and Kirtland. A Farmington postal address can appear on a County-issued permit. [County scope](https://www.sjcounty.net/government/community-development/building-department) · [26-11-002-NEWR, issued November 10](https://co-sanjuan-nm.smartgovcommunity.com/PermittingPublic/PermitLandingPagePublic/Index/5d2ade3d-7742-49ec-880c-b4f901164601)

- [Dashboard](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/)
- [Permit JSON](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/data/permits.json)
- [Permit CSV](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/data/permits.csv)
- [Source health](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/data/sources.json)
- [Source health CSV](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/data/source-health.csv)
- [New construction RSS](https://destrynielsen-maker.github.io/New_Mexico_Construction_Intelligence/feeds/new-construction.xml)

Read source health for the latest official issue date, last collection attempt, and last successful refresh. The dashboard shows issuer-level coverage. Stable identities use state, issuing jurisdiction, and the official permit number.

Pull requests run read-only source checks. Production runs persist retained data and report collection failures without clearing history.
