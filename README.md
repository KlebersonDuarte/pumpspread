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

## Data

Source: [ANP, historical series of fuel prices](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis), open data under [Decree 8.777/2016](https://www2.camara.leg.br/legin/fed/decret/2016/decreto-8777-11-maio-2016-783082-normaatualizada-pe.html). The calculations are made by this project and are not endorsed by the ANP.

## License

Code under [Apache 2.0](LICENSE).
