# Tests

`make test` (or `python -m pytest`) builds the pipeline in temporary directories and runs the data-quality suite against those copies; the repository's own `data/` folder is not touched. Three builds are shared by the session (`tests/conftest.py`): a full refresh of the 2025 extract, the same database after loading the January 2026 batch incrementally, and one full refresh over a cumulative extract that already includes January.

| File | Category |
| --- | --- |
| `test_row_counts.py` | completeness between layers, de-duplication, no-op price changes, load state |
| `test_reconciliation.py` | measure totals from raw to staging to facts; costs valid on the event date |
| `test_not_null.py` | required fields, privacy rule for consumer names |
| `test_uniqueness.py` | primary and natural keys, fact grain, price versions |
| `test_referential_integrity.py` | every foreign key in the DDL plus the undeclared `price_version_key`, unresolved source codes |
| `test_business_rules.py` | ranges, cross-table rules, fiscal calendar, accepted values |
| `test_price_history.py` | SCD2 invariants on the full and incremental builds, facts priced from the valid version |
| `test_incremental.py` | initial + batch equals full refresh, watermark skip, forced re-run inserts nothing, rollback |
| `test_analytics.py` | analytics views reconcile with facts and price history |
| `test_dashboard.py` | publish-time checks, self-contained pages, numbers from the warehouse |
| `test_generator.py` | determinism, safe synthetic contact data, deliveries cover the simulation |

CI runs `make all` (pipeline plus tests) on every push and pull request, and writes a JUnit report to `reports/pytest-junit.xml` that the dashboard's data-quality page summarises.
