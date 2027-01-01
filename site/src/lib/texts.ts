import type { Language } from './address';
import type { Fuel, Unit } from './fuels';

const STATES_PT: Record<string, string> = {
  AC: 'no Acre',
  AL: 'em Alagoas',
  AM: 'no Amazonas',
  AP: 'no Amapá',
  BA: 'na Bahia',
  CE: 'no Ceará',
  DF: 'no Distrito Federal',
  ES: 'no Espírito Santo',
  GO: 'em Goiás',
  MA: 'no Maranhão',
  MG: 'em Minas Gerais',
  MS: 'em Mato Grosso do Sul',
  MT: 'em Mato Grosso',
  PA: 'no Pará',
  PB: 'na Paraíba',
  PE: 'em Pernambuco',
  PI: 'no Piauí',
  PR: 'no Paraná',
  RJ: 'no Rio de Janeiro',
  RN: 'no Rio Grande do Norte',
  RO: 'em Rondônia',
  RR: 'em Roraima',
  RS: 'no Rio Grande do Sul',
  SC: 'em Santa Catarina',
  SE: 'em Sergipe',
  SP: 'em São Paulo',
  TO: 'no Tocantins',
};

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
const inEnglish = (state: string) =>
  `in ${(STATES_PT[state] ?? state).replace(/^(em|no|na) /, '')}`;

function spanInPortuguese(year: string, end: string | null): string {
  if (year === end) return `em ${year}`;
  return end ? `de ${year} a ${end}` : `desde ${year}`;
}

function spanInEnglish(year: string, end: string | null): string {
  if (year === end) return `in ${year}`;
  return end ? `from ${year} to ${end}` : `since ${year}`;
}

