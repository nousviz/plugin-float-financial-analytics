# Tests

None of these need a Float account, a NousViz runtime or credentials.

| File | Covers | Needs |
|---|---|---|
| `test_home_sql.py` | the Home tab's queries against a real Postgres: a card payment counted once although Float lists it in two places, refunds, conversions shown per currency and in neither total, every filter, the search (including literal `%` and `_`), paging, totals against a direct sum, the "needs attention" counts, each breakdown, account balances and trends, and an empty install | `psycopg2`, a throwaway Postgres |
| `test_semantics.py` | the semantic layer stays complete: every column the migration creates is described in `semantics.yaml`, nothing is described that does not exist, every table has a `datasets:` entry; and every insight card in `insights.yaml` run as written: it fires on the right rows of a known state, returns no name or free text, and is quiet on an empty install | `pyyaml`; `psycopg2` and the same throwaway Postgres for the second half (skipped with a message without it) |

`seed_home.sql` is invented data, dated relative to `now()`. No real merchant,
person, card or amount belongs in this folder.

## Running

```bash
# a throwaway Postgres on :55433, for example
docker run -d --name float_selftest -e POSTGRES_PASSWORD=test -e POSTGRES_DB=floathome -p 55433:5432 postgres:16
docker exec -i float_selftest psql -U postgres -d floathome -v ON_ERROR_STOP=1 < storage/migrations/001_float_core.sql
docker exec -i float_selftest psql -U postgres -d floathome -v ON_ERROR_STOP=1 < tests/seed_home.sql

python tests/test_home_sql.py
python tests/test_semantics.py

docker rm -f float_selftest
```

Both tests roll back everything they change, so they can be run again
without re-seeding. Connection settings come from the usual `PGHOST`, `PGPORT`,
`PGUSER`, `PGPASSWORD` and `PGDATABASE`.
