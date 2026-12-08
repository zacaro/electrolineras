# Electrolineras España (RIPREE) para Home Assistant

[![hacs](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Tests](https://github.com/zacaro/electrolineras/actions/workflows/test.yaml/badge.svg)](https://github.com/zacaro/electrolineras/actions/workflows/test.yaml)
[![Validate](https://github.com/zacaro/electrolineras/actions/workflows/validate.yaml/badge.svg)](https://github.com/zacaro/electrolineras/actions/workflows/validate.yaml)

[🇪🇸 Español](README.md) · [🇬🇧 English](README.en.md) · 🇵🇹 Português

Encontre o **melhor posto de carregamento de VE em Espanha** segundo os seus critérios (perto de si ou ao longo de um
percurso), com dados oficiais do **RIPREE** (MITERD) enriquecidos com o **Open Charge Map**. Os melhores resultados
aparecem como destinos navegáveis na aplicação Home Assistant para **Android Auto**, com o preço do kWh.

> Estado: `0.1.0`, primeira versão funcional. O que cada fonte fornece: [docs/data-sources.es.md](docs/data-sources.es.md) (em espanhol).

## Como funciona

- O registo RIPREE (cerca de 10 000 estações e 36 000 pontos de carregamento) é descarregado uma vez por dia do Ponto
  de Acesso Nacional da DGT e guardado em cache. Inclui localização, operador, tipos de conector, potência e horário,
  **mas não o preço nem a disponibilidade em tempo real**.
- Opcionalmente, uma [chave API gratuita do Open Charge Map](https://openchargemap.org/site/develop/api) acrescenta a
  deteção de postos fora de serviço e o texto da tarifa (convertido para €/kWh quando possível).
- Também pode indicar **preços por operador** (`Iberdrola = 0.45`), que têm prioridade sobre qualquer outro preço.
- Cada *pesquisa* ordena os postos à volta de uma entidade (zona, pessoa ou localizador) e atualiza-se quando esta se move.

## Instalação (HACS)

1. HACS → Integrações → ⋮ → Repositórios personalizados → adicione `https://github.com/zacaro/electrolineras` como *Integração*.
2. Instale **Electrolineras España (RIPREE)** e reinicie o Home Assistant.
3. Definições → Dispositivos e serviços → Adicionar integração → **Electrolineras España (RIPREE)**.
   O primeiro arranque descarrega o registo (~3 MB).

## Configuração

Adicione pesquisas na página da integração (**Adicionar pesquisa**). Cada uma tem:

| Opção | Descrição |
|---|---|
| Origem | `zone`, `person`, `device_tracker` ou `sensor` com coordenadas |
| Raio | Raio de pesquisa em km |
| Potência mínima / conectores / pontos mínimos | Filtros rígidos (Tipo 2, CCS2, CHAdeMO…) |
| Só 24h / só abertos agora | Filtros de horário |
| Preço máximo | Só se aplica quando o preço é conhecido |
| O que priorizar | Equilibrado, mais próximo, mais barato ou mais rápido (pesos da pontuação) |
| Número de sensores | Quantos sensores de «melhor posto» criar (1–10) |

Opções da integração: chave API do Open Charge Map e preços por operador (um por linha, `operador = €/kWh`; o operador
pode ser o código RIPREE, como `ES*TSL`, ou parte do nome).

## Entidades

Por cada pesquisa:

- `sensor.<nome>_1 … _N`: os N melhores postos. Estado = preço em €/kWh (desconhecido se não houver preço).
  Os atributos incluem `latitude`/`longitude`, operador, morada, distância, `max_power_kw`, conectores, pontos,
  `open_now`, `price_source` e `score`. O nome visível é o posto (`Posto · 150 kW · 0,45 €/kWh`) e o `entity_id`
  mantém-se estável.
- `sensor.<nome>_matching_stations`: número e lista de resultados (sem coordenadas).
- Diagnóstico: número de postos no registo.

### Android Auto

A aplicação Home Assistant lista no seu ecrã de navegação as entidades `sensor` com localização. Adicione os sensores
de melhor posto como *favoritos do Android Auto* na aplicação e serão oferecidos como destino.

### Serviço `ripree.find_along_route`

Devolve os postos dentro de um desvio máximo de um percurso (lista de pontos ou linha reta entre `origin` e
`destination`). Aceita os mesmos filtros e devolve `{results: [...]}` com `detour_km` e `route_position_km`.

## Desenvolvimento

O ambiente de testes do HA precisa de um sistema POSIX. No Windows use o WSL:

```bash
scripts/wsl_setup.sh   # uma vez: cria ~/ripree-venv com Python 3.14 + pytest-homeassistant-custom-component
scripts/wsl_test.sh    # executa os testes
```

## Roteiro

- Validar a apresentação no Android Auto (DHU) e no CarPlay (a confirmar se o CarPlay o suporta).
- Disponibilidade em tempo real (feeds DATEX II de estado, se forem publicados, APIs de operadores).
- Desvios reais com um serviço de rotas em vez de linhas retas.
- Reparações por dados desatualizados, diagnósticos, imagens de marca e publicação no repositório predefinido do HACS.

## Traduções

Espanhol, inglês e português.

## Atribuição

RIPREE: Ministerio para la Transición Ecológica y el Reto Demográfico, publicado através do NAP da DGT.
Dados em direto: Open Charge Map. Licença do código: [MIT](LICENSE).