const pt = {
  title: 'PumpSpread: quanto vale escolher o posto',
  question: 'Quanto vale escolher o posto?',
  brazil: 'Brasil',
  yourCity: 'Sua cidade',
  skip: 'Ir para a resposta',
  otherLanguage: 'English',
  chooseCity: 'Escolher minha cidade',
  changeCity: 'Trocar de cidade',
  fuels: {
    gasoline: 'Gasolina',
    gasoline_additive: 'Gasolina aditivada',
    ethanol: 'Etanol',
    diesel_s10: 'Diesel S10',
    diesel: 'Diesel comum',
    cng: 'GNV',
    lpg: 'Gás de cozinha',
  } satisfies Record<Fuel, string>,
  fuelInText: {
    gasoline: 'gasolina',
    gasoline_additive: 'gasolina aditivada',
    ethanol: 'etanol',
    diesel_s10: 'diesel S10',
    diesel: 'diesel comum',
    cng: 'GNV',
    lpg: 'gás de cozinha',
  } satisfies Record<Fuel, string>,
  fuelsLegend: 'Preço típico. Toque para mudar o combustível',
  notSurveyed: 'sem pesquisa',
  quantity: (amount: number, unit: Unit) =>
    ({
      liter: amount === 1 ? '1 litro' : `${amount} litros`,
      cubic_meter: `${amount} m³`,
      cylinder: amount === 1 ? '1 botijão' : `${amount} botijões`,
    })[unit],
  unitPrice: { liter: 'por litro', cubic_meter: 'por m³', cylinder: 'por botijão de 13 kg' },
  amountLabel: {
    liter: 'Litros no tanque',
    cubic_meter: 'Metros cúbicos no cilindro',
    cylinder: 'Botijões de 13 kg',
  },
  less: 'Diminuir',
  more: 'Aumentar',
  worth: 'Escolher bem o posto vale',
  worthLpg: 'Escolher bem a revenda vale',
  worthTypical: 'Na cidade típica, escolher bem o posto vale',
  worthTypicalLpg: 'Na cidade típica, escolher bem a revenda vale',
  onAmount: (quantity: string, fuel: string) => `em ${quantity} de ${fuel}`,
  typicalTotal: 'No preço típico',
  lowestTotal: 'No mais barato',
  samePrice: (sellers: string) =>
    `Aqui, pelo menos metade ${sellers === 'postos' ? 'dos postos' : 'das revendas'} já cobra o menor preço encontrado. Nem precisa procurar muito.`,
  fewStations: (stations: string) =>
    `A pesquisa só encontrou ${stations}. Com menos de 5, não dá para comparar direito, então não calculamos a economia.`,
  fuelMissing: (fuel: string, city: string) =>
    `A pesquisa não encontrou ${fuel} em ${city} nas últimas quatro semanas. Escolha outro combustível na placa.`,
  noTypical: (fuel: string, sellers: string) =>
    `Nesta semana, nenhuma cidade teve 5 ${sellers} com ${fuel}. Escolha outro combustível na placa.`,
  sellers: (lpg: boolean): string => (lpg ? 'revendas' : 'postos'),
  stations: (count: number, lpg: boolean) =>
    count === 1 ? (lpg ? '1 revenda' : '1 posto') : `${count} ${lpg ? 'revendas' : 'postos'}`,
  stationsIn: (stations: string, week: string) => `Pesquisa em ${stations}, de ${week}`,
  citiesIn: (count: number, sellers: string, week: string) =>
    `${count === 1 ? '1 cidade' : `${count} cidades`} com 5 ${sellers} ou mais, de ${week}`,
  rank: (place: number, of: number) =>
    place === 1
      ? `É a maior economia entre ${of} cidades.`
      : `É a ${place}ª maior economia entre ${of} cidades.`,
  olderWeek: 'Este combustível não apareceu na semana mais nova.',
  thinNewest: (stations: string) =>
    `A semana mais nova só teve ${stations}, então usamos a última com pelo menos 5.`,
  oldData: (days: number) =>
    `Estes preços têm ${days} dias. A pesquisa mais nova ainda não chegou, e o valor na bomba pode ter mudado.`,
  oldPrice: (days: number) => `Estes preços têm ${days} dias, e o valor na bomba pode ter mudado.`,
  outOfSurvey: (city: string) => `A pesquisa não passa por ${city}`,
  leftSurvey: (week: string, chart: boolean) =>
    `A última pesquisa ali foi na semana de ${week}.${chart ? ' Os preços daquela época estão mais abaixo.' : ''}`,
  neverSurveyed: 'A ANP pesquisa cerca de 400 cidades por semana, e esta não é uma delas.',
  nearby: (state: string) => `Cidades pesquisadas ${STATES_PT[state] ?? state}`,
  noneNearby: 'Nenhuma cidade deste estado está na pesquisa agora.',
  unknownCity: 'Não encontramos essa cidade',
  unknownCityHelp: 'O endereço pode ter sido digitado errado. Procure pelo nome.',
  failed: 'Os preços não carregaram',
  failedHelp: 'Confira sua conexão.',
  failedKept: 'O que já estava na tela continua valendo.',
  retry: 'Tentar de novo',
  loading: 'Buscando os preços',
  searchTitle: 'Onde você abastece?',
  searchLabel: 'Nome da cidade',
  searchHint: 'Por exemplo, Curitiba',
  searchCapitals: 'Capitais',
  searchResults: (count: number) => (count === 1 ? '1 cidade' : `${count} cidades`),
  searchFirst: (shown: number, total: number) =>
    `As ${shown} primeiras de ${total} cidades. Digite mais para achar a sua.`,
  searchLoading: 'Buscando a lista de cidades',
  searchNothing: 'Nenhuma cidade com esse nome. Confira a grafia ou tente só o começo.',
  searchOutside: 'fora da pesquisa',
  searchPartial:
    'A lista de cidades não carregou inteira. Confira sua conexão e abra a busca de novo.',
  wholeCountry: 'Ver o Brasil inteiro',
  close: 'Fechar',
  roadTitle: 'Do mais barato ao mais caro',
  roadText: (difference: string, quantity: string) =>
    `A diferença entre os dois extremos da cidade é de ${difference} em ${quantity}.`,
  roadSame: (price: string) => `A pesquisa só encontrou um preço: ${price}.`,
  cheapest: 'Mais barato',
  typical: 'Típico',
  dearest: 'Mais caro',
  typicalHelp: 'Metade cobra até esse valor.',
  gaugeTitle: 'Etanol ou gasolina?',
  ethanolWins: 'Etanol compensa',
  gasolineWins: 'Gasolina compensa',
  gaugeText: (ratio: string, ethanol: string, gasoline: string) =>
    `O etanol a ${ethanol} custa ${ratio} da gasolina, a ${gasoline}.`,
  gaugeCount: (count: number, of: number) =>
    `Etanol compensa em ${count} de ${of} ${of === 1 ? 'cidade' : 'cidades'}`,
  gaugeTypical: (ratio: string) => `Na cidade típica, o etanol custa ${ratio} da gasolina.`,
  gaugeMissing: 'Falta o preço do etanol ou da gasolina nesta cidade para comparar.',
  gaugeWeek: (week: string) => `Pesquisa de ${week}.`,
  gaugeFew: 'Poucos postos pesquisados. Use só como referência.',
  limitLabel: 'Com etanol, seu carro anda',
  limitValue: (limit: number) => `${limit}% do que anda com gasolina`,
  limitHelp:
    'O costume é usar 70%, mas muda de carro para carro. Compare o consumo com os dois e ajuste.',
  hillsTitle: (fuel: string, percent: number, year: string, end: string | null) => {
    const span = spanInPortuguese(year, end);
    return percent === 0
      ? `${fuel}: descontada a inflação, o preço não mudou ${span}`
      : `${fuel}: descontada a inflação, o preço ${percent < 0 ? 'caiu' : 'subiu'} ${Math.abs(percent)}% ${span}`;
  },
  hillsTitleNominal: (fuel: string, times: string, year: string, end: string | null) =>
    end
      ? `${fuel}: o preço cobrado em ${end} era ${times} vezes o de ${year}`
      : `${fuel}: o preço cobrado é ${times} vezes o de ${year}`,
  hillsSameNominal: (fuel: string, year: string, end: string | null) =>
    `${fuel}: o preço cobrado ${spanInPortuguese(year, end)}`,
  hillsPast: (fuel: string) => `${fuel}: os preços enquanto a cidade era pesquisada`,
  hillsReal: (month: string) => `Em dinheiro de ${month}`,
  hillsNominal: 'Como foi cobrado',
  hillsLabel: 'Mês mostrado no gráfico',
  hillsHighest: 'o mais alto',
  hillsGap: 'Onde o chão some, não houve pesquisa.',
  hillsPending: 'A inflação do último mês ainda não saiu.',
  hillsNone: 'Ainda não há um mês completo deste combustível nesta cidade.',
  hillsBrazil: (year: string) =>
    `Mediana das cidades pesquisadas em quase todos os meses desde ${year}. Nem todas aparecem em cada mês, então compare anos, não meses vizinhos.`,
  signTitle: 'Onde escolher bem vale mais',
  signState: (state: string) => capital(STATES_PT[state] ?? state),
  signBrazil: 'No Brasil',
  signNone: 'Nenhuma cidade com economia para mostrar nesta semana.',
  methodTitle: 'De onde vêm estes números',
  method: [
    [
      'Como a economia é calculada?',
      'É a diferença entre o preço típico e o mais barato que a pesquisa encontrou na mesma cidade e na mesma semana, vezes a sua quantidade. O preço típico é a mediana: metade dos postos cobra até aquele valor.',
    ],
    [
      'Qual é o posto mais barato?',
      'O site não mostra. Muitos postos pequenos levam o nome e o endereço de uma pessoa, então jogamos esses dados fora antes de guardar qualquer coisa. O número serve para você saber se vale a pena procurar.',
    ],
    [
      'Os preços são de hoje?',
      'Não. A pesquisa da ANP é semanal e visita parte dos postos, então pode haver um mais barato que ela não viu. A semana aparece junto da resposta.',
    ],
    [
      'Como a inflação entra na conta?',
      'Cada preço antigo é convertido para o dinheiro de hoje pelo IPCA do IBGE. Meses com pesquisa interrompida ficam vazios, em vez de ganhar um valor inventado.',
    ],
    [
      'O site guarda algo sobre mim?',
      'Não. Não há cadastro, cookies nem medição de visitas, e a cidade escolhida não é guardada. O GitHub, que hospeda o site, recebe o seu IP e o nome do arquivo da cidade que você abriu, como qualquer hospedagem.',
    ],
  ] as [string, string][],
  credits:
    'Preços: ANP. Cidades e IPCA: IBGE. Os cálculos são deste projeto, sem ligação com esses órgãos.',
  download: 'Baixar todos os dados',
  code: 'Ver o código',
  licenses: 'Licenças',
};

