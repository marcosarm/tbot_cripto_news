# Contrato de agregacao da coorte de publicacao

## Status e fronteira

Este contrato v1 foi fixado em 2026-07-15 para a coorte BIO, WLFI e ZEC antes de calcular qualquer estatistica combinada. Os resultados individuais e seus controles ja eram conhecidos quando o contrato foi escrito. Portanto, a proxima rodada sera uma analise exploratoria predefinida, nao uma pre-registracao confirmatoria nem evidencia fora da amostra.

A analise permanece `research_only`. Ela nao autoriza `btengine`, paper trading, trading real, ordens, escolha de alavancagem, promocao de estrategia ou alegacao de sinal long/short executavel.

O arquivo estruturado canonico e `config/publication_cohort_aggregation_contract.json`. Alterar universo, horizontes, metricas, limiares ou tratamento de dados exige uma nova versao do contrato antes de recalcular a coorte. A versao anterior nao deve ser sobrescrita retroativamente.

## Universo congelado

Cada linha abaixo representa exatamente um evento real e recebe um voto por horizonte:

| ativo | evento | anuncio -> mercado medido | ancora |
| --- | --- | --- | --- |
| BIO | `6c4dbba3d1edeeb787290aa09b775b14d1c95b9c1f2bcc29194e41242cf47b19` | `BIOUSDC -> BIOUSDT` | `published_at` |
| WLFI | `f6aa2d132e9a5db0ab9fb16e605cfa3b8c37a56e8bfec0638ed0f4a49b3c9410` | `WLFIUSDC -> WLFIUSDT` | `published_at` |
| ZEC | `99582d8b8784f6e74b11df7a3acf28f06ebdfeb422acb3527766747634852d5d` | `ZECUSDC -> ZECUSDT` | `published_at` |

Os tres mapeamentos exigem mercado USD-M Futures pre-existente antes da publicacao, vela anterior verificavel, primeira vela causal no minuto seguinte e 30 controles semanais do proprio mercado. Os controles preservam dia da semana, horario UTC e deslocamento intraminuto. `BTCUSDT` e o benchmark comum.

Nao entram outros anuncios, mercados correlatos, listagens iniciais sem mercado anterior, eventos repetidos artificialmente nem pesos por liquidez, capitalizacao, volume ou tamanho da excursao. Uma observacao em cinco horizontes continua sendo um evento, nao cinco eventos independentes.

## Unidade e horizontes

- Unidade de voto: `event_id` unico.
- Peso: `1/3` por evento elegivel dentro de cada horizonte.
- Horizontes: `300`, `900`, `3600`, `14400` e `86400` segundos.
- Cada horizonte e analisado separadamente. Nao e permitido juntar horizontes nem escolher o melhor depois de observar os resultados.
- A linha so e elegivel quando evento, benchmark e 30 controles tem cobertura completa para o horizonte.
- Ausencias nao sao imputadas. Um horizonte incompleto deve registrar `incomplete_cohort` e seu `n` real, sem substituir o evento ou renormalizar a coorte como se estivesse completa.

## Movimento e magnitude

A medida formal por evento e `event_percentile_vs_controls`, calculada com `max_abs_excursion_bps` contra os 30 controles do mesmo ativo e horizonte. Ela mede excepcionalidade do movimento, nao direcao e nao retorno executavel.

Para cada horizonte, a saida combinada permitida deve conter somente:

- `event_count` e a lista dos tres `event_id`;
- percentil de cada evento contra seus proprios controles;
- mediana, minimo e maximo dos tres percentis;
- contagem e proporcao com percentil `>= 0.90`;
- contagem e proporcao com percentil `= 1.00`.

Nao calcular media de excursao em bps entre ativos, soma de retornos, carteira equiponderada, indice composto, ranking global ou score que misture percentil, magnitude e direcao. Os bps individuais podem ser preservados apenas como diagnostico por evento.

## Consistencia direcional

A direcao descritiva e derivada somente de `excess_return_bps` contra `BTCUSDT` no mesmo horizonte:

- `long` quando `excess_return_bps > 0`;
- `short` quando `excess_return_bps < 0`;
- `neutral` quando `excess_return_bps = 0`.

Para cada horizonte, registrar contagens `long`, `short` e `neutral`, a direcao majoritaria e sua proporcao. Empate ou ausencia de maioria vira `mixed`. Direcao nao altera o percentil de excursao e nao recebe peso pela magnitude em bps. `directional_bias` do comparador existente pode ser exibido para auditoria, mas nao substitui essa regra porque ele resume retorno bruto, nao excesso contra BTC.

## Interpretacao predefinida

Com tres eventos, toda saida combinada deve manter:

- `sample_status=thin_event_sample`;
- `baseline_verdict=needs_more_data`;
- `research_only=true`;
- `real_trading=false`;
- `paper_trading=false`;
- `promotion_claim=false`.

Nem unanimidade direcional, nem tres percentis acima de p90, nem qualquer valor individual extremo remove esses bloqueios. Nao calcular p-valor, significancia, intervalo confirmatorio ou probabilidade de lucro com esta amostra. O limiar minimo para reavaliar uma analise formal continua sendo pelo menos 10 eventos reais independentes e elegiveis, com pelo menos 30 controles completos por evento e horizonte, sob um contrato futuro definido antes de ver os novos resultados.

## Saida e validacao

A proxima implementacao deve ler os CSVs congelados no JSON canonico, validar seus SHA-256, rejeitar `event_id`, mercado, horizonte ou quantidade de controles divergente e produzir CSV, JSON, Markdown e um `audit.json`. A reproducao deve ser byte a byte identica. Qualquer falha de hash, cobertura ou cardinalidade bloqueia a agregacao em vez de degradar silenciosamente a amostra.

Os controles reduzem sazonalidade semanal e intradiaria, mas nao provam ausencia de outras noticias, choques macroeconomicos ou eventos da exchange. Os tres ativos tambem nao formam uma amostra aleatoria do universo cripto. Essas limitacoes devem acompanhar toda saida derivada deste contrato.
