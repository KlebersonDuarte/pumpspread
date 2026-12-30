import io
import zipfile
from collections.abc import Callable, Iterable
from pathlib import Path

import httpx

from pumpspread.sources import Fuel, Source, Tier

HEADER = [
    "Regiao - Sigla",
    "Estado - Sigla",
    "Municipio",
    "Revenda",
    "CNPJ da Revenda",
    "Nome da Rua",
    "Numero Rua",
    "Complemento",
    "Bairro",
    "Cep",
    "Produto",
    "Data da Coleta",
    "Valor de Venda",
    "Valor de Compra",
    "Unidade de Medida",
    "Bandeira",
]
RESELLER = "FULANO DE TESTE 00000000191"
STREET = "RUA IMAGINARIA"
GASOLINE = Source(
    "https://www.gov.br/anp/gasoline.csv", Tier.LAST_WEEKS, Fuel.GASOLINE_ETHANOL, None
)


def row(**changes: str) -> list[str]:
    values = dict(
        zip(
            HEADER,
            [
                "S",
                "PR",
                "CURITIBA",
                RESELLER,
                " 00.000.000/0001-91",
                STREET,
                "10",
                "",
                "CENTRO",
                "00000-000",
                "GASOLINA",
                "14/12/2026",
                "6,19",
                "",
                "R$ / litro",
                "BRANCA",
            ],
            strict=True,
        )
    )
    values.update(changes)
    return list(values.values())


def rows(count: int, **changes: str) -> list[list[str]]:
    return [row(**{"CNPJ da Revenda": f"{n:02}.000.000/0001-91", **changes}) for n in range(count)]


def csv_bytes(lines: Iterable[list[str]], header: list[str] | None = None) -> bytes:
    text = "\r\n".join(";".join(line) for line in [header or HEADER, *lines]) + "\r\n"
    return b"\xef\xbb\xbf" + text.encode()


def zip_bytes(**members: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in members.items():
            archive.writestr(name.replace("_csv", ".csv"), content)
    return buffer.getvalue()


def write(path: Path, content: bytes) -> Path:
    path.write_bytes(content)
    return path


def client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def serving(content: bytes) -> httpx.Client:
    return client(lambda _: httpx.Response(200, content=content))


PAGE = """
<h2>Dados semanais agrupados por semestre</h2>
<h3>Combust&iacute;veis automotivos</h3>
<ul><li><a href="/anp/shpc/ca-2026-01.zip"><span>1&ordm; semestre</span> de 2026</a></li>
<li><a href="https://www.gov.br/anp/shpc/precos-semestrais-ca.zip">1º semestre de 2022</a></li></ul>
<h3>GLP P13</h3>
<a href="https://www.gov.br/anp/shpc/glp2021-01.csv">1º&nbsp;semestre de 2021</a>
<h2>Dados semanais agrupados mensalmente</h2>
<h3>Óleo Diesel (S-500 e S-10) + GNV</h3>
<a href="https://www.gov.br/anp/shpc/04-diesel-gnv">Abril de 2026</a>
<h3>Etanol Hidratado + Gasolina C</h3>
<a href="https://www.gov.br/anp/shpc/02-cados-abertos.csv">Fevereiro de 2026</a>
<a href="https://www.gov.br/anp/shpc/03.csv">MARÇO DE 2026</a>
<h3>GLP P13</h3>
<a href="https://www.gov.br/anp/shpc/11-glp.csv">Novembro de 2026</a>
<h2>Quatro últimas semanas</h2>
<p>(atualizado em 29/12/2026)</p>
<a href="https://www.gov.br/anp/shpc/qus/a.csv">Óleo Diesel (S-500 e S-10) + GNV</a>
<a href="https://www.gov.br/anp/shpc/qus/b.csv">Etanol Hidratado + Gasolina C</a>
<a href="https://www.gov.br/anp/shpc/qus/c.csv">GLP P13</a>
<label>Compartilhe</label>
<ul><li><a href="https://www.gov.br/anp/pt-br/assuntos/biodiesel">Biodiesel</a></li>
<li><a href="https://www.gov.br/anp/pt-br/assuntos/glp">Revendas de GLP</a></li></ul>
"""