export type Texts = typeof pt;

const en: Texts = {
  title: 'PumpSpread: what choosing the station is worth',
  question: 'What is the right station worth?',
  brazil: 'Brazil',
  yourCity: 'Your city',
  skip: 'Go to the answer',
  otherLanguage: 'Português',
  chooseCity: 'Choose my city',
  changeCity: 'Change city',
  fuels: {
    gasoline: 'Gasoline',
    gasoline_additive: 'Gasoline with additives',
    ethanol: 'Ethanol',
    diesel_s10: 'Diesel S10',
    diesel: 'Regular diesel',
    cng: 'Natural gas',
    lpg: 'Cooking gas',
  },
  fuelInText: {
    gasoline: 'gasoline',
    gasoline_additive: 'gasoline with additives',
    ethanol: 'ethanol',
    diesel_s10: 'diesel S10',
    diesel: 'regular diesel',
    cng: 'natural gas',
    lpg: 'cooking gas',
  },
  fuelsLegend: 'Typical price. Tap to change the fuel',
  notSurveyed: 'no survey',
  quantity: (amount, unit) =>
    ({
      liter: amount === 1 ? '1 liter' : `${amount} liters`,
      cubic_meter: `${amount} m³`,
      cylinder: amount === 1 ? '1 cylinder' : `${amount} cylinders`,
    })[unit],
  unitPrice: { liter: 'per liter', cubic_meter: 'per m³', cylinder: 'per 13 kg cylinder' },
  amountLabel: {
    liter: 'Liters in the tank',
    cubic_meter: 'Cubic meters in the tank',
    cylinder: '13 kg cylinders',
  },
  less: 'Less',
  more: 'More',
  worth: 'Choosing the right station is worth',
  worthLpg: 'Choosing the right seller is worth',
  worthTypical: 'In the typical city, choosing the right station is worth',
  worthTypicalLpg: 'In the typical city, choosing the right seller is worth',
  onAmount: (quantity, fuel) => `on ${quantity} of ${fuel}`,
  typicalTotal: 'At the typical price',
  lowestTotal: 'At the cheapest',
  samePrice: (sellers) =>
    `Here, at least half of the ${sellers} already charge the lowest price found. No need to look far.`,
  fewStations: (stations) =>
    `The survey only found ${stations}. With fewer than 5 there is no fair comparison, so we do not calculate the saving.`,
  fuelMissing: (fuel, city) =>
    `The survey did not find ${fuel} in ${city} in the last four weeks. Choose another fuel on the sign.`,
  noTypical: (fuel, sellers) =>
    `This week, no city had 5 ${sellers} with ${fuel}. Choose another fuel on the sign.`,
  sellers: (lpg) => (lpg ? 'sellers' : 'stations'),
  stations: (count, lpg) =>
    count === 1 ? (lpg ? '1 seller' : '1 station') : `${count} ${lpg ? 'sellers' : 'stations'}`,
  stationsIn: (stations, week) => `${stations} surveyed, ${week}`,
  citiesIn: (count, sellers, week) =>
    `${count === 1 ? '1 city' : `${count} cities`} with 5 ${sellers} or more, ${week}`,
  rank: (place, of) =>
    place === 1
      ? `The largest saving among ${of} cities.`
      : `Number ${place} in saving among ${of} cities.`,
  olderWeek: 'This fuel was not found in the newest week.',
  thinNewest: (stations) =>
    `The newest week only had ${stations}, so we use the last one with at least 5.`,
  oldData: (days) =>
    `These prices are ${days} days old. The newest survey has not arrived, and the price at the pump may have changed.`,
  oldPrice: (days) =>
    `These prices are ${days} days old, and the price at the pump may have changed.`,
  outOfSurvey: (city) => `The survey does not visit ${city}`,
  leftSurvey: (week, chart) =>
    `The last survey there was in the week of ${week}.${chart ? ' The prices of that time are below.' : ''}`,
  neverSurveyed: 'ANP surveys about 400 cities a week, and this is not one of them.',
  nearby: (state) => `Surveyed cities ${inEnglish(state)}`,
  noneNearby: 'No city of this state is in the survey now.',
  unknownCity: 'We did not find that city',
  unknownCityHelp: 'The address may have a typing mistake. Search by name.',
  failed: 'The prices did not load',
  failedHelp: 'Check your connection.',
  failedKept: 'What was already on the screen is still valid.',
  retry: 'Try again',
  loading: 'Getting the prices',
  searchTitle: 'Where do you fill up?',
  searchLabel: 'City name',
  searchHint: 'For example, Curitiba',
  searchCapitals: 'State capitals',
  searchResults: (count) => (count === 1 ? '1 city' : `${count} cities`),
  searchFirst: (shown, total) => `The first ${shown} of ${total} cities. Type more to find yours.`,
  searchLoading: 'Getting the list of cities',
  searchNothing: 'No city with that name. Check the spelling or type only the beginning.',
  searchOutside: 'not in the survey',
  searchPartial:
    'The list of cities did not load completely. Check your connection and open the search again.',
  wholeCountry: 'See the whole country',
  close: 'Close',
  roadTitle: 'From the cheapest to the most expensive',
  roadText: (difference, quantity) =>
    `The two ends of the city differ by ${difference} on ${quantity}.`,
  roadSame: (price) => `The survey found a single price: ${price}.`,
  cheapest: 'Cheapest',
  typical: 'Typical',
  dearest: 'Most expensive',
  typicalHelp: 'Half of them charge up to this price.',
  gaugeTitle: 'Ethanol or gasoline?',
  ethanolWins: 'Ethanol is worth it',
  gasolineWins: 'Gasoline is worth it',
  gaugeText: (ratio, ethanol, gasoline) =>
    `Ethanol at ${ethanol} costs ${ratio} of gasoline, at ${gasoline}.`,
  gaugeCount: (count, of) =>
    `Ethanol is worth it in ${count} of ${of} ${of === 1 ? 'city' : 'cities'}`,
  gaugeTypical: (ratio) => `In the typical city, ethanol costs ${ratio} of gasoline.`,
  gaugeMissing: 'The price of ethanol or gasoline is missing in this city.',
  gaugeWeek: (week) => `Survey of ${week}.`,
  gaugeFew: 'Few stations surveyed. Use it only as a reference.',
  limitLabel: 'With ethanol, your car goes',
  limitValue: (limit) => `${limit}% of what it goes with gasoline`,
  limitHelp:
    'The custom is 70%, but it changes from car to car. Compare the consumption of both and adjust.',
  hillsTitle: (fuel, percent, year, end) => {
    const change =
      percent === 0 ? 'did not change' : `${percent < 0 ? 'fell' : 'rose'} ${Math.abs(percent)}%`;
    return `${fuel}: after inflation, the price ${change} ${spanInEnglish(year, end)}`;
  },
  hillsTitleNominal: (fuel, times, year, end) =>
    end
      ? `${fuel}: the price charged in ${end} was ${times} times the one of ${year}`
      : `${fuel}: the price charged is ${times} times the one of ${year}`,
  hillsSameNominal: (fuel, year, end) => `${fuel}: the price charged ${spanInEnglish(year, end)}`,
  hillsPast: (fuel) => `${fuel}: the prices while the city was surveyed`,
  hillsReal: (month) => `In money of ${month}`,
  hillsNominal: 'As it was charged',
  hillsLabel: 'Month shown in the chart',
  hillsHighest: 'the highest',
  hillsGap: 'Where the ground is missing, there was no survey.',
  hillsPending: 'The inflation of the last month is not out yet.',
  hillsNone: 'There is no complete month of this fuel in this city yet.',
  hillsBrazil: (year) =>
    `Median of the cities surveyed in almost every month since ${year}. Not all of them appear in each month, so compare years, not neighboring months.`,
  signTitle: 'Where choosing well is worth more',
  signState: (state) => capital(inEnglish(state)),
  signBrazil: 'In Brazil',
  signNone: 'No city has a saving to show this week.',
  methodTitle: 'Where these numbers come from',
  method: [
    [
      'How is the saving calculated?',
      'It is the difference between the typical price and the cheapest one found by the survey in the same city and week, times your quantity. The typical price is the median: half of the stations charge up to it.',
    ],
    [
      'Which station is the cheapest?',
      'The site does not show it. Many small stations carry the name and the address of a person, so we throw this data away before storing anything. The number tells you whether it is worth looking around.',
    ],
    [
      'Are these the prices of today?',
      'No. The ANP survey is weekly and visits part of the stations, so there may be a cheaper one it did not see. The week is shown with the answer.',
    ],
    [
      'How does inflation enter?',
      'Each old price is converted to the money of today by the IPCA index of IBGE. Months with an interrupted survey stay empty instead of getting an invented value.',
    ],
    [
      'Does the site keep anything about me?',
      'No. There is no account, cookie or visit counter, and the chosen city is not stored. GitHub, which hosts the site, receives your IP address and the name of the city file you opened, as any host does.',
    ],
  ],
  credits:
    'Prices: ANP. Cities and IPCA: IBGE. The calculations are from this project, which has no link with them.',
  download: 'Download all the data',
  code: 'See the code',
  licenses: 'Licenses',
};

export const TEXTS: Record<Language, Texts> = { pt, en };
