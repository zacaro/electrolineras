# Electrolineras España (RIPREE) para Home Assistant

[![hacs](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://hacs.xyz)
[![Tests](https://github.com/zacaro/electrolineras/actions/workflows/test.yaml/badge.svg)](https://github.com/zacaro/electrolineras/actions/workflows/test.yaml)
[![Validate](https://github.com/zacaro/electrolineras/actions/workflows/validate.yaml/badge.svg)](https://github.com/zacaro/electrolineras/actions/workflows/validate.yaml)

[🇪🇸 Español](README.md) · [🇬🇧 English](README.en.md) · 🇵🇹 Português

Encontre o **melhor posto de carregamento de VE em Espanha** segundo os seus critérios (perto de si ou ao longo de um
percurso), com dados oficiais do **RIPREE** (MITERD) enriquecidos com o **Open Charge Map**. Os melhores resultados
aparecem como destinos navegáveis na aplicação Home Assistant para **Android Auto**, com o preço do kWh.

> Estado: `0.1.0`, primeira versão funcional ([alterações](CHANGELOG.md)). O que cada fonte fornece: [docs/data-sources.es.md](docs/data-sources.es.md) (em espanhol).

## Como funciona

- O registo RIPREE (cerca de 10 000 estações e 36 000 pontos de carregamento) é descarregado uma vez por dia do Ponto
  de Acesso Nacional da DGT e guardado em cache. Inclui localização, operador, tipos de conector, potência e horário,
  **mas não o preço nem a disponibilidade em tempo real**.
- Opcionalmente, uma [chave API gratuita do Open Charge Map](https://openchargemap.org/site/develop/api) acrescenta a
  deteção de postos fora de serviço e o texto da tarifa (convertido para €/kWh quando possível).
- Também pode indicar **preços por operador** (`Iberdrola = 0.45`), que têm prioridade sobre qualquer outro preço.
- Cada *pesquisa* ordena os postos à volta de uma entidade (zona, pessoa ou localizador) e atualiza-se quando esta se move.

## Instalação (HACS)

[![Abra o seu Home Assistant e instale este repositório através do HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=zacaro&repository=electrolineras&category=integration)

O botão abre o seu Home Assistant (da primeira vez pede o URL da sua instância) e leva-o a este repositório no HACS. Ou manualmente:

1. HACS → Integrações → ⋮ → Repositórios personalizados → adicione `https://github.com/zacaro/electrolineras` como *Integração*.
2. Instale **Electrolineras España (RIPREE)** e reinicie o Home Assistant.
3. Definições → Dispositivos e serviços → Adicionar integração → **Electrolineras España (RIPREE)**, ou diretamente com este botão:
   [![Adicione esta integração ao seu Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ripree)
   O primeiro arranque descarrega o registo (~3 MB).

## Configuração

Adicione pesquisas na página da integração (**Adicionar pesquisa**). Cada uma tem:

| Opção | Descrição |
|---|---|
| Origem | `zone`, `person`, `device_tracker` ou `sensor` com coordenadas |
| Raio | Raio de pesquisa em km |
| Potência mínima / conectores / pontos mínimos | Filtros rígidos (Tipo 2, CCS2, CHAdeMO…) |
| Só 24h / só abertos agora | Filtros de horário |
| Só operacionais / só públicos | Usam o estado e o tipo de uso do Open Charge Map: «operacionais» exige que o OCM confirme que funciona (sem chave do OCM não haverá resultados); «públicos» exclui os que o OCM indique como privados. O RIPREE não informa o tipo de acesso |
| Só com preço conhecido | Exclui os postos sem preço (do OCM ou dos seus preços por operador) |
| Só com pagamento direto | Só postos que o RIPREE indica aceitarem cartão bancário ou NFC, sem app nem cartão RFID. Os postos sem dados de pagamento são excluídos |
| Preço máximo | Só se aplica quando o preço é conhecido |
| O que priorizar | Equilibrado, mais próximo, mais barato ou mais rápido (pesos da pontuação) |
| Número de sensores | Quantos sensores de «melhor posto» criar (1–9) |

Opções da integração: chave API do Open Charge Map e preços por operador (um por linha, `operador = €/kWh`; o operador
pode ser o código RIPREE, como `ES*TSL`, ou parte do nome).

## Entidades

Por cada pesquisa:

- `sensor.<nome>_1 … _N`: os N melhores postos. Estado = preço em €/kWh (desconhecido se não houver preço).
  Os atributos incluem `latitude`/`longitude`, operador, morada, distância, `max_power_kw`, `power_tier`, conectores,
  pontos, `open_now`, `price_source` e `score`. O `entity_id` mantém-se estável.
- `sensor.<nome>_matching_stations`: número e lista de resultados (sem coordenadas).
- `geo_location.<nome>_1 … _N`: um marcador por posto (estado = distância em km), para o **mapa nativo** do HA.
- Diagnóstico: número de postos no registo.

### Nomes e ícones no carro

O Android Auto **ordena as entidades alfabeticamente pelo nome**, corta o nome a cerca de 13 caracteres e mostra o
estado (o preço) por baixo. Por isso o nome é `posição - nome do posto` (p. ex. `1 - Mercado de abastos`): a posição
vai primeiro para que a ordem alfabética coincida com o ranking e para que apareçam antes de outras entidades. Se o
nome do RIPREE for apenas um código, usa-se a morada. Por isso o máximo é de 9 sensores por pesquisa (`10`
ordenar-se-ia antes de `2`).

A potência é indicada pelo ícone, calculada com os conectores que filtrou: menos de 22 kW `battery-charging-low`, de
22 a 50 kW `battery-charging-medium` e 50 kW ou mais `battery-charging-high`. A cor é decidida pela aplicação do
carro, não pela integração.

### Ligações e mapa

Cada posto inclui nos atributos `maps_url` (Google Maps) e, se coincidir com um ponto do Open Charge Map, `ocm_url`.
O HA não mostra os atributos como ligações, mas pode usá-los num cartão Markdown:

```yaml
type: markdown
content: >
  {% for s in state_attr('sensor.casa_matching_stations', 'stations') %}
  - [{{ s.operator }} · {{ s.max_power_kw }} kW]({{ s.maps_url }})
    {%- if s.ocm_url %} ([OCM]({{ s.ocm_url }})){% endif %}
  {% endfor %}
```

Os marcadores `geo_location` aparecem automaticamente no painel **Mapa** do HA. Para um cartão de mapa próprio use
`geo_location_sources: [ripree]` ou liste diretamente os sensores (têm `latitude`/`longitude`).

### Android Auto

A aplicação Home Assistant lista no seu ecrã de navegação as entidades `sensor` com localização. Adicione os sensores
de melhor posto como *favoritos do Android Auto* na aplicação e serão oferecidos como destino.

A integração dá-lhe a referência para decidir: posição, ícone, preço e distância **em linha reta** desde a sua origem.
O percurso e a distância reais são calculados pela sua aplicação de navegação (Waze, Google Maps…) quando escolhe o posto.

### Serviço `ripree.find_along_route`

Encontra postos perto do seu trajeto. Indica-se o percurso como uma lista de pontos (`route`) ou como `origin` e
`destination`, e devolve os postos que ficam dentro de um desvio máximo (`max_detour_km`). Aceita os mesmos filtros e
devolve `{results: [...]}` com `detour_km` e `route_position_km`.

Com `origin` e `destination` o trajeto de referência é o troço direto entre ambos, e os desvios medem-se em linha reta:
é uma referência para comparar e ordenar postos, e a aplicação de navegação trata do caminho exato. Se conhece o
itinerário, indique-o em `route` com os pontos que quiser.


## Avisos e diagnósticos

- **Chave do Open Charge Map rejeitada:** o Home Assistant abre um fluxo de reautenticação para introduzir uma chave nova.
  Entretanto a pesquisa continua com os dados do RIPREE e não volta a tentar com a chave errada.
- **Registo desatualizado:** se o registo RIPREE não for atualizado há mais de 3 dias, aparece um aviso em
  *Definições → Sistema → Reparações*. É descarregado a cada 24 h e o aviso desaparece quando volta a atualizar.
- **Origem sem localização:** se a entidade de origem de uma pesquisa não tiver coordenadas durante cerca de 45 minutos,
  também aparece um aviso com o seu nome.
- **Diagnósticos:** na página da integração, *Descarregar diagnósticos* inclui o estado do registo, os critérios e os
  resultados de cada pesquisa. A chave do OCM e a localização da origem são ocultadas.

## Traduções

Espanhol, inglês e português.

## Aviso

- Projeto não oficial: não está afiliado nem é apoiado pelo MITERD, pela DGT ou pelo Open Charge Map.
- Parte do código e da documentação foi desenvolvida com a ajuda de ferramentas de IA, e foi revista e testada pelo autor.
- Os dados do RIPREE e do Open Charge Map podem estar desatualizados ou incorretos (estado, preço, acesso). Os preços por operador são introduzidos por si.
- Não manipule o ecrã do carro enquanto conduz.
- O software é fornecido «tal como está», sem garantias (ver a [licença MIT](LICENSE)).

## Atribuição

RIPREE: Ministerio para la Transición Ecológica y el Reto Demográfico, publicado através do NAP da DGT.
Dados em direto: Open Charge Map. Licença do código: [MIT](LICENSE).
