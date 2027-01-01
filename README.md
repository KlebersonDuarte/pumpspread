# PumpSpread

**How much money stays in your pocket when you choose the right fuel station in your own city?**

Every week the ANP, the Brazilian fuel regulator, publishes prices collected at thousands of stations. PumpSpread turns those files into a simple answer per city: the difference between the typical pump and the cheapest one, for a full tank.

**[Open the site](https://klebersonduarte.github.io/pumpspread/)**, in Portuguese or English. Choose a city and a fuel, and it shows how much the right station saves, whether ethanol is worth it and how the price changed since 2004.

| Part | Delivers | Status |
|---|---|---|
| 1. Ingestion | Python command that downloads, validates and removes personal data | Done |
| 2. Models | dbt on DuckDB with quality tests | Done |
| 3. BigQuery | The same models in the free BigQuery sandbox | Done |
| 4. Weekly run | Scheduled run and published data | Done |
| 5. History | Airflow backfill since 2004 | Done |
| 6. Site | Static website in Svelte, updated after each weekly run | Done |
| 7. Final review | Security, privacy and results reviewed, release 1.0.0 | Done |

## Get the data

The results are published on the [releases page](https://github.com/KlebersonDuarte/pumpspread/releases/latest), as Parquet and compressed CSV. These addresses always give the newest version:

```sh
curl -LO https://github.com/KlebersonDuarte/pumpspread/releases/latest/download/city_week_price.csv.gz
curl -LO https://github.com/KlebersonDuarte/pumpspread/releases/latest/download/data-dictionary.md
```

`data-dictionary.md` explains every column. `status.json` has the dates of the survey, the original files and the hash of each published file.

## Run it

You need [uv](https://docs.astral.sh/uv/). No account, key or cloud is used.

```sh
uv sync
uv run pumpspread ingest
uv run pumpspread audit
uv run pumpspread inflation
uv run pumpspread build
```

`ingest` finds the files on the ANP page, downloads the last weeks and stores them as Parquet in `data/bronze`. Running it again changes nothing. Older data works the same way:

```sh
uv run pumpspread ingest --tier month --period 2026-11
uv run pumpspread ingest --tier half_year --period 2004-H1 --period 2026-H1
```

`audit` fails if it finds a damaged file, an unexpected column or anything that looks like a CPF or CNPJ.

`inflation` downloads the IPCA index from IBGE. `build` runs the dbt models and their tests, and saves the results in `data/warehouse/pumpspread.duckdb`. Every command exits with 0 on success, 1 on failure and 2 on wrong use.

### Results

| Table | Answers |
|---|---|
| `gold.city_week_price` | Lowest, typical and highest price of each city and week, and the spread between typical and lowest |
| `gold.city_week_ethanol` | Ethanol price divided by gasoline price |
| `gold.city_month_real_price` | Monthly price of each city, nominal and corrected by inflation |
| `gold.national_month_price` | Monthly price of the cities present in at least 90% of the months |
| `gold.data_status` | Age and size of the data |

How the numbers are made:

- The typical price is the median. A city with fewer than five stations has prices but no spread.
- When two files cover the same day, the half-year file wins over the month, and the month over the last weeks.
- A station with two different prices on one day is left out. So is a price outside plausible limits, or below half or above double the city median. They stay in `silver.fact_price` with the reason.
- Only weeks with Monday to Friday covered by files enter the results.
- A month is complete when files cover all of it and the survey reached its first and last seven days. This leaves out May 2004, when the survey began, and August and October 2020, when it was interrupted.
- The national series uses only cities present in at least 90% of the months. Even so, the survey reached between 110 and 377 of them in the months of gasoline, and the column `cities` says how many. A month with few cities can move the median by itself, so compare years instead of neighboring months.
- Real prices use the latest month of the index as base, and stay empty while the index of a month is pending.

If a test fails, the build stops with the reason and the previous result stays. A newest week with over 40% fewer stations than usual also stops it. After checking that the fall is real, add the week and the reason to `transform/seeds/accepted_weeks.csv`. A fall in the previous six months gives a warning.

With more than three years stored, `build` calculates in steps of three years, each one continuing the previous. The memory use stays the same with 2 or 22 years. The `gold` tables have the whole period, and the `silver` tables only the last step. `PUMPSPREAD_MEMORY` changes the memory limit of DuckDB, `2GB` by default.

### What happens to a bad file

An empty, cut, HTML, wrongly encoded or changed file is refused, and the last good version stays. Text must be entirely UTF-8 or entirely Windows-1252, which the ANP used in one file of 2021. The same happens when more than 1% of the rows are invalid or when a new version loses over 40% of its rows. Only counts are reported, never the content of a row. The exception is the name of a product or unit that the command does not know, when it is frequent and there are few of them. The same goes for the name of an unknown city.

`data/bronze/manifest.json` lists the valid files, their origin, hash and rejected rows. Read the Parquet files through it, because an old version may stay in the folder until the next run.

### Weekly run

GitHub Actions runs `update` every Wednesday and Friday. The command downloads the last weeks and the recent months, joins them to the last published results and exports everything again:

```sh
uv run pumpspread update --history published --output output
```

- Weeks and complete months calculated now replace the published ones. The others stay.
- Only results by city enter and leave the run. The key of the stations is created and thrown away with the machine.
- If a source is offline or a test fails, nothing is published and the last version stays available.
- If nothing changed, there is no new release.
- A month missing in the last twelve is asked for again in every run. The run publishes the rest and ends in red while the month is among the last four.
- Two different links for the same last weeks stop the run, because there is no safe way to choose. For a month, the run goes on without it and ends in red.
- A run with new data and a problem, such as a refused monthly file, publishes the data and ends in red with the reason.

To calculate a half-year again, start the "Weekly data" workflow by hand and type it, such as `2026-H2`. GitHub disables schedules after 60 days without activity in the repository. If that happens, enable the workflow again on its page.

### History since 2004, with Airflow

The weekly run starts from a published history. Airflow creates it once: it loads every half-year since 2004, one at a time, and exports the same files as the weekly run. It needs Docker and up to 4 GB of memory.

```sh
uv run python airflow/create_env.py
docker compose -f airflow/compose.yaml up -d --build
docker compose -f airflow/compose.yaml exec scheduler airflow dags trigger fuel_price_history
```

The panel is at <http://127.0.0.1:4300>, only on this computer. The user is `admin`, and the password is created on the first start:

```sh
docker compose -f airflow/compose.yaml exec apiserver cat /secrets/passwords.json
```

- `create_env.py` writes random secrets to `airflow/.env`, which Git ignores.
- If the computer stops, run `up -d` again. Finished half-years are kept and the interrupted one is repeated.
- A failed half-year blocks the calculation, so the history never has a hidden hole. Clear the task in the panel to try again.
- The DAG only calls the `pumpspread` command. The rules and their tests stay in one place.

Copy the results from the container, and stop Airflow without deleting its data:

```sh
docker compose -f airflow/compose.yaml cp scheduler:/data/history ./data/history
docker compose -f airflow/compose.yaml down
```

### Site

The site is static and has no server, cookies or visitor counter. `pumpspread site` turns the published results into one small file per city, so a phone downloads only the city it needs.

You need Node 22 or newer. `npm run sample` creates invented prices, enough to try every situation:

```sh
cd site
npm ci
npm run sample
npm run dev
```

It opens at <http://localhost:4310/pumpspread/>. To use the real prices, download the release files and replace the sample, from the root of the repository:

```sh
gh release download --repo KlebersonDuarte/pumpspread --dir data/published --pattern status.json --pattern "*.parquet"
rm -r site/public/data
uv run pumpspread site --history data/published --output site/public/data
```

- The address keeps the choices, such as `#/curitiba-pr?fuel=ethanol&amount=40`, so a link opens the same answer.
- Cities outside the survey are found by name, with the last prices when there are any and the surveyed cities of the same state.
- The saving is calculated in whole cents from integer prices, never with fractions of a float.
- Each fuel uses its newest week with five stations or more, within the last four. The page tells when the newest week was left aside.
- The site compares the age of the data with the clock of the server and warns after 14 days.
- The "Site" workflow publishes it after each weekly run and each change. It opens the page with the real data first, and a failure keeps the previous version online.

### BigQuery, optional

The same models run in the [BigQuery sandbox](https://docs.cloud.google.com/bigquery/docs/sandbox), which is free and needs no card. Create a project without billing, install the [Google Cloud CLI](https://docs.cloud.google.com/sdk/docs/install) and sign in:

```sh
gcloud auth application-default login
uv sync --extra bigquery
uv run pumpspread cloud --project YOUR_PROJECT_ID
```

`cloud` loads the last 24 months, one row for each price. The rows have the station code, but no name, CNPJ or address, and the key of the code stays on the computer. Then it runs the models and their tests in BigQuery, and compares every row of the `gold` tables with DuckDB. Any difference is a failure.

Two guards protect the account. The command refuses a project where tables do not expire, the sign of a project created with billing. It does not notice billing that is turned on later, so keep this project without a card. It also refuses to go over 8 GiB, because the sandbox gives 10 GiB for life and deleting does not give space back. The use is recorded in `data/cloud`, so do not delete that folder.

## Privacy

Many resellers are individuals, and some have a CPF in the business name. Name, CNPJ and address are discarded before anything is stored. Each station becomes a code made with a random key that exists only in `data/bronze`. The downloaded original is deleted at the end of the run, or at the start of the next one if the computer stops.

The published results are by city. Where the survey found only one station, they show the price of that station, which the ANP already publishes with its name.

## Development

A fresh clone needs no account or key. The first command builds a small database from invented files and runs every Python test:

```sh
uv run pytest
uv run ruff check .
uv run mypy
```

The site has one command too, with its types, tests, sample data, build and browsers. Inside `site`:

```sh
npm ci
npx playwright install
npm run verify
```

The browser tests use invented cities and cover widths from 320 to 1920 pixels, text at twice the size, high contrast, keyboard, accessibility, lost connection and the time to answer on a 4G phone.

Tests use invented resellers and never access the internet. They build a small database from end to end and compare it with separate Python calculations.

## Data

Source: [ANP, historical series of fuel prices](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis), open data under [Decree 8.777/2016](https://www2.camara.leg.br/legin/fed/decret/2016/decreto-8777-11-maio-2016-783082-normaatualizada-pe.html). City codes and the IPCA index (table 1737) come from the [IBGE data service](https://servicodados.ibge.gov.br/api/docs). The calculations are made by this project and are not endorsed by the ANP or IBGE.

## License

Code under [Apache 2.0](LICENSE).
