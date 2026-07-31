# Contrato de agregacao da coorte de publicacao v2

## Status e fronteira

Este contrato v2 foi fixado em 2026-07-15 para BIO, WLFI, ZEC e PENGU, depois de os resultados individuais e seus 30 controles por evento e horizonte ja serem conhecidos. Trata-se de analise exploratoria, nao de pre-registracao confirmatoria ou evidencia fora da amostra.

A fronteira continua `research_only`: nao autoriza `btengine`, paper trading, trading real, ordens, alavancagem, promocao de estrategia ou alegacao de sinal long/short executavel. O v1 em `config/publication_cohort_aggregation_contract.json` permanece imutavel; o JSON estruturado deste contrato e `config/publication_cohort_aggregation_contract_v2.json`.

## Universo congelado

| ativo | evento | anuncio -> mercado medido | ancora | controles |
| --- | --- | --- | --- | ---: |
| BIO | `6c4dbba3d1edeeb787290aa09b775b14d1c95b9c1f2bcc29194e41242cf47b19` | `BIOUSDC -> BIOUSDT` | `published_at` | 30 |
| WLFI | `f6aa2d132e9a5db0ab9fb16e605cfa3b8c37a56e8bfec0638ed0f4a49b3c9410` | `WLFIUSDC -> WLFIUSDT` | `published_at` | 30 |
| ZEC | `99582d8b8784f6e74b11df7a3acf28f06ebdfeb422acb3527766747634852d5d` | `ZECUSDC -> ZECUSDT` | `published_at` | 30 |
| PENGU | `e357184af7861f18a8cd5e048d03c8d8124b38058d8409add9728343485c7d6d` | `PENGUUSDC -> PENGUUSDT` | `published_at` | 30 |

Cada evento recebe um voto de igual peso por horizonte. Todos exigem mercado USD-M pre-existente antes da publicacao, vela anterior verificavel, primeira vela causal no minuto seguinte e controles semanais que preservam dia da semana, horario UTC e deslocamento intraminuto. `BTCUSDT` e o benchmark comum. Para PENGU, a evidencia oficial da listagem anterior de `PENGUUSDT` e a cobertura dos controles constam nos audits congelados; nenhum Git comunitario foi aceito como fonte oficial do projeto.

## Regras de calculo

- Horizontes separados: `300`, `900`, `3600`, `14400` e `86400` segundos. Nao ha pooling nem escolha posterior do melhor horizonte.
- A metrica formal e o percentil de `max_abs_excursion_bps` contra os 30 controles do mesmo ativo e horizonte.
- Direcao e somente o sinal de `excess_return_bps` contra `BTCUSDT`; ela nao recebe peso por magnitude e nao altera o percentil.
- A saida permitida traz contagem, percentis individuais, mediana, minimo, maximo, contagens/taxas `>= p90` e `= 1`, alem das contagens direcionais e da maioria.
- Sao proibidos media de excursao entre ativos, soma de retornos, carteira equiponderada, score composto, ranking global e estatistica confirmatoria.

## Validacao e interpretacao

O agregador valida os nove insumos fixados por SHA-256, as 20 chaves `event_id`/horizonte, mercados, excursao, quatro comparadores, tres audits de controle e exatamente 30 controles por evento e horizonte. As duas fontes de medicao sao mantidas separadas e qualquer chave repetida ou ausente bloqueia a execucao. A reproducao exigida e byte a byte para CSV, JSON, Markdown e audit.

Mesmo com quatro eventos, toda linha preserva `sample_status=thin_event_sample`, `baseline_verdict=needs_more_data`, `research_only=true`, `real_trading=false`, `paper_trading=false` e `promotion_claim=false`. O limiar minimo para reconsideracao formal continua sendo dez eventos independentes e elegiveis sob um contrato futuro definido antes de observar esses novos resultados.
