# Tests

`make test` (or `python -m pytest`) builds the full pipeline once in a temporary directory and runs the data-quality suite against that copy; the repository's own `data/` folder is not touched.

| File | Category |
| --- | --- |
| `test_row_counts.py` | completeness between layers, de-duplication |
| `test_reconciliation.py` | measure totals from raw to staging to facts |
| `test_not_null.py` | required fields, privacy rule for consumer names |
| `test_uniqueness.py` | primary and natural keys, fact grain |
| `test_referential_integrity.py` | every foreign key in the DDL, unresolved source codes |
| `test_business_rules.py` | ranges, cross-table rules, fiscal calendar, accepted values |
| `test_analytics.py` | analytics views reconcile with facts |
| `test_generator.py` | determinism and safe synthetic contact data |

CI runs `make all` (pipeline plus tests) on every push and pull request.
