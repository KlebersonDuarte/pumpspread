# PumpSpread

**How much money stays in your pocket when you choose the right fuel station in your own city?**

Every week the ANP, the Brazilian fuel regulator, publishes prices collected at thousands of stations. PumpSpread turns those files into a simple answer per city: the difference between the typical pump and the cheapest one, for a full tank.

> In development, one part at a time. The pipeline comes first, the website last.

| Part | Delivers | Status |
|---|---|---|
| 1. Ingestion | Python command that downloads, validates and removes personal data | In progress |
| 2. Models | dbt on DuckDB with quality tests | Planned |
| 3. BigQuery | The same models in the free BigQuery sandbox | Planned |
| 4. Weekly run | Scheduled run and published data | Planned |
| 5. History | Airflow backfill since 2004 | Planned |
| 6. Site | Static website | Planned |
| 7. Final review | Release 1.0.0 | Planned |

## Run it

You need [uv](https://docs.astral.sh/uv/). No account, key or cloud is used.

```sh
uv sync
uv run pumpspread ingest
uv run pumpspread audit
```

`ingest` finds the files on the ANP page, downloads the last weeks and stores them as Parquet in `data/bronze`. Running it again changes nothing. Older data works the same way:

```sh
uv run pumpspread ingest --tier month --period 2026-11
uv run pumpspread ingest --tier half_year --period 2004-H1 --period 2026-H1
```

`audit` fails if it finds a damaged file, an unexpected column or anything that looks like a CPF or CNPJ. Both commands exit with 0 on success, 1 on failure and 2 on wrong use.

### What happens to a bad file

An empty, cut, HTML, wrongly encoded or changed file is refused, and the last good version stays. The same happens when more than 1% of the rows are invalid or when a new version loses over 40% of its rows. Only counts are reported, never the content of a row.

`data/bronze/manifest.json` lists the valid files, their origin, hash and rejected rows. Read the Parquet files through it, because an old version may stay in the folder until the next run.

## Privacy

Many resellers are individuals, and some have a CPF in the business name. Name, CNPJ and address are discarded before anything is stored. Each station becomes a code made with a random key that exists only in `data/bronze`. The downloaded original is deleted at the end of the run, or at the start of the next one if the computer stops.

## Development

```sh
uv run pytest
uv run ruff check .
uv run mypy
```

Tests use invented resellers and never access the internet.

## Data

Source: [ANP, historical series of fuel prices](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis), open data under [Decree 8.777/2016](https://www2.camara.leg.br/legin/fed/decret/2016/decreto-8777-11-maio-2016-783082-normaatualizada-pe.html). The calculations are made by this project and are not endorsed by the ANP.

## License

Code under [Apache 2.0](LICENSE).
