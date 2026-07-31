# News Sensitivity Discovery

Esta fase existe para escolher ativos antes de insistir em novos backtests no `btengine`.

## Recomendacao pratica

Nao selecionar a proxima cripto por intuicao, ranking visual no CoinMarketCap ou um unico caso como `XRPUSDC`. O fluxo pragmatico passa a ser:

1. montar um universo candidato de pares negociaveis na Binance;
2. coletar eventos com horario auditavel;
3. incluir repositorios GitHub oficiais dos projetos como fonte de pesquisa;
4. baixar candles historicos publicos para esses pares;
5. medir a reacao pos-evento em janelas fixas;
6. ranquear ativos/tipos de evento;
7. enviar apenas os melhores candidatos para `btengine`.

O CoinMarketCap e o CoinGecko entram como cross-check ou fonte complementar quando houver API/licenca adequada. Para o primeiro ranking, a fonte primaria de preco deve ser Binance, porque o destino inicial de validacao e execucao simulada tambem e Binance.

## Fontes de preco

- Binance spot klines: endpoint publico `GET /api/v3/klines`.
- Binance USD-M futures klines: endpoint publico `GET /fapi/v1/klines`.
- CoinMarketCap OHLCV historico: opcional para validacao externa quando houver acesso de API.
- CoinGecko market chart/range: opcional para validacao externa quando houver acesso de API e mapeamento confiavel de `symbol` para `coin id`.

Evitar usar print ou leitura manual de grafico como dado primario. Se um grafico visual sugerir uma cripto interessante, transformar isso em evento + horario + candle antes de entrar na fila de estudo.

## Universo inicial sugerido

O universo abaixo e hipotese de pesquisa, nao conclusao:

- Controles liquidos: `BTCUSDT`, `ETHUSDT`, `BNBUSDT`.
- L1/L2 de alto beta: `SOLUSDT`, `SUIUSDT`, `APTUSDT`, `AVAXUSDT`, `SEIUSDT`, `TIAUSDT`.
- Infra/oraculos/AI: `LINKUSDT`, `INJUSDT`, `RENDERUSDT`, `FETUSDT`.
- L2 Ethereum: `ARBUSDT`, `OPUSDT`, `STRKUSDT`.
- Ativos sensiveis a narrativa/regulatorio/comunidade: `XRPUSDT`, `DOGEUSDT`.

Pares USDC devem ser usados quando o evento ou a liquidez real estiverem no par USDC, por exemplo `XRPUSDC`.

## Eventos que devem entrar

Priorizar eventos com horario claro:

- listagens spot/futures;
- delistagens e restricoes;
- upgrades, hard forks, mainnet e releases;
- token unlocks e snapshots;
- airdrops e launchpool/launchpad;
- comunicados regulatorios;
- incidentes de seguranca;
- promocoes de fee/liquidez.
- releases, tags e commits relevantes em repositorios GitHub oficiais dos projetos.

Eventos sem `event_time` continuam uteis para corpus textual, mas nao devem entrar no ranking de reacao ate receberem um horario operacional auditavel.
Commits de GitHub entram com `event_type=github_commit` e devem ser tratados como sinal fraco ate que o texto, a recorrencia e o movimento pos-evento provem utilidade. Releases costumam ser menos ruidosos e entram como `github_release`; tags sem horario publicado entram como contexto observado, nao como timestamp operacional.

## Comandos

Baixar candles publicos da Binance:

```powershell
python -m tbot_cripto_news.cli collect-binance-klines --symbol SOLUSDT --market spot --interval 1m --start 2026-01-01T00:00:00Z --end 2026-01-08T00:00:00Z --output data/market/binance/SOLUSDT_1m.csv
```

Coletar eventos de repositórios oficiais cadastrados:

```powershell
python -m tbot_cripto_news.cli collect-github --sources config/sources.json --output data/raw/news_events.jsonl --limit-per-source 10
```

Coletar uma janela historica controlada de GitHub para candidatos especificos:

```powershell
python -m tbot_cripto_news.cli collect-github --sources config/sources.json --source-id go_ethereum_github_commits --source-id solana_agave_github --output data/raw/github_eth_sol_events_20260707.jsonl --github-since 2026-05-01T00:00:00Z --github-until 2026-07-07T00:00:00Z --per-event-limit 80 --max-pages 1
```

Coletar uma janela SOL expandida com repositórios ativos do ecossistema:

```powershell
python -m tbot_cripto_news.cli collect-github --sources config/sources.json --source-id solana_agave_github --source-id solana_simd_github --source-id firedancer_github --source-id jito_solana_github --output data/raw/github_sol_expanded_events_20260707.jsonl --github-since 2026-05-01T00:00:00Z --github-until 2026-07-07T00:00:00Z --per-event-limit 80 --max-pages 1
```

Coletar e separar anuncios oficiais da Binance por tipo de impacto direto:

```powershell
python -m tbot_cripto_news.cli collect-binance-announcements --sources config/sources.json --output data/raw/binance_announcements_events.jsonl
python -m tbot_cripto_news.cli collect-binance-announcements --sources config/sources.json --cms-list --page-size 50 --max-pages 2 --output data/raw/binance_announcements_events.jsonl
python -m tbot_cripto_news.cli collect-binance-announcements --sources config/sources.json --cms-list --page-size 20 --max-pages 5 --title-event-type binance_futures_listing --max-detail-candidates 10 --skip-existing-output-codes --request-delay-s 3 --detail-retries 1 --skip-list-errors --skip-detail-errors --output runs/binance_announcements_cms_backfill_20260709/futures_candidate_announcements.jsonl
python -m tbot_cripto_news.cli filter-events --input data/raw/binance_announcements_events.jsonl --output runs/binance_announcements_listing_research/listings.jsonl --source-id binance_announcements --event-type binance_listing
python -m tbot_cripto_news.cli filter-events --input data/raw/binance_announcements_events.jsonl --output runs/binance_announcements_listing_research/futures_listings.jsonl --source-id binance_announcements --event-type binance_futures_listing
python -m tbot_cripto_news.cli filter-binance-announcements --input runs/binance_announcements_listing_research/listings.jsonl --events-output runs/binance_announcements_listing_research/filtered_listings.jsonl --audit-output runs/binance_announcements_listing_research/listing_filter_audit.csv --report-output runs/binance_announcements_listing_research/listing_filter_report.md --event-type binance_listing --quote-asset USDT --quote-asset USDC
python -m tbot_cripto_news.cli filter-binance-announcements --input runs/binance_announcements_listing_research/futures_listings.jsonl --events-output runs/binance_announcements_listing_research/filtered_futures_listings.jsonl --audit-output runs/binance_announcements_listing_research/futures_listing_filter_audit.csv --report-output runs/binance_announcements_listing_research/futures_listing_filter_report.md --event-type binance_futures_listing --quote-asset USDT --quote-asset USDC
```

O primeiro comando usa o canal publico oficial do Telegram para posts recentes; o segundo usa a lista publica do CMS da Binance para ampliar o backfill historico sem precisar informar `article-code` manualmente. Em rodadas com risco de rate limit, `--max-detail-candidates` limita quantos artigos candidatos serao detalhados depois do pre-filtro de titulo, enquanto `--limit-per-source` continua limitando quantos eventos validos serao escritos. Para lotes consecutivos, `--skip-existing-output-codes` pula `metadata.binance_article_code` ja presente no arquivo de saida, e `--exclude-article-code`/`--exclude-article-code-file` permite carregar checklists externos de codigos ja vistos. Essas exclusoes acontecem antes de consumir o limite de candidatos, entao o proximo lote avanca para novos artigos. O JSON de saida reporta `exclude_article_code_count`, `cms_excluded_candidate_count`, `cms_detail_candidate_count`, `cms_detail_attempt_count`, `cms_list_errors` e `cms_detail_errors` para separar falta real de candidatos, lote repetido e falha por API. Os tipos normalizados atuais incluem `binance_listing`, `binance_futures_listing`, `binance_delisting`, `binance_launchpool`, `binance_airdrop`, `binance_zero_fee_promotion`, `binance_maintenance`, `binance_earn_staking` e `binance_other`. O filtro Binance posterior rejeita bStocks/TradFi/stock trading, margem, simbolos operacionais/stablecoin e horarios retrospectivos, e grava `metadata.symbols` com pares USDT/USDC sobreviventes para a auditoria de candles. Esta classificacao e apenas pre-processamento para descoberta; ela nao cria edge e nao autoriza promocao para `btengine`, paper ou live.

Auditar cobertura evento -> candle antes de ranquear sensibilidade:

```powershell
python -m tbot_cripto_news.cli audit-event-candle-coverage --input runs/binance_announcements_listing_research/filtered_listings.jsonl --candles-dir data/market/binance --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --output runs/binance_announcements_listing_research/filtered_listing_candle_coverage.csv --report-output runs/binance_announcements_listing_research/filtered_listing_candle_coverage.md
```

Use apenas linhas `covered` no primeiro ranking de sensibilidade. Linhas `partial_window` so devem entrar se o horizonte for reduzido para a janela coberta. `missing_candles`, `empty_candles` e simbolos nao cripto, por exemplo bStocks/TradFi, sao bloqueios de preparo de dados; nao sao evidencia negativa de mercado.
Linhas `retrospective_event_time` ficam bloqueadas mesmo quando existe candle, porque o horario de evento declarado antecede a publicacao observada e criaria vazamento temporal.

Gerar ranking de sensibilidade para eventos ja coletados:

```powershell
python -m tbot_cripto_news.cli build-news-sensitivity --input data/raw/news_events.jsonl --candles-dir data/market/binance --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --benchmark-symbol BTCUSDT --benchmark-candles data/market/binance/BTCUSDT_1m.csv --report-output data/processed/discovery/news_sensitivity_report.md
```

Comparar o ranking contra horarios-controle sem evento:

```powershell
python -m tbot_cripto_news.cli compare-news-sensitivity-baseline --event-rows runs/github_eth_sol_sensitivity_20260707/news_sensitivity_events.csv --baseline-rows runs/github_eth_sol_baseline_20260707/baseline_sensitivity_events.csv --symbol ETHUSDT --symbol SOLUSDT --event-type github_commit --event-type github_release --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --min-events 10 --min-baselines 30 --output runs/github_eth_sol_baseline_20260707/news_sensitivity_baseline_comparison.csv --report-output runs/github_eth_sol_baseline_20260707/news_sensitivity_baseline_comparison.md
```

Filtrar eventos GitHub por impacto textual/tecnico antes de repetir a comparacao:

```powershell
python -m tbot_cripto_news.cli filter-github-impact --input data/raw/github_eth_sol_events_20260707.jsonl --score-output runs/github_sol_impact_filter_20260707/github_impact_scores.csv --events-output runs/github_sol_impact_filter_20260707/filtered_events.jsonl --report-output runs/github_sol_impact_filter_20260707/github_impact_report.md --asset SOL --symbol SOLUSDT --event-type github_commit --event-type github_release --min-impact-score 3
```

Separar a fila filtrada por `source_id` antes de repetir o ranking:

```powershell
python -m tbot_cripto_news.cli filter-events --input runs/github_sol_expanded_impact_filter_20260707/filtered_events.jsonl --output runs/github_sol_source_split_20260707/solana_agave_github/filtered_events.jsonl --source-id solana_agave_github --asset SOL --symbol SOLUSDT --event-type github_commit --event-type github_release
```

Repetir o ranking e o baseline usando apenas os eventos filtrados:

```powershell
python -m tbot_cripto_news.cli build-news-sensitivity --input runs/github_sol_impact_filter_20260707/filtered_events.jsonl --candles-dir runs/github_eth_sol_sensitivity_20260707/candles --horizon-s 3600 --benchmark-symbol BTCUSDT --benchmark-candles runs/github_eth_sol_sensitivity_20260707/candles/BTCUSDT_1m.csv --min-events 10 --event-output runs/github_sol_impact_filter_20260707/news_sensitivity_events.csv --score-output runs/github_sol_impact_filter_20260707/news_sensitivity_scores.csv --report-output runs/github_sol_impact_filter_20260707/news_sensitivity_report.md
python -m tbot_cripto_news.cli compare-news-sensitivity-baseline --event-rows runs/github_sol_impact_filter_20260707/news_sensitivity_events.csv --baseline-rows runs/github_eth_sol_baseline_20260707/baseline_sensitivity_events.csv --symbol SOLUSDT --event-type all --event-type github_commit --event-type github_release --horizon-s 3600 --min-events 10 --min-baselines 30 --output runs/github_sol_impact_filter_20260707/news_sensitivity_baseline_comparison.csv --report-output runs/github_sol_impact_filter_20260707/news_sensitivity_baseline_comparison.md
```

Saidas padrao:

- `data/processed/discovery/news_sensitivity_events.csv`
- `data/processed/discovery/news_sensitivity_scores.csv`
- `data/processed/discovery/news_sensitivity_report.md`

Gerar uma rodada GitHub isolada para verificar se repositorios oficiais estao movendo preco:

```powershell
python -m tbot_cripto_news.cli build-news-sensitivity --input data/raw/github_project_events_20260706.jsonl --candles-dir runs/github_news_sensitivity_20260706/candles --horizon-s 3600 --horizon-s 14400 --benchmark-symbol BTCUSDT --benchmark-candles runs/github_news_sensitivity_20260706/candles/BTCUSDT_1m.csv --min-events 2 --event-output runs/github_news_sensitivity_20260706/news_sensitivity_events.csv --score-output runs/github_news_sensitivity_20260706/news_sensitivity_scores.csv --report-output runs/github_news_sensitivity_20260706/news_sensitivity_report.md
```

Snapshot local de 2026-07-07:

- entrada: `data/raw/github_project_events_20260706.jsonl`;
- manifesto: `data/processed/manifests/github_project_events_20260706_manifest.json`;
- hash da entrada: `ba722dd51fcd2d4dabc9113cb0671bd70ce467db2233fc3d25aed0a2b0cd62e2`;
- eventos GitHub: 10, todos em 2026-07-06, cobrindo `BTC`, `ETH`, `BNB`, `XRP` e `SOL`;
- candles da rodada: `runs/github_news_sensitivity_20260706/candles`;
- resultado: 24 linhas evento-horizonte e 26 scores, sem skips;
- top 4h por score: `ETHUSDT` 283.2456 bps, `SOLUSDT` 217.8545 bps, `BNBUSDT` 183.5783 bps;
- status: `research_only`, sem promocao para paper/live.

Leitura pratica: GitHub entrou como fonte util para descoberta, mas a amostra ainda e muito pequena. `ETHUSDT` e `SOLUSDT` devem ser os primeiros candidatos de pesquisa para ampliar coleta historica de repositorios; `BNBUSDT` fica em observacao porque misturou 1 release e 1 commit. Commits isolados continuam ruidosos e nao devem virar tese de trade sem filtro textual, recorrencia por repositorio e baseline contra horarios sem evento.

Snapshot ETH/SOL expandido de 2026-07-07:

- entrada: `data/raw/github_eth_sol_events_20260707.jsonl`;
- manifesto: `data/processed/manifests/github_eth_sol_events_20260707_manifest.json`;
- hash da entrada: `73fc72b4719f2ee4a21879944042ab47e92fd596c47a669e7141d9e14464da73`;
- janela de evento: `2026-05-08T19:56:47+00:00` ate `2026-07-06T20:17:31+00:00`;
- eventos: 173 total, sendo 80 de `go_ethereum_github_commits` e 93 de `solana_agave_github`;
- tipos: 160 `github_commit` e 13 `github_release`;
- candles: `runs/github_eth_sol_sensitivity_20260707/candles`, com 86.461 linhas por simbolo para `ETHUSDT`, `SOLUSDT` e benchmark `BTCUSDT`;
- ranking: `runs/github_eth_sol_sensitivity_20260707/news_sensitivity_report.md`;
- resultado: 519 linhas evento-horizonte e 15 scores, sem skips.

Top scores da rodada expandida:

| symbol | event_type | horizonte | eventos | score | mediana excursao max bps | excesso mediano vs BTC bps | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `SOLUSDT` | `github_commit` | 86400 | 80 | 440.6104 | 440.6104 | 140.8727 | long |
| `SOLUSDT` | `all` | 86400 | 93 | 423.8212 | 423.8212 | 105.6615 | long |
| `ETHUSDT` | `all` | 86400 | 80 | 388.6530 | 388.6530 | 76.2968 | long |
| `ETHUSDT` | `github_commit` | 86400 | 80 | 388.6530 | 388.6530 | 76.2968 | long |
| `SOLUSDT` | `github_release` | 86400 | 13 | 213.2604 | 213.2604 | 86.8162 | short |

Leitura pratica atualizada: `SOLUSDT` passou a ser o primeiro candidato GitHub para a proxima fila de pesquisa, principalmente em janela 24h, mas ainda precisa separar commits por texto/impacto e testar baseline contra horarios sem evento. `ETHUSDT` tambem ficou `sample_status=ok`, mas na pratica a amostra veio apenas de commits, entao deve ser tratado como candidato secundario ate entrar releases/tags ou fontes oficiais adicionais. `SOLUSDT/github_release` tem amostra menor, mas ja atingiu 13 eventos e merece teste separado porque releases sao menos ruidosos do que commits.

Snapshot baseline ETH/SOL de 2026-07-07:

- controles: `runs/github_eth_sol_baseline_20260707/events/ETHUSDT_controls.jsonl` e `runs/github_eth_sol_baseline_20260707/events/SOLUSDT_controls.jsonl`;
- metodologia: grade deterministica de 6h na janela `2026-05-08T00:00:00Z` a `2026-07-06T00:00:00Z`, excluindo 4h em torno dos eventos GitHub reais de cada ativo;
- controles gerados: 191 para `ETHUSDT` e 206 para `SOLUSDT`;
- baseline rotulado: `runs/github_eth_sol_baseline_20260707/baseline_sensitivity_events.csv`;
- linhas baseline: 1.191, sem skips, mesmos horizontes 1h/4h/24h e benchmark `BTCUSDT`;
- comparacao: `runs/github_eth_sol_baseline_20260707/news_sensitivity_baseline_comparison.md`;
- resultado: 9 comparacoes, 0 `strong_discovery_candidate`, 2 `continue_research` e 7 `deprioritize`;
- fronteira: `research_only`, sem promocao para paper/live.

Leitura pratica apos baseline: os melhores scores brutos de 24h nao passaram no filtro de controles. `SOLUSDT/github_commit` 24h tinha mediana de 440.6104 bps, mas controles de `SOLUSDT` em 24h tinham p75 de 543.2356 bps e p90 de 720.2216 bps, deixando o percentil do evento em 0.6650. `ETHUSDT/github_commit` 24h tambem ficou abaixo do p75 dos controles. A fila pragmatica deve priorizar apenas os dois casos de 1h que bateram o p75 dos controles, mas nao o p90:

| symbol | event_type | horizonte | eventos | controles | mediana evento bps | mediana controle bps | p90 controle bps | percentil | veredito | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `SOLUSDT` | `github_commit` | 3600 | 80 | 206 | 91.4482 | 56.1095 | 119.8502 | 0.7864 | `continue_research` | mixed |
| `SOLUSDT` | `github_release` | 3600 | 13 | 206 | 89.7170 | 56.1095 | 119.8502 | 0.7816 | `continue_research` | short |

Conclusao de pesquisa: `SOLUSDT` continua como melhor linha GitHub, mas agora a hipotese mudou de "24h parece forte" para "1h merece estudo adicional". `ETHUSDT/github_commit` e os horizontes 4h/24h de `SOLUSDT` devem ficar fora da proxima rodada `btengine` ate haver filtro textual, releases adicionais ou novo universo com evidencia acima dos controles.

Snapshot filtro de impacto GitHub/SOL de 2026-07-07:

- entrada: `data/raw/github_eth_sol_events_20260707.jsonl`;
- filtro medio: `runs/github_sol_impact_filter_20260707/`, `min_impact_score=3`;
- eventos avaliados: 93 eventos SOL, sendo 32 mantidos, 13 `high`, 19 `medium`, 34 `low` e 27 `noise`;
- comparacao baseline do filtro medio: `runs/github_sol_impact_filter_20260707/news_sensitivity_baseline_comparison.md`;
- resultado medio: `SOLUSDT/github_commit` 1h manteve 23 eventos, mediana evento 92.5024 bps, p90 controle 119.8502 bps, percentil 0.8058, veredito `continue_research`, bias `long`;
- `SOLUSDT/github_release` 1h ficou interessante, mas fino: 9 eventos, mediana evento 117.5666 bps, percentil 0.8883, veredito `needs_more_data`;
- filtro alto: `runs/github_sol_impact_filter_high_20260707/`, `min_impact_score=6`;
- resultado alto: 13 eventos mantidos, com commits em percentil 0.9369 e releases em 0.8883 contra controles, mas ambos com `thin_event_sample` e veredito `needs_more_data`.

Leitura pratica apos filtro: o filtro textual melhorou a qualidade da fila de `SOLUSDT/github_commit` 1h e trocou o bias de misto para long no threshold medio, mas ainda nao criou candidato forte. O threshold alto isola eventos tecnicamente melhores, porem sacrifica amostra. A proxima pesquisa deve buscar mais historico e mais repositorios/fontes oficiais de SOL antes de gastar uma matriz ampla no `btengine`.

Snapshot SOL expandido de 2026-07-07:

- fontes adicionadas ao cadastro: `solana_simd_github`, `firedancer_github` e `jito_solana_github`;
- `solana-labs/solana` e `solana-labs/solana-program-library` foram checados via API do GitHub como repositórios arquivados e ficaram fora das novas fontes ativas;
- entrada: `data/raw/github_sol_expanded_events_20260707.jsonl`;
- manifesto: `data/processed/manifests/github_sol_expanded_events_20260707_manifest.json`;
- hash da entrada: `ff06640c7e42ae2cfbb9718df421d4320997b69f475d6f2a91ac23d5432e8b2d`;
- janela de evento: `2026-05-07T06:12:39+00:00` ate `2026-07-06T21:09:38+00:00`;
- eventos: 289 total, sem duplicatas, sendo 93 `solana_agave_github`, 13 `solana_simd_github`, 91 `firedancer_github` e 92 `jito_solana_github`;
- filtro medio: `runs/github_sol_expanded_impact_filter_20260707/`, `min_impact_score=3`, com 77 eventos mantidos de 289;
- filtro alto: `runs/github_sol_expanded_impact_filter_high_20260707/`, `min_impact_score=6`, com 36 eventos mantidos de 289;
- ranking e baseline reutilizaram candles Binance spot 1m de `runs/github_eth_sol_sensitivity_20260707/candles` e controles de `runs/github_eth_sol_baseline_20260707/`.

Resultado contra controles em 1h:

| filtro | event_type | eventos | mediana evento bps | p90 controle bps | percentil | veredito | bias |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| medio | `github_commit` | 45 | 91.5420 | 119.8502 | 0.7864 | `continue_research` | long |
| medio | `github_release` | 32 | 68.2509 | 119.8502 | 0.6408 | `deprioritize` | mixed |
| alto | `github_commit` | 9 | 131.4420 | 119.8502 | 0.9078 | `needs_more_data` | long |
| alto | `github_release` | 27 | 68.0087 | 119.8502 | 0.6311 | `deprioritize` | mixed |

Leitura pratica da expansao: aumentar fontes SOL melhorou a cobertura e tirou `github_release` de amostra fina, mas tambem mostrou que releases de Firedancer/Jito/Agave misturadas nao se destacaram contra controles. A unica linha que continua viva e `SOLUSDT/github_commit` 1h no filtro medio, ainda abaixo do p90 dos controles. Isso bloqueia matriz ampla no `btengine`; o proximo incremento deve testar separacao por `source_id`/familia de repositorio ou ampliar para outros ativos, nao promover SOL.

Snapshot SOL por fonte de 2026-07-07:

- entrada: `runs/github_sol_expanded_impact_filter_20260707/filtered_events.jsonl`;
- metodo: `filter-events` por `source_id`, depois `build-news-sensitivity` e `compare-news-sensitivity-baseline` em 1h, `min_events=5`, controles de `runs/github_eth_sol_baseline_20260707/baseline_sensitivity_events.csv`;
- saidas: `runs/github_sol_source_split_20260707/<source_id>/`;
- fronteira: `research_only`, `real_trading=false`, `promotion_claim=false`.

Resultado por familia:

| source_id | eventos filtrados | melhor linha 1h | eventos | mediana evento bps | p90 controle bps | percentil | veredito | bias |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- | --- |
| `solana_agave_github` | 32 | `github_release` | 9 | 117.5666 | 119.8502 | 0.8883 | `continue_research` | mixed |
| `solana_agave_github` | 32 | `github_commit` | 23 | 92.5024 | 119.8502 | 0.8058 | `continue_research` | long |
| `jito_solana_github` | 24 | `github_commit` | 12 | 116.0565 | 119.8502 | 0.8786 | `continue_research` | long |
| `firedancer_github` | 19 | `github_release` | 11 | 72.7820 | 119.8502 | 0.6796 | `deprioritize` | long |
| `firedancer_github` | 19 | `github_commit` | 8 | 59.4420 | 119.8502 | 0.5291 | `deprioritize` | short |
| `solana_simd_github` | 2 | `github_commit` | 2 | 133.0236 | 119.8502 | 0.9078 | `needs_more_data` | short |

Leitura pratica por fonte: a separacao recuperou a leitura antiga de Agave e revelou que Jito commits tambem merecem pesquisa curta, mas nenhum subgrupo passou do p90 dos controles com amostra suficiente. Firedancer nao sustentou a tese nesta janela e SIMDs nao tem amostra. A proxima acao deve ser ampliar historico apenas para Agave releases/commits e Jito commits, ou mudar para outro ativo GitHub, ainda sem matriz ampla no `btengine`.

Snapshot Agave/Jito ampliado de 2026-07-07:

- objetivo: testar somente os subgrupos que sobreviveram a separacao por fonte, sem misturar Firedancer/SIMD e sem abrir `btengine`;
- janela: eventos de `2026-03-01T00:00:00Z` a `2026-07-07T01:00:00Z`, candles Binance spot 1m para `SOLUSDT` e `BTCUSDT`;
- candles: `runs/github_sol_agave_jito_history_20260707/candles/SOLUSDT_1m.csv` e `runs/github_sol_agave_jito_history_20260707/candles/BTCUSDT_1m.csv`, 184.381 linhas cada;
- entrada: `data/raw/github_sol_agave_jito_history_20260707.jsonl`;
- manifesto: `data/processed/manifests/github_sol_agave_jito_history_20260707_manifest.json`;
- hash da entrada: `0c1ccd75a7dc332c250d1fcdc7efe97fe98a48598e680342fa5c5a7361b32b41`;
- eventos: 249 total, sem duplicatas, sendo 127 `solana_agave_github` e 122 `jito_solana_github`;
- filtro medio: `runs/github_sol_agave_jito_history_20260707/`, `min_impact_score=3`, com 87 eventos mantidos de 249;
- split filtrado: 51 eventos de `solana_agave_github` e 36 eventos de `jito_solana_github`;
- baseline fresco: 452 controles SOL em grade 6h, excluindo 4h ao redor dos eventos filtrados;
- comparacoes: `runs/github_sol_agave_jito_history_20260707/news_sensitivity_baseline_comparison.md` e subpastas por fonte;
- fronteira: `research_only`, `real_trading=false`, `promotion_claim=false`.

Resultado Agave/Jito ampliado em 1h:

| recorte | event_type | eventos | controles | mediana evento bps | mediana controle bps | p90 controle bps | percentil | veredito | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Agave+Jito | `github_commit` | 42 | 452 | 100.6711 | 54.1684 | 130.3712 | 0.8142 | `continue_research` | long |
| Agave+Jito | `github_release` | 45 | 452 | 61.8257 | 54.1684 | 130.3712 | 0.5885 | `deprioritize` | mixed |
| `solana_agave_github` | `github_commit` | 28 | 452 | 96.5868 | 54.1684 | 130.3712 | 0.8053 | `continue_research` | long |
| `solana_agave_github` | `github_release` | 23 | 452 | 65.9040 | 54.1684 | 130.3712 | 0.6239 | `deprioritize` | mixed |
| `jito_solana_github` | `github_commit` | 14 | 452 | 113.2717 | 54.1684 | 130.3712 | 0.8584 | `continue_research` | long |
| `jito_solana_github` | `github_release` | 22 | 452 | 53.0147 | 54.1684 | 130.3712 | 0.4757 | `deprioritize` | mixed |

Leitura pratica da ampliacao: aumentar a janela e refazer controles melhorou a robustez da leitura de commits Agave/Jito, mas nao gerou `strong_discovery_candidate`. Releases deixaram de ser a linha interessante e ficaram abaixo do p75/p90 dos controles. A proxima acao pragmatica e mudar para outro ativo GitHub ou, se insistir em SOL, fazer apenas uma matriz `btengine` pequena e explicitamente exploratoria para commits Agave/Jito 1h, sem promocao.

Snapshot multiativo L1/L2 GitHub de 2026-07-07:

- objetivo: testar cinco ativos com repositorios oficiais ativos antes de gastar mais tempo em SOL;
- fontes: `sui_github`, `aptos_core_github`, `avalanchego_github`, `optimism_github` e `arbitrum_nitro_github`;
- janela: eventos de `2026-03-01T00:00:00Z` a `2026-07-07T01:00:00Z`, candles Binance spot 1m para `SUIUSDT`, `APTUSDT`, `AVAXUSDT`, `OPUSDT`, `ARBUSDT` e `BTCUSDT`;
- candles: `runs/github_multiasset_l1_l2_20260707/candles/`, 184.381 linhas por simbolo;
- entrada: `data/raw/github_multiasset_l1_l2_20260707.jsonl`;
- manifesto: `data/processed/manifests/github_multiasset_l1_l2_20260707_manifest.json`;
- hash do manifesto: `9e61b13b3f16bb49c7cdb3c126a05c96c3534c3e1c58adc56788725d7ccfcfad`;
- eventos: 663 total, sem duplicatas, sendo 136 `sui_github`, 130 `aptos_core_github`, 101 `avalanchego_github`, 168 `optimism_github` e 128 `arbitrum_nitro_github`;
- sensibilidade bruta: `runs/github_multiasset_l1_l2_20260707/news_sensitivity_report.md`;
- controles: `runs/github_multiasset_l1_l2_20260707/baselines/`, com grade 6h e exclusao de 4h ao redor de eventos reais;
- fronteira: `research_only`, `real_trading=false`, `promotion_claim=false`.

Resultado bruto contra controles em 1h:

| symbol | melhor recorte | eventos | controles | mediana evento bps | p90 controle bps | percentil | veredito | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `AVAXUSDT` | `github_commit` | 100 | 439 | 87.3389 | 137.2756 | 0.7175 | `deprioritize` | mixed |
| `SUIUSDT` | `github_release` | 36 | 430 | 91.5565 | 173.9671 | 0.6372 | `deprioritize` | mixed |
| `OPUSDT` | `github_commit` | 100 | 428 | 100.4654 | 173.4104 | 0.6238 | `deprioritize` | mixed |
| `OPUSDT` | `github_release` | 68 | 428 | 96.9360 | 173.4104 | 0.5958 | `deprioritize` | mixed |
| `ARBUSDT` | `github_release` | 28 | 463 | 90.4091 | 182.7411 | 0.5788 | `deprioritize` | mixed |
| `APTUSDT` | `github_commit` | 100 | 424 | 89.6879 | 172.4138 | 0.5495 | `deprioritize` | mixed |

Filtro de impacto multiativo:

- comando: `filter-github-impact`;
- saidas: `runs/github_multiasset_l1_l2_20260707/github_impact_scores.csv`, `runs/github_multiasset_l1_l2_20260707/filtered_events.jsonl` e `runs/github_multiasset_l1_l2_20260707/github_impact_report.md`;
- eventos avaliados: 663;
- eventos mantidos: 224;
- tiers: 154 `high`, 70 `medium`, 291 `low` e 148 `noise`;
- sensibilidade filtrada: `runs/github_multiasset_l1_l2_20260707/filtered_news_sensitivity_report.md`;
- comparacoes filtradas por simbolo: `runs/github_multiasset_l1_l2_20260707/baselines/*_filtered_news_sensitivity_baseline_comparison.md`.

Resultado filtrado contra controles em 1h:

| symbol | melhor recorte | eventos | controles | mediana evento bps | p90 controle bps | percentil | veredito | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `SUIUSDT` | `github_release` | 36 | 430 | 91.5565 | 173.9671 | 0.6372 | `deprioritize` | mixed |
| `APTUSDT` | `github_commit` | 16 | 424 | 89.6216 | 172.4138 | 0.5495 | `deprioritize` | mixed |
| `AVAXUSDT` | `github_commit` | 10 | 439 | 57.0642 | 137.2756 | 0.4829 | `deprioritize` | mixed |
| `OPUSDT` | `github_release` | 62 | 428 | 99.8783 | 173.4104 | 0.6215 | `deprioritize` | mixed |
| `ARBUSDT` | `github_release` | 28 | 463 | 90.4091 | 182.7411 | 0.5788 | `deprioritize` | mixed |

Leitura pratica multiativa: o filtro tirou ruido e preservou releases/commits tecnicamente relevantes, mas nao elevou nenhum ativo acima dos controles. `OPUSDT` e `SUIUSDT` tiveram os maiores scores filtrados, porem ainda ficaram abaixo do p75/p90 de suas proprias distribuicoes sem evento. A decisao pragmatica e nao levar `SUI`, `APT`, `AVAX`, `OP` ou `ARB` GitHub puro para `btengine` agora. Para continuar a pesquisa de noticias, vale adicionar fontes com impacto mais direto em preco, como listagens/futures da Binance, unlocks, governance/upgrade calendars, incidentes de seguranca e comunicados oficiais de mainnet.

Snapshot Binance CMS listagens/futures de 2026-07-08 e controle pos-listagem de 2026-07-09:

- objetivo: testar anuncios oficiais de listagem spot e futures como fonte mais direta de impacto em preco;
- entrada filtrada: `runs/binance_announcements_cms_latest/listings.jsonl` e `runs/binance_announcements_cms_latest/futures_listings.jsonl`;
- auditoria spot: `runs/binance_announcements_cms_latest/listing_candle_coverage.md`, com 47 linhas, 9 eventos escaneados e 0 linhas `covered`;
- bloqueios spot: 23 `retrospective_event_time`, 21 `missing_candles`, 2 `missing_symbol` e 1 `no_entry_candle`;
- auditoria futures: `runs/binance_announcements_cms_latest/futures_listing_candle_coverage.md`, com 60 linhas, 16 eventos escaneados e 0 linhas `covered`;
- bloqueios futures: 55 `missing_candles` e 5 `missing_symbol`;
- rankings: `listing_sensitivity_report.md` e `futures_listing_sensitivity_report.md` ficaram com `event_rows=0` e `score_rows=0`;
- filtro deterministico: `filter-binance-announcements` manteve 0 eventos spot e 3 eventos futures reais, gerando 4 simbolos cobertos (`ARXUSDT`, `CAPUSDT`, `DATAIPUSDT`, `DATAIPUSDC`);
- candles futures publicos foram estendidos ate `2026-07-09T00:00:00Z`, com 22.756 linhas para `ARXUSDT`, 16.576 para `CAPUSDT`, 8.236 para `DATAIPUSDT` e 8.231 para `DATAIPUSDC`;
- sensibilidade filtrada: `runs/binance_announcements_cms_latest/filtered_futures_sensitivity_report.md`, com 12 linhas evento-horizonte e 24 scores;
- controles pos-listagem: `runs/binance_announcements_cms_latest/post_listing_baseline/`, em grade de 6h depois da primeira janela de 24h de cada contrato;
- fronteira: `research_only`, `real_trading=false`, `promotion_claim=false`.
- tentativa de ampliar o backfill CMS em 2026-07-09 encontrou `HTTP 429` na API publica da Binance tanto na lista quanto em detalhes de artigos; a coleta foi reforcada com `--title-event-type`, `--max-detail-candidates`, exclusao de article codes ja processados, `--request-delay-s`, `--detail-retries`, `--skip-list-errors` e `--skip-detail-errors`, mas a rodada de dados maior deve ser repetida em janela sem rate limit.
- rodada limitada posterior em `runs/binance_announcements_cms_backfill_20260709/`: `--max-detail-candidates 10`, 10 candidatos de detalhe, 10 detalhes tentados, 0 erros de lista/detalhe, 10 eventos escritos antes do filtro;
- filtro da rodada limitada: 3 eventos mantidos e 7 rejeitados, sendo 4 `tradfi_or_stock_underlying` e 3 `not_direct_listing_announcement`;
- lote incremental com `--skip-existing-output-codes`: 15 article codes existentes excluidos antes do limite de candidatos, 5 detalhes novos tentados, 0 erros de lista/detalhe e 5 eventos adicionais gravados;
- filtro apos o lote incremental: 20 candidatos escaneados, 3 eventos mantidos e 17 rejeitados, sendo 8 `not_direct_listing_announcement`, 5 `tradfi_or_stock_underlying` e 4 `margin_or_operational`;
- cobertura/ranking apos o lote incremental: 4 simbolos cobertos (`ARXUSDT`, `CAPUSDT`, `DATAIPUSDT`, `DATAIPUSDC`), 12 linhas evento-horizonte e 24 scores, sem skips;
- leitura da rodada incremental: o checkpoint por article code funcionou e avancou a coleta sem repetir os mesmos artigos, mas os 5 detalhes novos nao aumentaram a amostra cripto real; os sobreviventes foram os mesmos 3 eventos ja usados no snapshot principal.
- lote seguinte do backfill CMS em `runs/binance_announcements_cms_backfill_20260709/`: 30 candidatos escaneados, 5 eventos mantidos e 25 rejeitados, sendo 13 `tradfi_or_stock_underlying`, 8 `not_direct_listing_announcement` e 4 `margin_or_operational`;
- novos eventos cripto reais do backfill: artigo `61e41ce0e4b74dc7a794cc6bf9c57d38`, com `ZESTUSDT` em `2026-06-04T14:00:00+00:00` e `BTWUSDT` em `2026-06-04T14:15:00+00:00`; artigo `4299caec4ca4407cb282707154a97ffe`, com `SLXUSDT` em `2026-06-01T07:30:00+00:00`;
- correcao de precisao: artigos Binance com varios contratos agora gravam `metadata.symbol_event_times`, e a cobertura/sensibilidade usa o horario especifico do simbolo quando ele existe, evitando pontuar `BTWUSDT` 15 minutos antes da listagem real;
- candles novos do lote: `SLXUSDT` futures 1m de `2026-06-01T07:30:00+00:00` ate `2026-06-05T00:00:00+00:00`, com 5.311 linhas;
- cobertura/ranking apos o lote de 30 candidatos: 7 simbolos cobertos (`ARXUSDT`, `BTWUSDT`, `CAPUSDT`, `DATAIPUSDC`, `DATAIPUSDT`, `SLXUSDT`, `ZESTUSDT`), 21 linhas evento-horizonte e 42 scores, sem skips;
- top bruto da sensibilidade segue `thin_sample`: `BTWUSDT` 24h com score 8550,0727 e mediana de excursao 14809,1603 bps; `SLXUSDT` 24h entrou com score 1568,1541 e mediana de excursao 2716,1227 bps;
- leitura do lote de 30 candidatos: a fonte Binance CMS futures continua sendo a linha mais promissora por impacto direto, mas todos os simbolos ainda tem apenas 1 evento real cada, entao o resultado segue como triagem de pesquisa e nao como entrada para matriz `btengine`.
- lote seguinte com checkpoint por article code: 30 codigos existentes pulados, 5 detalhes novos tentados, 0 erros de lista/detalhe e 5 eventos adicionais gravados;
- filtro apos esse lote: 35 candidatos escaneados, 6 eventos mantidos e 29 rejeitados, sendo 13 `tradfi_or_stock_underlying`, 9 `not_direct_listing_announcement` e 7 `margin_or_operational`;
- novo evento cripto real: artigo `ee40eb721abc460cb7edca6df04d782b`, com `CTRUSDT` em `2026-05-28T09:30:00+00:00`;
- candles novos do lote: `CTRUSDT` futures 1m de `2026-05-28T09:30:00+00:00` ate `2026-06-01T00:00:00+00:00`, com 5.191 linhas;
- cobertura/ranking apos o lote de 35 candidatos: 8 simbolos cobertos (`ARXUSDT`, `BTWUSDT`, `CAPUSDT`, `CTRUSDT`, `DATAIPUSDC`, `DATAIPUSDT`, `SLXUSDT`, `ZESTUSDT`), 24 linhas evento-horizonte e 48 scores, sem skips;
- `CTRUSDT` entrou no ranking bruto em 24h com score 1190,9739 e mediana de excursao 2062,8272 bps, ainda `thin_sample`.
- lote seguinte com checkpoint por article code: 35 codigos existentes pulados, 5 detalhes novos tentados, 0 erros de lista/detalhe e 5 eventos adicionais gravados;
- filtro apos esse lote: 40 candidatos escaneados, 6 eventos mantidos e 34 rejeitados, sendo 16 `tradfi_or_stock_underlying`, 9 `not_direct_listing_announcement`, 8 `margin_or_operational` e 1 `event_type_not_selected`;
- leitura do lote de 40 candidatos: os 5 detalhes novos nao adicionaram cripto real, entao a cobertura/ranking seguem em 8 simbolos, 24 linhas evento-horizonte e 48 scores.
- lote seguinte com checkpoint por article code: 40 codigos existentes pulados, 5 detalhes novos tentados, 0 erros de lista/detalhe e 5 eventos adicionais gravados;
- filtro apos esse lote: 45 candidatos escaneados, 7 eventos mantidos e 38 rejeitados, sendo 19 `tradfi_or_stock_underlying`, 10 `not_direct_listing_announcement`, 8 `margin_or_operational` e 1 `event_type_not_selected`;
- novo evento cripto real: artigo `12bcf9092e9c46358de3e49f8ef17f88`, com `PHAROSUSDT` em `2026-05-14T05:15:00+00:00` e `STARUSDT` em `2026-05-14T05:30:00+00:00`;
- candles novos do lote: `PHAROSUSDT` futures 1m de `2026-05-14T05:15:00+00:00` ate `2026-05-18T00:00:00+00:00`, com 5.446 linhas; `STARUSDT` futures 1m de `2026-05-14T05:30:00+00:00` ate `2026-05-18T00:00:00+00:00`, com 5.431 linhas;
- cobertura/ranking apos o lote de 45 candidatos: 10 simbolos cobertos (`ARXUSDT`, `BTWUSDT`, `CAPUSDT`, `CTRUSDT`, `DATAIPUSDC`, `DATAIPUSDT`, `PHAROSUSDT`, `SLXUSDT`, `STARUSDT`, `ZESTUSDT`), 30 linhas evento-horizonte e 60 scores, sem skips;
- `STARUSDT` entrou no ranking bruto em 1h/4h/24h com score 3129,5622 e mediana de excursao 5420,5607 bps, ainda `thin_sample`.
- lote seguinte com checkpoint por article code: 45 codigos existentes pulados, 5 detalhes novos tentados, 0 erros de lista/detalhe e 5 eventos adicionais gravados;
- filtro apos esse lote: 50 candidatos escaneados, 8 eventos mantidos e 42 rejeitados, sendo 21 `tradfi_or_stock_underlying`, 11 `not_direct_listing_announcement`, 9 `margin_or_operational` e 1 `event_type_not_selected`;
- novo evento cripto real: artigo `7220be8100ee41149169e9179c380c8c`, com `BILLUSDT` em `2026-05-07T08:15:00+00:00`;
- candles novos do lote: `BILLUSDT` futures 1m de `2026-05-07T08:15:00+00:00` ate `2026-05-11T00:00:00+00:00`, com 5.266 linhas;
- cobertura/ranking apos o lote de 50 candidatos: 11 simbolos cobertos (`ARXUSDT`, `BILLUSDT`, `BTWUSDT`, `CAPUSDT`, `CTRUSDT`, `DATAIPUSDC`, `DATAIPUSDT`, `PHAROSUSDT`, `SLXUSDT`, `STARUSDT`, `ZESTUSDT`), 33 linhas evento-horizonte e 66 scores, sem skips;
- `BILLUSDT` entrou no ranking bruto com 883,7209 bps em 1h/4h e 1847,1761 bps em 24h; contra controles curtos, apenas 1h bateu o p90, enquanto 4h/24h ficaram fracos e o veredito segue `needs_more_data`.
- lote seguinte com checkpoint por article code: 50 codigos existentes pulados, 5 detalhes novos tentados, 0 erros de lista/detalhe e 5 eventos adicionais gravados;
- filtro apos esse lote: 55 candidatos escaneados, 10 eventos mantidos e 45 rejeitados, sendo 22 `tradfi_or_stock_underlying`, 12 `not_direct_listing_announcement`, 10 `margin_or_operational` e 1 `event_type_not_selected`;
- novos eventos cripto reais: artigo `524345e64dd14a23989bfe1e547760b5`, com `AIGENSYNUSDT` em `2026-04-29T14:15:00+00:00`; artigo `e4b4751f7ee845dd9df5c1bfd94ade51`, com `OPGUSDT` em `2026-04-22T15:30:00+00:00`;
- candles novos do lote: `AIGENSYNUSDT` futures 1m de `2026-04-29T14:15:00+00:00` ate `2026-05-03T00:00:00+00:00`, com 4.906 linhas; `OPGUSDT` futures 1m de `2026-04-22T15:30:00+00:00` ate `2026-04-26T00:00:00+00:00`, com 4.831 linhas;
- cobertura/ranking apos o lote de 55 candidatos: 13 simbolos cobertos (`AIGENSYNUSDT`, `ARXUSDT`, `BILLUSDT`, `BTWUSDT`, `CAPUSDT`, `CTRUSDT`, `DATAIPUSDC`, `DATAIPUSDT`, `OPGUSDT`, `PHAROSUSDT`, `SLXUSDT`, `STARUSDT`, `ZESTUSDT`), 39 linhas evento-horizonte e 78 scores, sem skips;
- controles pos-listagem dos novos simbolos: 9/9 controles `covered` para `AIGENSYNUSDT` e 9/9 para `OPGUSDT`, nos horizontes 1h/4h/24h;
- `AIGENSYNUSDT` entrou no ranking bruto com 2.113,8403 bps em 1h, 2.208,3137 bps em 4h e 4.494,5678 bps em 24h; contra controles curtos, os tres horizontes bateram o p90, mas o status continua `thin_event_sample` e o veredito `needs_more_data`;
- `OPGUSDT` entrou no ranking bruto com 1.658,7135 bps em 1h, 3.178,0874 bps em 4h e 4.441,6873 bps em 24h; contra controles curtos, os tres horizontes bateram o p90, mas o status continua `thin_event_sample` e o veredito `needs_more_data`.
- lote seguinte com checkpoint por article code: 55 codigos existentes pulados, 5 detalhes novos tentados, 0 erros de lista/detalhe e 5 eventos adicionais gravados;
- filtro apos esse lote: 60 candidatos escaneados, 11 eventos mantidos e 49 rejeitados, sendo 25 `tradfi_or_stock_underlying`, 12 `not_direct_listing_announcement`, 11 `margin_or_operational` e 1 `event_type_not_selected`;
- novo evento cripto real: artigo `741ea1c99c1e4897a5bd77aa5db4abc4`, com `GENIUSUSDT` em `2026-04-16T03:30:00+00:00`;
- candles novos do lote: `GENIUSUSDT` futures 1m de `2026-04-16T03:30:00+00:00` ate `2026-04-20T00:00:00+00:00`, com 5.551 linhas;
- cobertura/ranking apos o lote de 60 candidatos: 14 simbolos cobertos (`AIGENSYNUSDT`, `ARXUSDT`, `BILLUSDT`, `BTWUSDT`, `CAPUSDT`, `CTRUSDT`, `DATAIPUSDC`, `DATAIPUSDT`, `GENIUSUSDT`, `OPGUSDT`, `PHAROSUSDT`, `SLXUSDT`, `STARUSDT`, `ZESTUSDT`), 42 linhas evento-horizonte e 84 scores, sem skips;
- controles pos-listagem do novo simbolo: 9/9 controles `covered` para `GENIUSUSDT`, nos horizontes 1h/4h/24h;
- `GENIUSUSDT` entrou com 2.879,0323 bps de excursao maxima nos tres horizontes; contra controles curtos, bateu p90 em 1h, ficou em percentil 0,8889 em 4h e ficou abaixo dos controles em 24h, mantendo `thin_event_sample` e veredito `needs_more_data`.
- lote seguinte com checkpoint por article code: 60 codigos existentes pulados, 5 detalhes novos tentados, 0 erros de lista/detalhe e 5 eventos adicionais gravados;
- filtro apos esse lote: 65 candidatos escaneados, 12 eventos mantidos e 53 rejeitados, sendo 26 `tradfi_or_stock_underlying`, 14 `margin_or_operational`, 12 `not_direct_listing_announcement` e 1 `event_type_not_selected`;
- novo evento cripto real: artigo `0116dd83010043bd95c37626e2277bbe`, com `PRLUSDT` em `2026-04-01T10:30:00+00:00`;
- candles novos do lote: `PRLUSDT` futures 1m de `2026-04-01T10:30:00+00:00` ate `2026-04-06T00:00:00+00:00`, com 6.571 linhas;
- cobertura/ranking apos o lote de 65 candidatos: 15 simbolos cobertos (`AIGENSYNUSDT`, `ARXUSDT`, `BILLUSDT`, `BTWUSDT`, `CAPUSDT`, `CTRUSDT`, `DATAIPUSDC`, `DATAIPUSDT`, `GENIUSUSDT`, `OPGUSDT`, `PHAROSUSDT`, `PRLUSDT`, `SLXUSDT`, `STARUSDT`, `ZESTUSDT`), 45 linhas evento-horizonte e 90 scores, sem skips;
- controles pos-listagem do novo simbolo: 9/9 controles `covered` para `PRLUSDT`, nos horizontes 1h/4h/24h;
- `PRLUSDT` entrou com 2.127,0005 bps em 1h, 2.591,6366 bps em 4h e 3.092,4109 bps em 24h; os tres horizontes bateram o p90 dos controles com percentil 1,0000 e viés `short`, mas o status continua `thin_event_sample` e o veredito `needs_more_data`.
- lote seguinte com checkpoint por article code: o arquivo chegou a 70 candidatos; o filtro manteve 14 eventos cripto e rejeitou 56, sendo 28 `tradfi_or_stock_underlying`, 14 `margin_or_operational`, 12 `not_direct_listing_announcement`, 1 `event_type_not_selected` e 1 `commodity_or_macro_underlying`;
- correcao do filtro: o artigo `e7a10ca855524655ab3dea73add40ef4`, com `CLUSDT`, `BZUSDT` e `NATGASUSDT`, deixou de contaminar o universo cripto; os marcadores e ativos de petroleo/gas agora sao rejeitados deterministicamente;
- novos eventos cripto reais: artigo `63341635f7b94af2835eba2dc72d07d4`, com `BASEDUSDT` em `2026-03-30T10:00:00+00:00`; artigo `25ad30a9e9b84f6eb81294cebfe7c247`, com `BSBUSDT` em `2026-03-25T11:45:00+00:00`;
- candles novos do lote: `BASEDUSDT` futures 1m com 6.601 linhas e `BSBUSDT` futures 1m com 6.496 linhas;
- cobertura/ranking apos o lote de 70 candidatos: 17 simbolos cobertos, 51 linhas evento-horizonte e 102 scores, sem skips; os quatro candles do snapshot inicial (`ARXUSDT`, `CAPUSDT`, `DATAIPUSDT` e `DATAIPUSDC`) foram mapeados explicitamente a partir de `runs/binance_announcements_cms_latest/candles`;
- controles pos-listagem: 9/9 controles `covered` para cada novo simbolo, nos horizontes 1h/4h/24h;
- `BASEDUSDT` teve 3.737,0466 bps de excursao maxima nos tres horizontes, acima do p90 dos controles, com vies `short`; `BSBUSDT` teve 2.295,3076 bps em 1h e 2.644,8328 bps em 4h/24h, acima do p90 em 1h/4h e abaixo dele em 24h, com vies `long`; ambos seguem `thin_event_sample` e `needs_more_data` por terem apenas 1 evento real.
- lote seguinte com checkpoint por article code: 70 codigos anteriores foram excluidos antes do limite de detalhes, 5 artigos ineditos foram consultados sem erros e o arquivo chegou a 75 candidatos;
- correcao do filtro: marcadores genericos como `margin trading` no corpo padrao do artigo descartavam indevidamente contratos perpetual pre-market; a verificacao de anuncios de margem passou a considerar somente o titulo e recuperou `CHIPUSDT` e `EDGEUSDT`, enquanto os demais artigos seguem sujeitos aos filtros de titulo direto, TradFi e commodities;
- apos a correcao, o filtro manteve 16 eventos cripto e rejeitou 59, sendo 32 `tradfi_or_stock_underlying`, 25 `not_direct_listing_announcement`, 1 `event_type_not_selected` e 1 `commodity_or_macro_underlying`;
- candles novos: `CHIPUSDT` futures 1m com 6.766 linhas e `EDGEUSDT` futures 1m com 6.361 linhas, ambos desde o minuto de lancamento;
- cobertura/ranking apos o lote de 75 candidatos: 19 simbolos cobertos, 57 linhas evento-horizonte e 114 scores, sem skips;
- controles pos-listagem: 9/9 controles `covered` para cada simbolo novo; `CHIPUSDT` teve 3.486,0140 a 3.629,3706 bps e `EDGEUSDT` teve 8.515,9420 a 11.884,0580 bps, ambos acima de todos os controles nos tres horizontes e com vies `long`, mas continuam `thin_event_sample` e `needs_more_data` por terem apenas 1 evento real.
- lote seguinte com checkpoint por article code: 75 codigos anteriores foram excluidos antes do limite de detalhes, 5 artigos ineditos foram consultados sem erros e o arquivo chegou a 80 candidatos; o filtro manteve os mesmos 16 eventos cripto e rejeitou 64, sendo 33 `tradfi_or_stock_underlying`, 28 `not_direct_listing_announcement`, 2 `commodity_or_macro_underlying` e 1 `event_type_not_selected`;
- os cinco detalhes novos foram corretamente descartados como alteracoes de collateral/leverage, contrato TradFi, atualizacao de indice de commodities ou manutencao COIN-M; nao houve novo simbolo cripto acionavel, download de candles ou recalculo de cobertura/scores.
- lote seguinte com checkpoint por article code: 80 codigos anteriores foram excluidos antes do limite de detalhes, 5 artigos ineditos foram consultados sem erros e o arquivo chegou a 85 candidatos;
- correcao do filtro: `COPPERUSDT` e um contrato de cobre precificado em dolares e representando uma libra de cobre, nao um ativo cripto. Os marcadores de denominacao foram adicionados ao bloqueio de commodity/macro, com teste de regressao; o filtro final manteve 18 eventos cripto e rejeitou 67, sendo 33 `tradfi_or_stock_underlying`, 30 `not_direct_listing_announcement`, 3 `commodity_or_macro_underlying` e 1 `event_type_not_selected`;
- novos eventos cripto reais: `KATUSDT` em `2026-03-02T05:00:00+00:00` e `ROBOUSDT` em `2026-02-27T08:45:00+00:00`;
- candles novos: `KATUSDT` futures 1m com 6.181 linhas e `ROBOUSDT` futures 1m com 5.956 linhas, ambos desde o minuto de lancamento e por mais de quatro dias;
- cobertura/ranking apos o lote de 85 candidatos: 21 simbolos cobertos, 63 linhas evento-horizonte e 126 scores, sem skips;
- controles pos-listagem: 9/9 controles `covered` para cada simbolo novo. `KATUSDT` teve 4.133,3333 bps nos tres horizontes e bateu todos os nove controles, com vies `long`; `ROBOUSDT` teve 913,3946/2.330,8271/3.054,8594 bps em 1h/4h/24h, acima do p90 apenas em 4h. Ambos seguem `thin_event_sample` e `needs_more_data` por terem apenas um evento real.
- lote seguinte com checkpoint por article code: 85 codigos anteriores foram excluidos antes do limite de detalhes, 5 artigos ineditos foram consultados sem erros e o arquivo chegou a 90 candidatos;
- novos artigos: `OPNUSDT` pre-market foi mantido com horario de lancamento `2026-02-21T15:00:00+00:00`; dois avisos de collateral/leverage e uma atualizacao de contratos ETF foram rejeitados como nao-listagem direta, e a promocao USD1 ficou fora do slice de futures listing;
- filtro apos o lote: 19 eventos cripto mantidos e 71 rejeitados, sendo 33 `tradfi_or_stock_underlying`, 33 `not_direct_listing_announcement`, 3 `commodity_or_macro_underlying` e 2 `event_type_not_selected`;
- candles novos: `OPNUSDT` futures 1m com 5.941 linhas desde o minuto de lancamento e por mais de quatro dias;
- cobertura/ranking apos o lote de 90 candidatos: 22 simbolos cobertos, 66 linhas evento-horizonte e 132 scores, sem skips;
- controles pos-listagem: 9/9 `covered` para `OPNUSDT`. A listagem teve 7.015,1515/11.118,1818/12.254,5455 bps em 1h/4h/24h, acima de todos os nove controles em cada horizonte, com vies `long`; ainda assim o status e `thin_event_sample` e o veredito e `needs_more_data` por haver somente um evento real.

Resultado filtrado contra controles pos-listagem:

| symbol | melhor horizonte | eventos | controles | mediana evento bps | p90 controle bps | percentil | status | bias |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `ARXUSDT` | 1h/4h/24h | 1 | 56 | 1645.7399 a 3376.6816 | 419.8940 a 1881.3080 | 1.0000 | `needs_more_data` | short |
| `DATAIPUSDT` | 1h/4h/24h | 1 | 15 | 975.2547 a 1088.7918 | 257.1711 a 764.7059 | 1.0000 | `needs_more_data` | short |
| `DATAIPUSDC` | 1h/4h | 1 | 15 | 502.7761 a 582.9735 | 315.9664 a 370.2468 | 0.9333 a 1.0000 | `needs_more_data` | mixed |
| `CAPUSDT` | 1h | 1 | 39 | 1123.1653 | 685.7340 | 0.9744 | `needs_more_data` | long |
| `BTWUSDT` | 24h | 1 | 6 | 14809.1603 | 4906.3098 | 1.0000 | `needs_more_data` | long |
| `ZESTUSDT` | 24h | 1 | 6 | 3125.9574 | 2244.7285 | 1.0000 | `needs_more_data` | long |
| `SLXUSDT` | 1h | 1 | 7 | 929.7725 | 357.7144 | 1.0000 | `needs_more_data` | long |
| `CTRUSDT` | 24h | 1 | 6 | 2062.8272 | 1115.0029 | 1.0000 | `needs_more_data` | long |
| `PHAROSUSDT` | 1h/4h | 1 | 7 | 675.0000 a 812.5000 | 321.3781 a 673.7401 | 1.0000 | `needs_more_data` | long |
| `STARUSDT` | 1h/4h/24h | 1 | 7 | 5420.5607 | 319.9169 a 1417.6718 | 1.0000 | `needs_more_data` | long |
| `BILLUSDT` | 1h | 1 | 6 | 883.7209 | 553.4934 | 1.0000 | `needs_more_data` | short |
| `AIGENSYNUSDT` | 1h/4h/24h | 1 | 9 | 2113.8403 a 4494.5678 | 408.3357 a 2361.3741 | 1.0000 | `needs_more_data` | long |
| `OPGUSDT` | 1h/4h/24h | 1 | 9 | 1658.7135 a 4441.6873 | 457.0552 a 1852.8951 | 1.0000 | `needs_more_data` | short |
| `GENIUSUSDT` | 1h | 1 | 9 | 2879.0323 | 900.6066 | 1.0000 | `needs_more_data` | long |
| `PRLUSDT` | 1h/4h/24h | 1 | 9 | 2127.0005 a 3092.4109 | 513.7845 a 2450.3311 | 1.0000 | `needs_more_data` | short |
| `BASEDUSDT` | 1h/4h/24h | 1 | 9 | 3737.0466 | 645.8797 a 2324.6878 | 1.0000 | `needs_more_data` | short |
| `BSBUSDT` | 1h/4h | 1 | 9 | 2295.3076 a 2644.8328 | 1207.0363 | 1.0000 | `needs_more_data` | long |
| `CHIPUSDT` | 1h/4h/24h | 1 | 9 | 3486.0140 a 3629.3706 | 737.6816 a 1730.5586 | 1.0000 | `needs_more_data` | long |
| `EDGEUSDT` | 1h/4h/24h | 1 | 9 | 8515.9420 a 11884.0580 | 595.1495 a 2038.0163 | 1.0000 | `needs_more_data` | long |
| `KATUSDT` | 1h/4h/24h | 1 | 9 | 4133.3333 | 634.3434 a 3362.2560 | 1.0000 | `needs_more_data` | long |
| `ROBOUSDT` | 4h | 1 | 9 | 2330.8271 | 2190.2874 | 0.8889 | `needs_more_data` | long |
| `OPNUSDT` | 1h/4h/24h | 1 | 9 | 7015.1515 a 12254.5455 | 409.7470 a 2767.3444 | 1.0000 | `needs_more_data` | long |

Conclusao da rodada CMS atualizada: a fonte de futures listings ainda e a linha de pesquisa mais direta do projeto, mas a amostra segue fina demais para promocao. O filtro remove ruido de bStocks/TradFi, anuncios de margem, promocoes, alteracoes operacionais e commodities, e o checkpoint por article code avancou ate 90 candidatos sem repetir os 85 anteriores. As correcoes por titulo, horario especifico de simbolo e denominacao de commodities evitaram falsos positivos e falsos negativos. O corpus agora tem 19 eventos e 22 simbolos cobertos, com 66 linhas evento-horizonte e 132 scores. `OPNUSDT`, `KATUSDT`, `CHIPUSDT` e `EDGEUSDT` ficaram acima de todos os nove controles nos tres horizontes, mas cada um continua com apenas 1 evento real por simbolo. Isso ainda e `needs_more_data`, nao candidato formal. O proximo incremento pragmatico e continuar o backfill CMS em lotes pequenos ate aumentar a amostra de eventos cripto reais e/ou abrir uma fonte oficial paralela de impacto direto, como unlocks, governance executavel e incidentes de seguranca, antes de qualquer matriz `btengine`.

Snapshot incremental CMS futures de 2026-07-11:

- checkpoint: o corpus `runs/binance_announcements_cms_backfill_20260709/futures_candidate_announcements.jsonl` avancou de 90 para 95 candidatos, com cinco detalhes CMS ineditos e sem erro de coleta;
- filtro reexecutado apos a gravacao estabilizada: 23 eventos cripto mantidos e 72 rejeitados, sendo 34 `tradfi_or_stock_underlying`, 33 `not_direct_listing_announcement`, 3 `commodity_or_macro_underlying` e 2 `event_type_not_selected`;
- novos contratos cripto reais: `AZTECUSDT` pre-market em `2026-02-11T04:30:00Z`, `ESPUSDT` pre-market em `2026-02-10T08:10:00Z`, `TRIAUSDT` em `2026-02-06T12:15:00Z` e `INXUSDT` em `2026-01-30T19:00:00Z`; o artigo restante, com contratos de equity, foi rejeitado como TradFi;
- candles USD-M 1m novos: 6.571 `AZTECUSDT`, 6.351 `ESPUSDT`, 6.106 `TRIAUSDT` e 6.417 `INXUSDT`; em `INXUSDT`, o primeiro candle publico aparece quatro minutos apos o horario declarado, e a regra sem look-ahead preserva esse fato;
- cobertura e sensibilidade: 23 eventos, 26 simbolos, 78 linhas evento-horizonte e 156 scores, com todos os 26 simbolos cobertos e sem gaps ou skips;
- controles pos-listagem: nove horarios deterministas por simbolo, em grade de 6h a partir de 30h apos o lancamento. Todos os 36 controles ficaram `covered` nos horizontes de 1h, 4h e 24h;
- comparacao por contrato: `AZTECUSDT` ficou em percentil 1,0000 em 1h/4h e 0,5556 em 24h; `ESPUSDT` em 1,0000/0,8889/0,4444; `TRIAUSDT` em 1,0000/1,0000/0,8889; `INXUSDT` em 1,0000 nos tres horizontes. Os quatro tiveram vies `short` na janela medida;
- conclusao: todos os quatro contratos tem apenas um evento real. Assim, mesmo onde a excursao excede o p90 dos controles, o status permanece `thin_event_sample`, o veredito `needs_more_data` e `btengine` continua bloqueado.

Snapshot incremental CMS futures de 2026-07-11, lote seguinte:

- checkpoint: o mesmo corpus avancou de 95 para 100 candidatos, com cinco detalhes CMS ineditos e sem erro de coleta;
- filtro: 26 eventos cripto mantidos e 74 rejeitados, sendo 36 `tradfi_or_stock_underlying`, 33 `not_direct_listing_announcement`, 3 `commodity_or_macro_underlying` e 2 `event_type_not_selected`;
- novos contratos cripto: `MEGAUSDT` pre-market em `2026-01-30T12:15:00Z`, `XPTUSDT` em `2026-01-30T10:00:00Z`, `XPDUSDT` em `2026-01-30T10:15:00Z`, `BIRBUSDT` em `2026-01-29T05:15:00Z` e `GWEIUSDT` em `2026-01-29T05:30:00Z`; dois artigos de equities foram rejeitados como TradFi;
- candles e cobertura: foram baixadas 6.121 velas USD-M 1m por novo contrato. Os 5 eventos tiveram cobertura completa de 1h, 4h e 24h, sem gaps, skips ou revisao manual;
- controles: nove horarios deterministas por contrato, iniciados 30h apos a listagem e espacados em 6h. Os 45 controles foram `covered` nas tres janelas;
- comparacao: `MEGAUSDT` marcou percentil 1,0000 em 1h/4h e 0,8889 em 24h; `XPTUSDT` 1,0000/0,7778/0,6667; `XPDUSDT` 1,0000/0,7778/1,0000; `BIRBUSDT` 1,0000 nos tres horizontes; `GWEIUSDT` 1,0000 nos tres horizontes;
- conclusao: a amplitude medida e uma pista de discovery, nao um edge. Cada simbolo tem apenas uma listagem real, portanto todos permanecem `thin_event_sample` e `needs_more_data`; nao houve promocao, paper trading ou execucao de `btengine`.

Snapshot incremental CMS futures de 2026-07-12:

- checkpoint: o corpus `runs/binance_announcements_cms_backfill_20260709/futures_candidate_announcements.jsonl` avancou de 100 para 105 candidatos, com cinco detalhes CMS ineditos e sem erro de coleta;
- filtro: 29 eventos cripto mantidos e 76 rejeitados, sendo 36 `tradfi_or_stock_underlying`, 35 `not_direct_listing_announcement`, 3 `commodity_or_macro_underlying` e 2 `event_type_not_selected`;
- novos contratos cripto: `SPACEUSDT` em `2026-01-23T11:45:00Z`, `FIGHTUSDT` em `2026-01-23T12:00:00Z`, `SKRUSDT` em `2026-01-22T10:45:00Z` e `ELSAUSDT` em `2026-01-22T07:25:00Z`; dois ajustes/avisos operacionais foram rejeitados como nao-listagem direta;
- candles e cobertura: foram baixadas 6.121 velas USD-M 1m para `SPACEUSDT`, `SKRUSDT` e `ELSAUSDT`, e 6.106 para `FIGHTUSDT`. Os 4 eventos ficaram `covered` em 1h, 4h e 24h, sem gaps ou revisao manual. O primeiro candle publico de `FIGHTUSDT` e `2026-01-23T12:15:00Z`, 15 minutos apos o horario declarado; a entrada usa esse primeiro candle posterior, sem look-ahead;
- controles: nove horarios deterministas pos-listagem por contrato, iniciados 30h apos a listagem e espacados em 6h. Os 36 controles foram `covered` nas tres janelas;
- comparacao: `SPACEUSDT` marcou percentil 1,0000 em 1h/4h/24h; `FIGHTUSDT` 1,0000/1,0000/0,7778; `SKRUSDT` 1,0000/1,0000/0,6667; `ELSAUSDT` 1,0000 nos tres horizontes. Os vies medidos foram predominantemente `short`, exceto o 1h de `FIGHTUSDT` e o 4h de `SKRUSDT`;
- conclusao: o corpus chega a 29 eventos cripto e 35 simbolos derivados, equivalente a 105 linhas evento-horizonte e 210 scores quando reprocessado integralmente. Esta rodada ainda tem somente um evento real por simbolo; os quatro contratos seguem `thin_event_sample` e `needs_more_data`, sem promocao para paper/live ou `btengine`.

Snapshot incremental CMS futures de 2026-07-12, lote seguinte:

- checkpoint: o mesmo corpus avancou de 105 para 110 candidatos, com cinco detalhes CMS ineditos e sem erro de coleta;
- filtro: 33 eventos cripto mantidos e 77 rejeitados, sendo 36 `tradfi_or_stock_underlying`, 35 `not_direct_listing_announcement`, 3 `commodity_or_macro_underlying` e 3 `event_type_not_selected`;
- novos artigos retidos: `ACUUSDT` em `2026-01-21T12:45:00Z`; `SPORTFUNUSDT` em `2026-01-16T13:45:00Z` e `AIAUSDT` em `2026-01-16T15:30:00Z`; `FOGOUSDT` pre-market em `2026-01-10T14:00:00Z`; `ZAMAUSDT` pre-market em `2026-01-09T09:00:00Z`. Um artigo isolado de `AIAUSDT` foi rejeitado fora do slice;
- candles e cobertura: `ACUUSDT`, `SPORTFUNUSDT`, `FOGOUSDT` e `ZAMAUSDT` receberam 6.121 velas USD-M 1m cada e ficaram `covered` em 1h, 4h e 24h. `AIAUSDT` retornou somente 616 velas, com primeiro candle em `2026-01-20T11:15:00Z`, 91h45 apos o horario operacional, e foi bloqueado como `no_horizon_window`, sem inferencia de reacao;
- controles: os quatro contratos cobertos receberam nove horarios deterministas em grade de 6h, iniciada 30h apos a listagem. Os 36 controles ficaram `covered` em todos os horizontes;
- comparacao: `FOGOUSDT` e `ZAMAUSDT` tiveram percentil 1,0000 nos tres horizontes; `SPORTFUNUSDT` 1,0000 em 1h/4h e 0,8889 em 24h; `ACUUSDT` 1,0000 em 1h, 0,6667 em 4h e 0,2222 em 24h. A direcao medida e majoritariamente `short`, com excecao de `SPORTFUNUSDT` em 4h;
- conclusao: os quatro contratos cobertos tem apenas um evento real cada. Mesmo onde a amplitude excede os nove controles, o status permanece `thin_event_sample` e o veredito `needs_more_data`; nao houve promocao, paper trading ou execucao de `btengine`.

## Auditoria de acionabilidade de cronogramas

Comando de reproducao:

```powershell
python -m tbot_cripto_news.cli collect-schedules --sources config/sources.json --output runs/schedule_actionability_20260709/schedule_events.jsonl
python -m tbot_cripto_news.cli filter-schedule-events --input runs/schedule_actionability_20260709/schedule_events.jsonl --events-output runs/schedule_actionability_20260709/filtered_schedule_events.jsonl --audit-output runs/schedule_actionability_20260709/schedule_filter_audit.csv --report-output runs/schedule_actionability_20260709/schedule_filter_report.md --quote-asset USDT
python -m tbot_cripto_news.cli collect-schedules --sources config/sources.json --source-id ethereum_mainnet_upgrades_static --output runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_events.jsonl
python -m tbot_cripto_news.cli filter-schedule-events --input runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_events.jsonl --events-output runs/ethereum_mainnet_upgrades_actionability_20260709/filtered_schedule_events.jsonl --audit-output runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_filter_audit.csv --report-output runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_filter_report.md --quote-asset USDT
```

Resultado local:

- auditoria de roadmap: `ethereum_roadmap_static`, 2 eventos coletados, 0 mantidos, 2 rejeicoes `roadmap_context_only`;
- fonte acionavel adicionada: `ethereum_mainnet_upgrades_static`, com anuncios oficiais Ethereum Foundation de Shapella, Dencun e Pectra;
- eventos acionaveis coletados: 3;
- eventos acionaveis mantidos: 3;
- rejeicoes na fonte acionavel: 0;
- simbolo derivado: `ETHUSDT`;
- precisao: `minute`;
- fronteira: `research_only`, `real_trading=false`, `promotion_claim=false`.

Leitura pratica: o roadmap Ethereum cadastrado no `config/sources.json` segue sendo fonte oficial de contexto, mas nao entra em candle download porque nao traz `event_time` acionavel. A nova fonte `ethereum_mainnet_upgrades_static` resolve o primeiro lote de timestamps reais com ativacoes oficiais de mainnet em `ETHUSDT`.

## Sensibilidade de upgrades Ethereum mainnet

Comandos de reproducao:

```powershell
python -m tbot_cripto_news.cli collect-binance-klines --symbol ETHUSDT --market spot --interval 1m --start 2023-04-05T00:00:00Z --end 2023-04-20T00:00:00Z --output runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles/parts/ETHUSDT_shapella_1m.csv
python -m tbot_cripto_news.cli collect-binance-klines --symbol ETHUSDT --market spot --interval 1m --start 2024-03-06T00:00:00Z --end 2024-03-21T00:00:00Z --output runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles/parts/ETHUSDT_dencun_1m.csv
python -m tbot_cripto_news.cli collect-binance-klines --symbol ETHUSDT --market spot --interval 1m --start 2025-04-30T00:00:00Z --end 2025-05-15T00:00:00Z --output runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles/parts/ETHUSDT_pectra_1m.csv
python -m tbot_cripto_news.cli collect-binance-klines --symbol BTCUSDT --market spot --interval 1m --start 2023-04-05T00:00:00Z --end 2023-04-20T00:00:00Z --output runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles/parts/BTCUSDT_shapella_1m.csv
python -m tbot_cripto_news.cli collect-binance-klines --symbol BTCUSDT --market spot --interval 1m --start 2024-03-06T00:00:00Z --end 2024-03-21T00:00:00Z --output runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles/parts/BTCUSDT_dencun_1m.csv
python -m tbot_cripto_news.cli collect-binance-klines --symbol BTCUSDT --market spot --interval 1m --start 2025-04-30T00:00:00Z --end 2025-05-15T00:00:00Z --output runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles/parts/BTCUSDT_pectra_1m.csv
python -m tbot_cripto_news.cli audit-event-candle-coverage --input runs/ethereum_mainnet_upgrades_actionability_20260709/filtered_schedule_events.jsonl --candles-dir runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --output runs/ethereum_mainnet_upgrades_sensitivity_20260709/event_candle_coverage.csv --report-output runs/ethereum_mainnet_upgrades_sensitivity_20260709/event_candle_coverage.md
python -m tbot_cripto_news.cli build-news-sensitivity --input runs/ethereum_mainnet_upgrades_actionability_20260709/filtered_schedule_events.jsonl --candles-dir runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --benchmark-symbol BTCUSDT --benchmark-candles runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles/BTCUSDT_1m.csv --min-events 3 --event-output runs/ethereum_mainnet_upgrades_sensitivity_20260709/news_sensitivity_events.csv --score-output runs/ethereum_mainnet_upgrades_sensitivity_20260709/news_sensitivity_scores.csv --report-output runs/ethereum_mainnet_upgrades_sensitivity_20260709/news_sensitivity_report.md
python -m tbot_cripto_news.cli compare-news-sensitivity-baseline --event-rows runs/ethereum_mainnet_upgrades_sensitivity_20260709/news_sensitivity_events.csv --baseline-rows runs/ethereum_mainnet_upgrades_sensitivity_20260709/baseline_sensitivity_events.csv --symbol ETHUSDT --event-type upgrade --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --min-events 3 --min-baselines 30 --output runs/ethereum_mainnet_upgrades_sensitivity_20260709/news_sensitivity_baseline_comparison.csv --report-output runs/ethereum_mainnet_upgrades_sensitivity_20260709/news_sensitivity_baseline_comparison.md
```

Resultado local:

- janelas baixadas: Shapella 2023-04-05 a 2023-04-20, Dencun 2024-03-06 a 2024-03-21 e Pectra 2025-04-30 a 2025-05-15;
- candles consolidados: 64.803 linhas por simbolo para `ETHUSDT` e `BTCUSDT`;
- cobertura dos eventos: 3 linhas, 3 `covered`, 0 bloqueios;
- linhas de sensibilidade de evento: 9;
- scores `ETHUSDT/upgrade`: 89,5482 bps em 1h, 129,4031 bps em 4h e 541,1332 bps em 24h;
- controles locais: 123 horarios em grade de 6h nas mesmas janelas, excluindo 48h ao redor de cada upgrade;
- cobertura dos controles: 123/123 `covered`;
- comparacao contra controles: 0 `strong_discovery_candidate`, 1 `continue_research` e 2 `deprioritize`;
- fronteira: `research_only`, `real_trading=false`, `promotion_claim=false`.

| symbol | event_type | horizonte | eventos | controles | mediana evento bps | mediana controle bps | p90 controle bps | percentil | veredito | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `ETHUSDT` | `upgrade` | 24h | 3 | 123 | 541,1332 | 323,0751 | 857,9945 | 0,7642 | `continue_research` | long |
| `ETHUSDT` | `upgrade` | 1h | 3 | 123 | 89,5482 | 57,7539 | 197,3517 | 0,6585 | `deprioritize` | long |
| `ETHUSDT` | `upgrade` | 4h | 3 | 123 | 129,4031 | 134,8684 | 343,1225 | 0,4959 | `deprioritize` | short |

Leitura pratica: upgrades oficiais Ethereum ficam mais interessantes em 24h do que em 1h/4h, mas a mediana do evento ainda nao bate o p90 dos controles e a amostra tem so 3 ativacoes. A proxima decisao pragmatica e ampliar fontes oficiais com timestamp real, como upgrades de outros L1/L2, unlocks e incidentes verificaveis, antes de abrir matriz `btengine`.

## Sensibilidade de upgrades BNB Smart Chain mainnet

Comandos de reproducao:

```powershell
python -m tbot_cripto_news.cli collect-schedules --sources config/sources.json --source-id bnb_smart_chain_mainnet_upgrades_static --output runs/bnb_smart_chain_upgrades_actionability_20260709/schedule_events.jsonl
python -m tbot_cripto_news.cli filter-schedule-events --input runs/bnb_smart_chain_upgrades_actionability_20260709/schedule_events.jsonl --events-output runs/bnb_smart_chain_upgrades_actionability_20260709/filtered_schedule_events.jsonl --audit-output runs/bnb_smart_chain_upgrades_actionability_20260709/schedule_filter_audit.csv --report-output runs/bnb_smart_chain_upgrades_actionability_20260709/schedule_filter_report.md --quote-asset USDT
python -m tbot_cripto_news.cli audit-event-candle-coverage --input runs/bnb_smart_chain_upgrades_actionability_20260709/filtered_schedule_events.jsonl --output runs/bnb_smart_chain_upgrades_sensitivity_20260709/event_candle_coverage.csv --report-output runs/bnb_smart_chain_upgrades_sensitivity_20260709/event_candle_coverage.md --candle BNBUSDT=runs/bnb_smart_chain_upgrades_sensitivity_20260709/candles/BNBUSDT_1m.csv --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --symbol BNBUSDT
python -m tbot_cripto_news.cli build-news-sensitivity --input runs/bnb_smart_chain_upgrades_actionability_20260709/filtered_schedule_events.jsonl --event-output runs/bnb_smart_chain_upgrades_sensitivity_20260709/news_sensitivity_events.csv --score-output runs/bnb_smart_chain_upgrades_sensitivity_20260709/news_sensitivity_scores.csv --report-output runs/bnb_smart_chain_upgrades_sensitivity_20260709/news_sensitivity_report.md --candle BNBUSDT=runs/bnb_smart_chain_upgrades_sensitivity_20260709/candles/BNBUSDT_1m.csv --benchmark-symbol BTCUSDT --benchmark-candles runs/bnb_smart_chain_upgrades_sensitivity_20260709/candles/BTCUSDT_1m.csv --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --symbol BNBUSDT --min-events 3
python -m tbot_cripto_news.cli audit-event-candle-coverage --input runs/bnb_smart_chain_upgrades_sensitivity_20260709/baseline_events.jsonl --output runs/bnb_smart_chain_upgrades_sensitivity_20260709/baseline_candle_coverage.csv --report-output runs/bnb_smart_chain_upgrades_sensitivity_20260709/baseline_candle_coverage.md --candle BNBUSDT=runs/bnb_smart_chain_upgrades_sensitivity_20260709/candles/BNBUSDT_1m.csv --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --symbol BNBUSDT --include-baselines
python -m tbot_cripto_news.cli build-news-sensitivity --input runs/bnb_smart_chain_upgrades_sensitivity_20260709/baseline_events.jsonl --event-output runs/bnb_smart_chain_upgrades_sensitivity_20260709/baseline_sensitivity_events.csv --score-output runs/bnb_smart_chain_upgrades_sensitivity_20260709/baseline_sensitivity_scores.csv --report-output runs/bnb_smart_chain_upgrades_sensitivity_20260709/baseline_sensitivity_report.md --candle BNBUSDT=runs/bnb_smart_chain_upgrades_sensitivity_20260709/candles/BNBUSDT_1m.csv --benchmark-symbol BTCUSDT --benchmark-candles runs/bnb_smart_chain_upgrades_sensitivity_20260709/candles/BTCUSDT_1m.csv --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --symbol BNBUSDT --min-events 30 --include-baselines
python -m tbot_cripto_news.cli compare-news-sensitivity-baseline --event-rows runs/bnb_smart_chain_upgrades_sensitivity_20260709/news_sensitivity_events.csv --baseline-rows runs/bnb_smart_chain_upgrades_sensitivity_20260709/baseline_sensitivity_events.csv --symbol BNBUSDT --event-type upgrade --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --min-events 3 --min-baselines 30 --output runs/bnb_smart_chain_upgrades_sensitivity_20260709/news_sensitivity_baseline_comparison.csv --report-output runs/bnb_smart_chain_upgrades_sensitivity_20260709/news_sensitivity_baseline_comparison.md
```

Resultado local:

- fonte: `bnb_smart_chain_mainnet_upgrades_static`, baseada em releases oficiais do repositorio `bnb-chain/bsc`;
- eventos acionaveis coletados: 9;
- eventos acionaveis mantidos: 9;
- rejeicoes na fonte acionavel: 0;
- simbolo derivado: `BNBUSDT`;
- precisao: `minute`;
- candles consolidados: 194.400 linhas por simbolo para `BNBUSDT` e `BTCUSDT`;
- cobertura dos eventos: 9 linhas, 9 `covered`, 0 bloqueios;
- linhas de sensibilidade de evento: 27;
- scores `BNBUSDT/upgrade`: 36,4118 bps em 1h, 93,5374 bps em 4h e 276,5111 bps em 24h;
- controles locais: 396 horarios em grade de 6h nas mesmas janelas, excluindo 48h ao redor de cada upgrade;
- cobertura dos controles: 396/396 `covered`;
- comparacao contra controles: 0 `strong_discovery_candidate`, 0 `continue_research` e 3 `deprioritize`;
- fronteira: `research_only`, `real_trading=false`, `promotion_claim=false`.

| symbol | event_type | horizonte | eventos | controles | mediana evento bps | mediana controle bps | p90 controle bps | percentil | veredito | bias |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `BNBUSDT` | `upgrade` | 24h | 9 | 396 | 276,5111 | 200,7066 | 491,0662 | 0,7071 | `deprioritize` | short |
| `BNBUSDT` | `upgrade` | 4h | 9 | 396 | 93,5374 | 80,4858 | 181,9385 | 0,5808 | `deprioritize` | mixed |
| `BNBUSDT` | `upgrade` | 1h | 9 | 396 | 36,4118 | 36,0898 | 90,0289 | 0,5076 | `deprioritize` | mixed |

Leitura pratica: BNB Smart Chain e uma boa fonte para validar o pipeline porque tem nove timestamps oficiais, cobertura limpa e controles locais robustos. Como sinal, porem, os upgrades nao passaram nem do criterio de `continue_research`: o melhor horizonte ficou abaixo do p75 dos controles. A decisao pragmatica e nao abrir matriz `btengine` para `BNBUSDT/upgrade` agora e continuar procurando fontes oficiais com impacto mais direto, como unlocks, incidentes, governance executavel ou novas listagens/futures com amostra maior.

Comando recomendado para a proxima janela de backfill:

```powershell
python -m tbot_cripto_news.cli collect-binance-announcements --sources config/sources.json --cms-list --page-size 20 --max-pages 120 --title-event-type binance_futures_listing --max-detail-candidates 5 --skip-existing-output-codes --request-delay-s 3 --detail-retries 1 --skip-list-errors --skip-detail-errors --timeout-s 12 --output runs/binance_announcements_cms_backfill_20260709/futures_candidate_announcements.jsonl
```

## Campos principais do ranking

- `news_sensitivity_score`: mediana da maior excursao absoluta pos-evento, ponderada pelo tamanho da amostra.
- `sample_status`: `ok` quando ha pelo menos `min_events`; `thin_sample` quando ainda e apenas pista.
- `median_abs_return_bps`: movimento direcional medio em bps absolutos.
- `median_max_abs_excursion_bps`: amplitude pos-evento, boa para detectar ativos que se movem mas nao necessariamente sustentam direcao.
- `median_abs_excess_return_bps`: movimento excedente contra benchmark, quando informado.
- `directional_bias`: `long`, `short` ou `mixed`, apenas como hipotese.
- `event_percentile_vs_controls`: percentil da mediana do evento contra a distribuicao de controles sem evento.
- `baseline_verdict`: triagem de descoberta (`strong_discovery_candidate`, `continue_research`, `deprioritize` ou `needs_more_data`), ainda sem promocao operacional.

## Criterio para ir ao btengine

Um ativo/tipo de evento so deve entrar na proxima fila de `btengine` quando tiver:

- amostra minima `sample_status=ok`;
- score alto contra o resto do universo;
- mediana de movimento acima de controles sem evento, idealmente acima do p90;
- candles completos na janela de reacao;
- evento com fonte oficial ou exchange;
- benchmark BTC/ETH usado quando possivel;
- direcao tratada como hipotese, nao como sinal aprovado.

Esta fase continua `research_only`: nao aprova paper/live, nao promove sinal e nao autoriza trading real.

## Snapshot CMS futures expandido

Resultado local do backfill expandido em `2026-07-12`:

- o corpus `runs/binance_announcements_cms_backfill_20260709/futures_candidate_announcements.jsonl` chegou a 120 artigos CMS; o filtro reteve 40 eventos cripto e rejeitou 80;
- correcao de qualidade: `XAGUSDT` foi removido do universo cripto. O anuncio identifica o ativo subjacente como prata, cotada por onca troy; `XAG`, `underlying asset silver` e `troy ounce of silver` agora sao bloqueios deterministas de commodity/macro, cobertos por teste de regressao;
- contratos novos avaliados: `NIGHTUSDT`, `USUSDT`, `CYSUSDT`, `RAVEUSDT`, `ZKPUSDT`, `GUAUSDT`, `IRUSDT`, `LITUSDT`, `BREVUSDT`, `COLLECTUSDT`, `MAGMAUSDT`, `ARXUSDT`, `CAPUSDT`, `DATAIPUSDT` e `DATAIPUSDC`;
- candles: cada contrato recebeu 6.121 velas USD-M de um minuto, desde seu horario operacional ate mais 102 horas. Os 15 eventos passaram cobertura de 1h, 4h e 24h, sem linhas para revisao;
- controles: nove horarios pos-listagem por contrato, em grade determinista de seis horas entre +30h e +78h. Os 135 controles tambem tiveram cobertura completa nos tres horizontes;
- comparacao: foram produzidas 45 linhas evento-horizonte contra nove controles cada. Em 34/45 linhas, a excursao absoluta do evento superou todos os controles; ainda assim, todas as 45 linhas ficaram `thin_event_sample` com veredito `needs_more_data`, pois cada contrato tem apenas uma listagem real;
- fronteira: nenhuma direcao medida e uma recomendacao de long/short. Nao houve paper trading, execucao real ou abertura de matriz `btengine`.

Artefatos principais:

- `runs/binance_announcements_cms_backfill_20260709/expanded_batch_120_futures_listing_candle_coverage.csv`;
- `runs/binance_announcements_cms_backfill_20260709/post_listing_baseline/*_news_sensitivity_baseline_comparison.csv`;
- `runs/binance_announcements_cms_backfill_20260709/futures_listing_filter_report.md`.

Decisao pratica: continuar a busca historica por novas listagens de contratos ja cobertos, pois uma nova listagem do mesmo simbolo e o caminho necessario para sair de `thin_event_sample`. Percentis altos de uma unica estreia so confirmam que a etapa de medicao funciona; nao confirmam repetibilidade nem uma tese de trading.

## Incremento CMS futures para 125 artigos

Resultado local do lote concluido em `2026-07-13`:

- o corpus chegou a 125 artigos CMS, dos quais 42 foram mantidos como listagens cripto e 83 rejeitados: 39 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 4 `commodity_or_macro_underlying` e 3 `event_type_not_selected`;
- `WETUSDT`, com horario operacional `2025-12-10T07:00:00Z`, e `POWERUSDT`, com horario `2025-12-06T09:00:00Z`, foram as duas novas listagens cripto retidas;
- o ajuste de tamanho de contrato de `KORUUSDT` foi rejeitado como TradFi e os dois anuncios de collateral/leverage foram rejeitados por nao serem listagens diretas;
- cada novo contrato recebeu 6.121 candles Binance USD-M Futures de um minuto, do horario operacional ate `+102h`. Ambos ficaram `covered` em 1h, 4h e 24h, sem atraso de entrada e sem linha para revisao;
- cada contrato recebeu nove controles deterministas entre `+30h` e `+78h`, em grade de seis horas. Os 18 controles ficaram cobertos nos tres horizontes;
- todas as seis comparacoes continuam `thin_event_sample` com veredito `needs_more_data`, porque existe somente uma listagem real por simbolo.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `WETUSDT` | 1h | 651,4050 | 340,5757 | 718,2320 | 0,6667 | nao | short |
| `WETUSDT` | 4h | 2.449,8231 | 859,3272 | 1.236,3883 | 1,0000 | sim | long |
| `WETUSDT` | 24h | 3.512,9764 | 1.301,7968 | 1.934,5162 | 1,0000 | sim | short |
| `POWERUSDT` | 1h | 3.165,6567 | 325,4387 | 715,2373 | 1,0000 | sim | long |
| `POWERUSDT` | 4h | 3.728,7499 | 1.125,9974 | 2.037,5214 | 1,0000 | sim | long |
| `POWERUSDT` | 24h | 5.173,4864 | 2.625,5369 | 5.859,7100 | 0,6667 | nao | long |

Leitura pratica: `WETUSDT` e `POWERUSDT` confirmam que estreias de contratos podem produzir amplitudes grandes, mas nao acrescentam repetibilidade por simbolo. O proximo lote deve continuar buscando historico e, quando possivel, recorrencia por ativo; nenhuma destas linhas autoriza `btengine`, paper trading ou trading real.

## Incremento CMS futures para 130 artigos

Resultado local do lote concluido em `2026-07-13`:

- o corpus chegou a 130 artigos CMS distintos; o filtro expandiu esses artigos em 135 linhas evento-simbolo, reteve 47 listagens cripto e rejeitou 88: 43 `not_direct_listing_announcement`, 38 `tradfi_or_stock_underlying`, 4 `commodity_or_macro_underlying` e 3 `event_type_not_selected`;
- novos artigos analisados: uma listagem de `SENTUSDT`; uma listagem multi-contrato de `CLANKERUSDT` e `BEATUSDT`; e tres anuncios rejeitados por serem mudanca operacional, conversao pre-market ou ajuste de funding de TradFi;
- os horarios operacionais usados foram `SENTUSDT` em `2025-11-14T12:45:00Z`, `CLANKERUSDT` em `2025-11-12T12:00:00Z` e `BEATUSDT` em `2025-11-12T12:15:00Z`. Para `BEATUSDT`, a medicao usa `metadata.symbol_event_times`, e nao o horario geral do artigo;
- cada simbolo recebeu 6.121 candles Binance USD-M Futures de um minuto, da listagem ate `+102h`; os tres eventos ficaram `covered` em 1h, 4h e 24h, sem atrasos na vela de entrada;
- nove controles deterministas por simbolo, em grade de seis horas entre `+30h` e `+78h`, tambem tiveram cobertura integral: 27/27 controles e 81 linhas controle-horizonte;
- as comparacoes produziram tres horizontes por simbolo. Em todos os nove, a excursao do evento superou os nove controles, mas o mecanismo retornou corretamente `thin_event_sample` e `needs_more_data`, com zero candidatos de continuidade ou fortes.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `SENTUSDT` | 1h | 7.272,7273 | 243,1611 | 496,2406 | 1,0000 | sim | long |
| `SENTUSDT` | 4h | 7.272,7273 | 444,7853 | 860,3667 | 1,0000 | sim | long |
| `SENTUSDT` | 24h | 7.272,7273 | 889,5706 | 1.473,3542 | 1,0000 | sim | long |
| `CLANKERUSDT` | 1h | 855,3902 | 257,9715 | 296,8797 | 1,0000 | sim | short |
| `CLANKERUSDT` | 4h | 1.479,0412 | 473,0725 | 553,5289 | 1,0000 | sim | short |
| `CLANKERUSDT` | 24h | 2.048,1654 | 1.084,9057 | 1.181,6019 | 1,0000 | sim | short |
| `BEATUSDT` | 1h | 2.467,0571 | 534,6442 | 686,9492 | 1,0000 | sim | short |
| `BEATUSDT` | 4h | 6.105,4173 | 1.420,7401 | 2.021,5604 | 1,0000 | sim | long |
| `BEATUSDT` | 24h | 6.350,6589 | 2.272,1834 | 2.587,4477 | 1,0000 | sim | long |

Leitura pratica: as amplitudes sao fortes como observacao isolada, mas nao constituem sinal long/short nem criterio para `btengine`. A limitacao e estatistica, nao de cobertura: ha uma unica listagem real por ativo, enquanto o minimo configurado e tres. A proxima coleta deve priorizar recorrencia de eventos do mesmo tipo em ativos que ja tenham historico mensuravel, mantendo controles locais e a fronteira `research_only`.

## Incremento CMS futures para 145 artigos

Resultado local do lote concluido em `2026-07-13`:

- o corpus persistido foi validado por `metadata.binance_article_code` e chegou a 145 artigos CMS distintos; este snapshot substitui a contagem documental anterior;
- o filtro final reteve 50 listagens cripto e rejeitou 95: 48 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 7 `commodity_or_macro_underlying` e 3 `event_type_not_selected`;
- correcao de qualidade: marcadores genericos `tradfi` e `traditional assets` passaram a bloquear somente quando aparecem no titulo. Evidencias especificas de equity, stock, ETF, indice, Nasdaq e NYSE continuam bloqueando no texto completo;
- a regressao cobre `CCUSDT`: Canton Network e uma blockchain L1 e nao deve ser rejeitada somente porque sua descricao menciona instituicoes TradFi. A mesma correcao recuperou `RLSUSDT`, ja presente no corpus, cuja descricao de projeto tambem usava TradFi como contexto;
- contratos medidos: `RLSUSDT` em `2025-12-02T10:00:00Z`, `STABLEUSDT` em `2025-11-06T12:00:00Z` e `CCUSDT` em `2025-10-31T12:00:00Z`;
- cada contrato recebeu 6.121 candles Binance USD-M Futures de um minuto, desde a vela operacional ate `+102h`; os tres eventos ficaram `covered` em 1h, 4h e 24h, sem linhas para revisao;
- foram criados nove controles deterministas por contrato entre `+30h` e `+78h`. Os 27 controles tiveram cobertura integral e produziram 81 linhas controle-horizonte;
- todas as nove comparacoes permaneceram `thin_event_sample` e `needs_more_data`, pois existe somente uma listagem real por ativo. Nao houve candidato forte, candidato de continuidade ou abertura de `btengine`.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `RLSUSDT` | 1h | 1.475,0000 | 276,1178 | 494,1997 | 1,0000 | sim | short |
| `RLSUSDT` | 4h | 1.718,7500 | 702,0335 | 1.072,2823 | 0,8889 | nao | long |
| `RLSUSDT` | 24h | 2.037,1875 | 1.935,9325 | 2.547,0348 | 0,5556 | nao | short |
| `STABLEUSDT` | 1h | 6.168,9655 | 388,9923 | 589,8214 | 1,0000 | sim | short |
| `STABLEUSDT` | 4h | 6.168,9655 | 1.038,5551 | 2.443,5394 | 1,0000 | sim | short |
| `STABLEUSDT` | 24h | 6.168,9655 | 1.669,3574 | 2.443,5394 | 1,0000 | sim | short |
| `CCUSDT` | 1h | 25.225,0489 | 278,4810 | 401,4168 | 1,0000 | sim | long |
| `CCUSDT` | 4h | 25.225,0489 | 729,2954 | 953,9260 | 1,0000 | sim | long |
| `CCUSDT` | 24h | 25.225,0489 | 1.320,5128 | 1.692,4911 | 1,0000 | sim | long |

Leitura pratica: `CCUSDT` e `STABLEUSDT` tiveram estreias extremas contra os controles locais, enquanto `RLSUSDT` perdeu diferenciacao em 24h. Nenhum resultado mede repetibilidade, porque cada ativo tem um unico evento real. As direcoes da tabela sao descricoes retrospectivas, nao sinais long/short nem autorizacao para paper/live.

## Incremento CMS futures para 150 artigos

Resultado local do lote concluido em `2026-07-13`:

- a coleta percorreu ate 100 paginas do CMS, excluiu os 145 article codes existentes antes do limite, detalhou cinco candidatos ineditos e terminou sem erros de lista ou detalhe;
- o corpus chegou a 150 artigos CMS distintos; o filtro reteve 53 listagens cripto e rejeitou 97: 50 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 7 `commodity_or_macro_underlying` e 3 `event_type_not_selected`;
- tres artigos foram mantidos: `KITEUSDT` em `2025-10-29T10:30:00Z`, `ATUSDT` em `2025-10-29T11:30:00Z`, e a listagem conjunta de `LABUSDT` em `2025-10-17T14:30:00Z` com `RIVERUSDT` em `2025-10-17T14:45:00Z`. O horario especifico de `RIVERUSDT` veio de `metadata.symbol_event_times`;
- dois artigos foram rejeitados como `not_direct_listing_announcement`: conversao de pre-market para contrato padrao e um anuncio operacional cujo titulo nao representa nova listagem direta;
- cada contrato recebeu 6.121 candles Binance USD-M Futures de um minuto, desde seu horario operacional ate `+102h`. Os quatro eventos ficaram `covered` em 1h, 4h e 24h, sem linhas para revisao;
- foram gerados nove controles deterministas por contrato, em grade de seis horas entre `+30h` e `+78h`. Os 36 controles ficaram integralmente cobertos e produziram 108 linhas controle-horizonte;
- as 12 comparacoes ficaram `thin_event_sample` e `needs_more_data`, com um evento real e nove controles por simbolo. Nao houve candidato formal de continuidade ou forte e o `btengine` permaneceu bloqueado.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `KITEUSDT` | 1h | 50.000,0000 | 438,9038 | 744,7413 | 1,0000 | sim | long |
| `KITEUSDT` | 4h | 50.000,0000 | 752,2309 | 1.811,9179 | 1,0000 | sim | long |
| `KITEUSDT` | 24h | 50.000,0000 | 1.350,5920 | 2.295,0540 | 1,0000 | sim | long |
| `ATUSDT` | 1h | 2.573,9130 | 201,9340 | 286,2595 | 1,0000 | sim | short |
| `ATUSDT` | 4h | 2.573,9130 | 546,0751 | 928,9758 | 1,0000 | sim | short |
| `ATUSDT` | 24h | 2.973,9130 | 1.369,0170 | 1.966,8246 | 1,0000 | sim | short |
| `LABUSDT` | 1h | 5.536,5785 | 634,2472 | 1.341,5131 | 1,0000 | sim | long |
| `LABUSDT` | 4h | 5.536,5785 | 1.266,3185 | 1.454,8275 | 1,0000 | sim | long |
| `LABUSDT` | 24h | 5.536,5785 | 2.615,8232 | 4.272,5492 | 1,0000 | sim | short |
| `RIVERUSDT` | 1h | 3.046,6667 | 491,6913 | 674,0165 | 1,0000 | sim | short |
| `RIVERUSDT` | 4h | 3.511,1111 | 788,1269 | 1.665,7094 | 1,0000 | sim | short |
| `RIVERUSDT` | 24h | 3.511,1111 | 1.890,4404 | 3.901,5055 | 0,7778 | nao | short |

Leitura pratica: `KITEUSDT` abriu a `0,05` e atingiu `0,30` na primeira vela, o que explica a excursao de 50.000 bps. Esse valor descreve a microestrutura extrema da estreia e nao deve ser extrapolado como retorno executavel. Os quatro contratos continuam com somente uma listagem real; portanto, mesmo quando superam todos os controles, os resultados nao medem repetibilidade e nao autorizam sinal long/short, paper/live ou `btengine`.

## Incremento CMS futures para 155 artigos

Resultado local do lote concluido em `2026-07-13`:

- a coleta CMS excluiu os 150 article codes ja persistidos, detalhou cinco candidatos ineditos e terminou sem erros de lista ou detalhe;
- o corpus chegou a 155 artigos CMS distintos; o filtro reteve 54 listagens cripto e rejeitou 101: 53 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 8 `commodity_or_macro_underlying` e 3 `event_type_not_selected`;
- quatro candidatos novos foram corretamente rejeitados: adiamento de `AIAUSDT`, conversao de pre-market de `LITUSDT`, ajuste de collateral/leverage e contratos TradFi. A unica nova listagem cripto retida foi `METUSDT`, com horario operacional `2025-10-11T12:30:00Z`;
- `METUSDT` recebeu 6.121 candles Binance USD-M Futures de um minuto, do horario operacional ate `+102h`. A cobertura do evento ficou completa em 1h, 4h e 24h, sem linhas para revisao;
- nove controles deterministas foram gerados entre `+30h` e `+78h`, em grade de seis horas. Os nove controles tambem tiveram cobertura completa nos tres horizontes e produziram 27 linhas controle-horizonte;
- a comparacao permaneceu `thin_event_and_baseline` e `needs_more_data`: ha somente uma listagem real e nove controles, abaixo dos minimos formais de 10 e 30. Nao houve candidato de continuidade, candidato forte ou abertura de `btengine`.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `METUSDT` | 1h | 986,6667 | 197,6525 | 328,6626 | 1,0000 | long |
| `METUSDT` | 4h | 1.400,0000 | 695,1027 | 1.444,5015 | 0,7778 | long |
| `METUSDT` | 24h | 1.400,0000 | 1.541,5614 | 2.178,1234 | 0,2222 | short |

Leitura pratica: a estreia de `METUSDT` teve amplitude elevada em 1h e ficou acima do p75 dos controles em 4h, mas ja nao se diferenciou da volatilidade local em 24h. O `bias` e puramente descritivo e muda entre horizontes; nao e sinal long/short. Com uma unica estreia medida, o resultado e uma observacao de microestrutura, nao evidencia repetivel nem criterio para paper/live ou `btengine`.

## Incremento CMS futures para 160 artigos

Resultado local do lote concluido em `2026-07-13`:

- a coleta CMS excluiu os 155 article codes ja persistidos, detalhou cinco candidatos ineditos e terminou sem erros de lista ou detalhe;
- o corpus chegou a 160 artigos CMS distintos; apos a correcao do filtro, foram retidas 59 listagens cripto e rejeitados 101 artigos: 53 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 8 `commodity_or_macro_underlying` e 3 `event_type_not_selected`;
- `YBUSDT` em `2025-10-10T14:45:00Z`, `MONUSDT` em `2025-10-10T07:15:00Z`, `GIGGLEUSDT` em `2025-10-09T09:45:00Z` e `4USDT` em `2025-10-08T11:30:00Z` foram as quatro listagens novas. Um anuncio de funding rate foi corretamente rejeitado por nao ser listagem direta;
- o filtro bloqueava bases validas de um caractere. A faixa aceita passou de 2-20 para 1-20 caracteres, recuperando `4USDT` neste lote e a listagem historica de `OUSDT` em `2026-06-24T11:45:00Z`;
- o mesmo limite existia no contrato canonico `NewsEvent` e impedia controles para o ativo `4`. A validacao foi alinhada e recebeu teste de regressao para ativo numerico de um caractere;
- cada contrato recebeu candles Binance USD-M Futures de um minuto ate `+102h`. Os cinco eventos ficaram `covered` em 1h, 4h e 24h; `MONUSDT` usa a primeira vela publica, dois minutos depois do horario anunciado, e os outros quatro nao tiveram atraso de entrada;
- foram gerados nove controles deterministas por contrato, em grade de seis horas entre `+30h` e `+78h`. Os 45 controles ficaram integralmente cobertos e produziram 135 linhas controle-horizonte;
- as 15 comparacoes permaneceram `thin_event_and_baseline` e `needs_more_data`, com um evento real e nove controles por simbolo, abaixo dos minimos formais de 10 e 30. Nao houve candidato formal de continuidade, candidato forte ou abertura de `btengine`.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `YBUSDT` | 1h | 3.543,6364 | 407,3219 | 845,8712 | 1,0000 | sim | long |
| `YBUSDT` | 4h | 3.543,6364 | 853,3395 | 2.401,1547 | 1,0000 | sim | long |
| `YBUSDT` | 24h | 11.453,6364 | 2.120,7124 | 3.090,0016 | 1,0000 | sim | long |
| `MONUSDT` | 1h | 2.937,6923 | 515,0574 | 668,6859 | 1,0000 | sim | short |
| `MONUSDT` | 4h | 2.937,6923 | 664,5359 | 955,7110 | 1,0000 | sim | short |
| `MONUSDT` | 24h | 5.341,5385 | 1.544,2890 | 1.752,9412 | 1,0000 | sim | short |
| `GIGGLEUSDT` | 1h | 2.713,3333 | 623,9897 | 2.047,9282 | 0,8889 | nao | short |
| `GIGGLEUSDT` | 4h | 3.451,8519 | 1.499,3080 | 2.047,9282 | 1,0000 | sim | short |
| `GIGGLEUSDT` | 24h | 4.163,7037 | 3.099,0666 | 4.106,7723 | 0,8889 | nao | short |
| `4USDT` | 1h | 4.255,0459 | 612,8364 | 1.237,7057 | 1,0000 | sim | long |
| `4USDT` | 4h | 4.255,0459 | 1.803,6874 | 2.268,3142 | 0,8889 | nao | long |
| `4USDT` | 24h | 4.255,0459 | 6.720,4696 | 7.831,8074 | 0,1111 | nao | short |
| `OUSDT` | 1h | 1.273,7021 | 429,8385 | 557,7232 | 0,8889 | nao | short |
| `OUSDT` | 4h | 1.608,4739 | 725,4947 | 1.182,7957 | 0,8889 | nao | short |
| `OUSDT` | 24h | 2.544,7888 | 2.430,1508 | 4.372,6766 | 0,5556 | nao | short |

Leitura pratica: as estreias de `YBUSDT` e `MONUSDT` foram extremas contra os controles locais nos tres horizontes, mas cada contrato tem uma unica observacao real. `GIGGLEUSDT`, `4USDT` e `OUSDT` tambem mostram que uma amplitude inicial alta pode perder diferenciacao em horizontes maiores. Os `bias` sao retrospectivos e nao constituem sinal long/short; o lote continua insuficiente para paper/live ou `btengine`.

## Incremento CMS futures para 165 artigos

Resultado local do lote concluido em `2026-07-13`:

- a coleta CMS excluiu os 160 article codes ja persistidos, detalhou cinco candidatos ineditos e terminou sem erros de lista ou detalhe;
- o corpus chegou a 165 artigos CMS distintos; o filtro reteve 61 listagens cripto e rejeitou 104 artigos: 55 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 8 `commodity_or_macro_underlying` e 4 `event_type_not_selected`;
- dois artigos foram mantidos: a listagem conjunta de `AKEUSDT` em `2025-09-26T12:30:00Z` e `ORDERUSDT` em `2025-09-26T12:45:00Z`, alem de `FLUIDUSDT` em `2025-09-24T10:15:00Z`. O horario de `ORDERUSDT` veio de `metadata.symbol_event_times`;
- uma promocao de taxa USDC-M foi rejeitada por estar fora do tipo selecionado; um ajuste de collateral/leverage e a conversao pre-market de `STABLEUSDT` foram rejeitados por nao serem listagens diretas;
- cada contrato recebeu 6.121 candles Binance USD-M Futures de um minuto, desde seu horario operacional ate `+102h`. Os tres eventos ficaram `covered` em 1h, 4h e 24h, sem linhas para revisao;
- foram gerados nove controles deterministas por contrato, em grade de seis horas entre `+30h` e `+78h`. Os 27 controles ficaram integralmente cobertos e produziram 81 linhas controle-horizonte;
- seis das nove comparacoes superaram todos os controles, mas todas permaneceram `thin_event_and_baseline` e `needs_more_data`: ha somente um evento real e nove controles por simbolo, abaixo dos minimos formais de 10 e 30. Nao houve candidato formal de continuidade, candidato forte ou abertura de `btengine`.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `AKEUSDT` | 1h | 4.090,8475 | 528,1792 | 1.036,2161 | 1,0000 | sim | short |
| `AKEUSDT` | 4h | 4.090,8475 | 864,4129 | 1.971,0223 | 1,0000 | sim | short |
| `AKEUSDT` | 24h | 12.332,2034 | 2.675,0481 | 3.697,1251 | 1,0000 | sim | long |
| `ORDERUSDT` | 1h | 1.997,3961 | 296,2341 | 721,6536 | 1,0000 | sim | short |
| `ORDERUSDT` | 4h | 1.997,3961 | 1.093,3240 | 1.889,3395 | 0,8889 | nao | long |
| `ORDERUSDT` | 24h | 5.906,8870 | 2.929,0284 | 7.324,4653 | 0,5556 | nao | long |
| `FLUIDUSDT` | 1h | 1.258,8767 | 166,6936 | 419,0884 | 1,0000 | sim | long |
| `FLUIDUSDT` | 4h | 1.258,8767 | 510,9739 | 682,1658 | 1,0000 | sim | short |
| `FLUIDUSDT` | 24h | 1.961,2653 | 848,2075 | 2.098,7654 | 0,7778 | nao | short |

Leitura pratica: `AKEUSDT` teve a maior excursao do lote em 24h, enquanto `ORDERUSDT` e `FLUIDUSDT` perderam diferenciacao contra os controles nos horizontes mais longos. A mudanca de `bias` entre horizontes reforca que essas direcoes sao descricoes retrospectivas, nao sinais long/short. Com uma unica estreia medida por contrato, o lote nao mede repetibilidade e nao autoriza paper/live ou `btengine`.

## Incremento CMS futures para 170 artigos

Resultado local do lote concluido em `2026-07-13`:

- a coleta CMS excluiu os 165 article codes ja persistidos, detalhou cinco candidatos ineditos e terminou sem erros de lista ou detalhe;
- o corpus chegou a 170 artigos CMS distintos; o filtro reteve 64 listagens cripto e rejeitou 106 artigos: 57 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 8 `commodity_or_macro_underlying` e 4 `event_type_not_selected`;
- tres artigos foram mantidos: a listagem conjunta de `ASTERUSDT` em `2025-09-19T12:00:00Z` e `TRADOORUSDT` em `2025-09-19T12:30:00Z`; `0GUSDT` pre-market em `2025-09-17T15:45:00Z`; e a listagem conjunta de `TOSHIUSDT` em `2025-09-17T05:30:00Z` com `STBLUSDT` em `2025-09-17T05:45:00Z`. Os horarios de `TRADOORUSDT` e `STBLUSDT` vieram de `metadata.symbol_event_times`;
- uma atualizacao de leverage/margin tiers e uma listagem de contratos trimestrais de delivery foram rejeitadas por nao serem novas listagens cripto diretas deste recorte;
- cada contrato recebeu 6.121 candles Binance USD-M Futures de um minuto, desde seu horario operacional ate `+102h`. Os cinco eventos ficaram `covered` em 1h, 4h e 24h, sem linhas para revisao;
- foram gerados nove controles deterministas por contrato, em grade de seis horas entre `+30h` e `+78h`. Os 45 controles ficaram integralmente cobertos e produziram 135 linhas controle-horizonte;
- dez das 15 comparacoes superaram todos os controles, mas todas permaneceram `thin_event_and_baseline` e `needs_more_data`: ha somente um evento real e nove controles por simbolo, abaixo dos minimos formais de 10 e 30. Nao houve candidato formal de continuidade, candidato forte ou abertura de `btengine`.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `ASTERUSDT` | 1h | 4.416,1616 | 626,5680 | 984,3081 | 1,0000 | sim | short |
| `ASTERUSDT` | 4h | 4.416,1616 | 1.328,5983 | 1.840,2282 | 1,0000 | sim | short |
| `ASTERUSDT` | 24h | 4.416,1616 | 2.163,5455 | 3.437,9989 | 0,8889 | nao | long |
| `TRADOORUSDT` | 1h | 2.958,6207 | 744,8276 | 916,6136 | 1,0000 | sim | long |
| `TRADOORUSDT` | 4h | 2.958,6207 | 1.220,8373 | 1.753,2675 | 0,8889 | nao | long |
| `TRADOORUSDT` | 24h | 2.958,6207 | 3.110,5769 | 5.270,5283 | 0,4444 | nao | long |
| `0GUSDT` | 1h | 8.340,9091 | 406,0260 | 692,0578 | 1,0000 | sim | long |
| `0GUSDT` | 4h | 8.340,9091 | 644,2286 | 960,1910 | 1,0000 | sim | long |
| `0GUSDT` | 24h | 23.090,0000 | 1.394,1780 | 2.510,1039 | 1,0000 | sim | long |
| `TOSHIUSDT` | 1h | 2.629,1990 | 164,2813 | 260,5308 | 1,0000 | sim | long |
| `TOSHIUSDT` | 4h | 4.708,0103 | 300,9344 | 352,4280 | 1,0000 | sim | long |
| `TOSHIUSDT` | 24h | 4.708,0103 | 765,2887 | 959,7909 | 1,0000 | sim | long |
| `STBLUSDT` | 1h | 3.469,6911 | 736,1963 | 1.559,7936 | 1,0000 | sim | long |
| `STBLUSDT` | 4h | 3.469,6911 | 2.178,3658 | 3.794,0618 | 0,6667 | nao | short |
| `STBLUSDT` | 24h | 3.723,5038 | 6.864,1744 | 11.801,2116 | 0,1111 | nao | short |

Leitura pratica: `0GUSDT` e `TOSHIUSDT` tiveram as maiores diferenciacoes persistentes do lote contra os controles locais. `TRADOORUSDT` e `STBLUSDT` mostram o comportamento oposto em 24h, quando a volatilidade dos controles iguala ou supera a estreia. Mesmo os casos extremos continuam sendo observacoes unicas de microestrutura; nao medem repetibilidade e nao autorizam sinal long/short, paper/live ou `btengine`.

## Incremento CMS futures para 175 artigos

Resultado local do lote concluido em `2026-07-13`:

- a coleta CMS excluiu os 170 article codes ja persistidos, detalhou cinco candidatos ineditos e terminou sem erros de lista ou detalhe; o corpus foi validado com 175 linhas, 175 `event_id` e 175 `metadata.binance_article_code` distintos;
- o filtro reteve 66 listagens cripto e rejeitou 109 artigos: 60 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 8 `commodity_or_macro_underlying` e 4 `event_type_not_selected`;
- tres artigos foram corretamente rejeitados por nao serem listagens diretas. Foram mantidos `XPINUSDT` em `2025-09-12T08:00:00Z`, `FLOCKUSDT` em `2025-09-09T06:45:00Z` e `SKYUSDT` em `2025-09-09T07:00:00Z`; o horario de `SKYUSDT` veio de `metadata.symbol_event_times`;
- os tres contratos receberam candles Binance USD-M Futures de um minuto ate `+102h`. `XPINUSDT` e `SKYUSDT` iniciaram na vela do horario anunciado; `FLOCKUSDT` iniciou em `2025-09-09T06:48:00Z`, a primeira vela publica com `open_time >= event_time`, e ainda ficou coberto em 1h, 4h e 24h sem lookahead;
- nove controles deterministas por contrato foram gerados em grade de seis horas entre `+30h` e `+78h`. Os 27 controles tiveram cobertura integral e produziram 81 linhas controle-horizonte;
- seis das nove comparacoes superaram todos os controles: as tres de `FLOCKUSDT` e as tres de `SKYUSDT`. Todas ficaram `thin_event_and_baseline` e `needs_more_data`, com um evento real e nove controles por simbolo, abaixo dos minimos formais de 10 e 30. Nao houve candidato formal de continuidade, candidato forte ou abertura de `btengine`.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `XPINUSDT` | 1h | 1.867,8851 | 573,0446 | 1.174,1037 | 0,8889 | nao | long |
| `XPINUSDT` | 4h | 2.219,3211 | 878,6354 | 1.287,2079 | 0,8889 | nao | long |
| `XPINUSDT` | 24h | 2.219,3211 | 4.052,2420 | 6.768,4332 | 0,4444 | nao | short |
| `FLOCKUSDT` | 1h | 343,0750 | 173,0603 | 255,5268 | 1,0000 | sim | long |
| `FLOCKUSDT` | 4h | 1.490,8937 | 421,9638 | 620,3060 | 1,0000 | sim | short |
| `FLOCKUSDT` | 24h | 1.935,6205 | 791,0367 | 1.091,0135 | 1,0000 | sim | short |
| `SKYUSDT` | 1h | 1.069,7546 | 191,8919 | 402,4595 | 1,0000 | sim | long |
| `SKYUSDT` | 4h | 1.069,7546 | 351,2913 | 553,6240 | 1,0000 | sim | long |
| `SKYUSDT` | 24h | 1.377,1712 | 576,3573 | 748,9598 | 1,0000 | sim | short |

Leitura pratica: `FLOCKUSDT` e `SKYUSDT` ficaram acima de todos os controles locais nos tres horizontes, mas isso ainda descreve uma unica estreia por ativo. `XPINUSDT` mostra que a diferenciacao inicial pode desaparecer em 24h. Os `bias` sao retrospectivos e nao constituem sinal long/short, criterio para paper/live ou permissao para `btengine`.

## Incremento CMS futures para 180 artigos

Resultado local do lote concluido em `2026-07-14`:

- a coleta CMS excluiu os 175 article codes ja persistidos, detalhou cinco candidatos ineditos e terminou sem erros de lista ou detalhe; o corpus foi validado com 180 linhas, 180 `event_id` e 180 `metadata.binance_article_code` distintos;
- o filtro reteve 70 listagens cripto e rejeitou 110 artigos: 61 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 8 `commodity_or_macro_underlying` e 4 `event_type_not_selected`;
- um ajuste de collateral/margem foi corretamente rejeitado. Foram mantidos `WLFIUSDC` em `2025-09-08T08:30:00Z`, `ARIAUSDT` em `2025-09-03T11:00:00Z`, `TAKEUSDT` em `2025-09-03T11:15:00Z`, `LINEAUSDT` em `2025-09-01T08:30:00Z` e `BASUSDT` em `2025-08-26T13:30:00Z`; em especial, `TAKEUSDT` preservou o horario especifico de `metadata.symbol_event_times`, 15 minutos depois de `ARIAUSDT` no mesmo anuncio;
- cada contrato recebeu 6.121 candles Binance USD-M Futures de um minuto, do horario operacional ate `+102h`. Os cinco eventos ficaram cobertos em 1h, 4h e 24h, sem linha para revisao;
- nove controles deterministas por contrato foram gerados em grade de seis horas entre `+30h` e `+78h`. Os 45 controles tiveram cobertura integral e produziram 135 linhas controle-horizonte sem skips;
- dez das 15 comparacoes superaram todos os controles: as tres de `ARIAUSDT`, `TAKEUSDT` e `LINEAUSDT`, mais `BASUSDT` em 1h. Todas ficaram `thin_event_and_baseline` e `needs_more_data`, com um evento real e nove controles por simbolo, abaixo dos minimos formais de 10 e 30. Nao houve candidato formal de continuidade, candidato forte ou abertura de `btengine`.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `WLFIUSDC` | 1h | 266,6667 | 179,3722 | 226,7359 | 0,8889 | nao | short |
| `WLFIUSDC` | 4h | 380,9524 | 339,0688 | 737,4190 | 0,5556 | nao | long |
| `WLFIUSDC` | 24h | 642,8571 | 677,0311 | 764,1700 | 0,3333 | nao | long |
| `ARIAUSDT` | 1h | 5.059,2045 | 302,3218 | 335,2843 | 1,0000 | sim | long |
| `ARIAUSDT` | 4h | 5.059,2045 | 696,4553 | 1.083,2822 | 1,0000 | sim | long |
| `ARIAUSDT` | 24h | 5.059,2045 | 1.551,0979 | 2.106,7659 | 1,0000 | sim | long |
| `TAKEUSDT` | 1h | 2.132,5000 | 305,5718 | 801,0801 | 1,0000 | sim | long |
| `TAKEUSDT` | 4h | 4.575,0000 | 894,6102 | 1.155,3469 | 1,0000 | sim | long |
| `TAKEUSDT` | 24h | 7.390,8333 | 2.146,8730 | 2.771,6129 | 1,0000 | sim | long |
| `LINEAUSDT` | 1h | 4.187,5000 | 323,9813 | 784,4779 | 1,0000 | sim | short |
| `LINEAUSDT` | 4h | 4.187,5000 | 531,9571 | 1.351,6820 | 1,0000 | sim | short |
| `LINEAUSDT` | 24h | 5.140,0000 | 1.867,4699 | 2.104,9693 | 1,0000 | sim | short |
| `BASUSDT` | 1h | 1.369,0141 | 373,7503 | 771,9697 | 1,0000 | sim | short |
| `BASUSDT` | 4h | 2.743,6620 | 940,3330 | 1.515,4910 | 0,8889 | nao | long |
| `BASUSDT` | 24h | 3.311,2676 | 2.052,7649 | 2.713,3671 | 0,8889 | nao | long |

Leitura pratica: `ARIAUSDT`, `TAKEUSDT` e `LINEAUSDT` tiveram diferenciacao persistente contra os controles locais, enquanto `WLFIUSDC` perdeu diferenciacao conforme a janela aumentou e `BASUSDT` nao superou todos os controles depois de 1h. As magnitudes refletem microestrutura de estreia e uma observacao por ativo; nao medem repetibilidade, nao definem sinal long/short e nao autorizam paper/live ou `btengine`.

## Incremento CMS futures para 185 artigos

Resultado local do lote concluido em `2026-07-14`:

- a coleta CMS excluiu os 180 article codes ja persistidos, detalhou cinco candidatos ineditos e terminou sem erros de lista ou detalhe; o corpus foi validado com 185 linhas, 185 `event_id` e 185 `metadata.binance_article_code` distintos;
- o filtro reteve 73 listagens cripto e rejeitou 112 artigos: 63 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, 8 `commodity_or_macro_underlying` e 4 `event_type_not_selected`;
- ajustes de collateral/margem e funding de contratos TradFi foram rejeitados. Foram mantidos `SOMIUSDT` em `2025-08-25T09:30:00Z`, `BIOUSDC` em `2025-08-25T07:15:00Z` e `WLFIUSDT` em `2025-08-23T08:30:00Z`;
- os tres contratos receberam 6.121 candles Binance USD-M Futures de um minuto, do horario operacional ate `+102h`. Os tres eventos e os 27 controles deterministas pos-listagem ficaram cobertos em 1h, 4h e 24h, sem linhas para revisao;
- `SOMIUSDT` e `WLFIUSDT` superaram todos os nove controles nos tres horizontes; `BIOUSDC` nao superou todos os controles. As nove comparacoes continuam `thin_event_and_baseline` e `needs_more_data`, com um evento real e nove controles por simbolo, abaixo dos minimos formais de 10 e 30. Nao houve candidato formal de continuidade, candidato forte ou abertura de `btengine`.

| symbol | horizonte | excursao evento bps | mediana controles bps | p90 controles bps | percentil | superou todos | bias |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `SOMIUSDT` | 1h | 7.433,3333 | 313,5651 | 850,7765 | 1,0000 | sim | long |
| `SOMIUSDT` | 4h | 8.711,1111 | 736,6985 | 952,0922 | 1,0000 | sim | long |
| `SOMIUSDT` | 24h | 8.855,5556 | 1.590,3890 | 2.688,5246 | 1,0000 | sim | long |
| `BIOUSDC` | 1h | 410,2208 | 392,7142 | 573,9492 | 0,6667 | nao | short |
| `BIOUSDC` | 4h | 917,1803 | 657,6021 | 866,2840 | 0,8889 | nao | short |
| `BIOUSDC` | 24h | 2.249,4796 | 1.272,1156 | 2.197,6606 | 0,8889 | nao | short |
| `WLFIUSDT` | 1h | 17.398,0100 | 335,0161 | 619,4315 | 1,0000 | sim | long |
| `WLFIUSDT` | 4h | 17.398,0100 | 667,9035 | 945,3878 | 1,0000 | sim | long |
| `WLFIUSDT` | 24h | 17.398,0100 | 1.514,6373 | 2.267,0950 | 1,0000 | sim | long |

Leitura pratica: `WLFI` agora aparece em duas listagens no nivel do ativo (`WLFIUSDC` e `WLFIUSDT`), mas cada contrato continua com somente uma estreia observada. As magnitudes de `SOMIUSDT` e `WLFIUSDT` sao sinais exploratorios de microestrutura de estreia, nao retornos executaveis nem sinais long/short. A coleta de mais contratos novos nao resolve sozinha o requisito de amostra por contrato; o proximo desenho deve agregar coortes de listagem e medir a reacao desde `published_at` em mercados que ja estavam negociaveis, com retornos ajustados por `BTCUSDT` e controles equivalentes por horario.

## Coorte ancorada em publicacao

O comando `build-publication-cohort-sensitivity` cria a camada de medicao para esse novo desenho. Diferente de `build-news-sensitivity`, ele nao usa `event_time` da listagem como ancora e nao tenta medir a primeira vela de um contrato novo. A ancora e sempre `published_at` e o mercado medido e declarado de forma explicita:

```powershell
python -m tbot_cripto_news.cli build-publication-cohort-sensitivity --input runs/binance_announcements_cms_backfill_20260709/filtered_futures_listings.jsonl --target-market WLFIUSDC=WLFIUSDT --candle WLFIUSDT=runs/binance_announcements_cms_backfill_20260709/publication_cohort_20260714/candles/WLFIUSDT_1m.csv --exchange binance_usdm_futures --benchmark-symbol BTCUSDT --benchmark-candles runs/binance_announcements_cms_backfill_20260709/publication_cohort_20260714/candles/BTCUSDT_1m.csv --event-symbol WLFIUSDC --horizon-s 300 --horizon-s 900 --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --output runs/binance_announcements_cms_backfill_20260709/publication_cohort_20260714/publication_cohort_sensitivity.csv
```

Regras do contrato:

- `--target-market` e obrigatorio e usa `EVENT_SYMBOL=TARGET_MARKET`; o codigo nao assume que o contrato anunciado ja existia antes da noticia;
- o mercado-alvo so e aceito quando ha pelo menos uma vela com `open_time < published_at`; de outro modo a linha e contada como `market_not_available_before_publication`;
- cada linha grava `reaction_anchor=published_at`, `anchor_time`, `event_symbol`, `target_market`, `market_availability=pre_existing_before_publication` e, quando disponivel, `benchmark_return_bps` e `excess_return_bps` contra BTC;
- eventos sem `published_at`, mapeamentos ausentes, candles ausentes e janelas incompletas sao bloqueios de dados, nunca resultado negativo;
- essa camada mede somente retorno pos-publicacao. Os controles equivalentes por hora UTC e dia da semana continuam como a proxima etapa e devem ser aplicados antes de qualquer ranking ou `btengine`.

O primeiro uso deve ser um lote pequeno de ativos que ja possuam mercado spot ou futures claramente anterior ao anuncio. A lista de mapeamentos deve ser persistida junto ao artefato da rodada para permitir auditoria. Nenhuma saida desta etapa constitui sinal long/short, aprovacao de paper/live ou promocao para `btengine`.

### Primeira observacao auditavel: WLFIUSDC em WLFIUSDT

O primeiro mapeamento elegivel do corpus de 185 artigos foi `WLFIUSDC=WLFIUSDT`. O anuncio de `WLFIUSDT` foi publicado em `2025-08-23T08:15:34.030000+00:00` e teve a primeira vela local em `2025-08-23T08:30:00+00:00`, ambos anteriores a publicacao de `WLFIUSDC` em `2025-09-08T07:30:25.660000+00:00`. A janela USD-M de um minuto foi coletada de `2025-09-08T07:00:00Z` ate `2025-09-09T07:31:00Z` para `WLFIUSDT` e `BTCUSDT`; ambas tem 1.472 velas e a ultima vela anterior a publicacao abre em `07:30:00Z`.

O arquivo `runs/binance_announcements_cms_backfill_20260709/publication_cohort_20260714/cohort_mapping.json` fixa os dois `event_id`, os hashes das entradas e candles, e a base de elegibilidade. A medicao em `publication_cohort_sensitivity.csv` tem apenas uma observacao: excesso contra BTC de `+2,17` bps (5m), `-59,91` bps (15m), `-104,35` bps (1h), `-163,81` bps (4h) e `+227,94` bps (24h), com excursao adversa de ate `-455,41` bps em 24h. Portanto ela nao define direcao long/short nem evidencia agregada; os controles sem evento pareados por hora UTC e dia da semana continuam obrigatorios antes de qualquer ranking ou `btengine`.

### Controles pareados por dia e horario UTC

O bloqueio de controles foi fechado em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_controls_20260715/`. A grade contem 30 segundas-feiras, todas em `07:30:25.660Z`, de `2025-09-15` a `2026-04-06`, com passo exato de sete dias. Assim, os controles preservam o dia da semana, a hora e o deslocamento intraminuto da publicacao real. A grade comeca sete dias depois de `WLFIUSDC`; o unico outro anuncio WLFI retido no corpus, `WLFIUSDT`, tambem e anterior a todos os controles.

Para cada controle foram coletadas janelas esparsas USD-M Futures de um minuto para `WLFIUSDT` e `BTCUSDT`, de `07:00Z` ate `07:31Z` do dia seguinte. As 60 janelas tem 1.472 velas cada, sem duplicatas ou saltos de minuto; em todas, a ultima vela anterior abre em `07:30Z`, a entrada causal abre em `07:31Z` e o horizonte de 24h esta completo. Os CSVs consolidados tem 44.160 linhas por simbolo. O arquivo `audit.json` registra o metodo, cobertura, hashes, resultados e a fronteira `research_only`.

O comparador usa a excursao absoluta maxima para percentis formais. Por isso percentil alto descreve movimento, nao direcao nem retorno executavel:

| horizonte | excursao evento bps | mediana controles bps | p75 controles bps | p90 controles bps | percentil | excesso absoluto evento bps | mediana excesso absoluto controles bps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5m | 56,9260 | 28,9114 | 51,6796 | 63,8051 | 0,8667 | 2,1715 | 12,2930 |
| 15m | 80,6452 | 62,1291 | 82,7301 | 121,8097 | 0,7000 | 59,9082 | 24,4574 |
| 1h | 151,8027 | 102,3618 | 146,3415 | 216,4901 | 0,8000 | 104,3522 | 46,9248 |
| 4h | 227,7040 | 191,0755 | 289,5553 | 451,4049 | 0,6667 | 163,8114 | 60,9396 |
| 24h | 455,4080 | 573,5322 | 804,8780 | 982,4199 | 0,4333 | 227,9392 | 142,0871 |

A excursao do evento supera o p75 somente em 5m e 1h, nunca supera o p90 ou todos os controles e fica abaixo da mediana de controles em 24h. As cinco comparacoes tem 30 controles, mas somente um evento real, portanto terminam em `thin_event_sample` e `needs_more_data`. Os vieses retrospectivos mudam entre horizontes e nao constituem sinal long/short.

Esses controles excluem os anuncios WLFI conhecidos da coorte retida, mas nao garantem ausencia de toda noticia externa sobre WLFI, do mercado, macroeconomica ou da exchange em cada instante. O proximo passo metodologico e ampliar mapeamentos explicitos para mercados comprovadamente pre-existentes e definir agregacao de coorte entre ativos; o agrupamento atual por simbolo continuara com uma observacao por mercado. `btengine`, paper/live e qualquer promocao permanecem bloqueados.

### Expansao auditavel: BIO, WLFI e ZEC

A busca no corpus retido encontrou dois mapeamentos adicionais fortes: `BIOUSDC=BIOUSDT` e `ZECUSDC=ZECUSDT`. `DATAIPUSDC=DATAIPUSDT` foi rejeitado porque os dois contratos foram anunciados na mesma publicacao, e casos baseados apenas em renomeacao de ticker nao foram aceitos como prova de mercado continuo. A rodada consolidada esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_expansion_20260715/` e preserva as tres associacoes, incluindo `WLFIUSDC=WLFIUSDT`.

Cada mercado-alvo tem 31 velas locais de um minuto anteriores a `published_at`; as seis ultimas velas pre-publicacao tambem foram verificadas. As janelas de BIO e ZEC, assim como a janela WLFI auditada anteriormente, tem 1.472 velas por ativo e por trecho BTC. O benchmark consolidado tem 4.416 timestamps unicos, sem duplicatas. O comando produziu 15 linhas, tres eventos por cinco horizontes, sem bloqueio por mercado indisponivel, candle ausente, publicacao ausente ou janela incompleta. Uma reproducao em `%TEMP%` gerou o mesmo SHA-256 `AE1483A33CDA762D9D263F25E8EBE5178204923C1DAC75353FABDCE85DD4D80C` byte a byte.

| anuncio -> mercado | `published_at` | retorno 24h | excesso 24h vs BTC |
|---|---:|---:|---:|
| `BIOUSDC -> BIOUSDT` | `2025-08-25T06:00:05.357Z` | -1.505,24 bps | -1.310,42 bps |
| `WLFIUSDC -> WLFIUSDT` | `2025-09-08T07:30:25.660Z` | +384,25 bps | +227,94 bps |
| `ZECUSDC -> ZECUSDT` | `2025-11-19T07:30:07.227Z` | +1.363,16 bps | +1.280,01 bps |

O `audit.json` registra os anuncios Binance, cobertura e hashes dos candles, resultado e fronteiras de pesquisa. Como proveniencia de projeto, tambem fixa os HEADs verificados de `bio-xyz/tokenLists`, `bio-xyz/vesting-contracts` e `zcash/zcash`; o blob oficial de tokens BIO confirma o ativo Ethereum `0xcb1592591996765Ec0eFc1f92599A19767ee5ffA`. Esses repositorios identificam os projetos, mas nao substituem Binance como prova do horario do anuncio ou da disponibilidade do mercado. Nenhum repositorio Git oficial confiavel de WLFI foi estabelecido, portanto resultados de busca GitHub nao foram promovidos a fonte oficial.

A direcao em 24h e heterogenea: duas observacoes positivas e uma negativa. Tres eventos continuam sendo uma amostra fina e nao justificam sinal long/short nem agregacao oportunista. O gate seguinte e construir controles sem evento pareados por dia da semana, horario UTC e deslocamento intraminuto para BIO e ZEC, usando os mesmos horizontes e BTC. Somente depois deve ser predefinido e documentado o metodo de agregacao entre ativos, antes de calcular qualquer estatistica combinada. `btengine`, paper/live e promocao continuam bloqueados.

### Controles pareados para BIO e ZEC

O gate foi fechado em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_controls_bio_zec_20260715/`. Para cada ativo foram criados 30 controles semanais a partir de sete dias depois do evento real. BIO preserva segunda-feira em `06:00:05.357Z`, de `2025-09-01` a `2026-03-23`; ZEC preserva quarta-feira em `07:30:07.227Z`, de `2025-11-26` a `2026-06-17`. Assim, dia da semana, horario UTC e deslocamento intraminuto sao identicos aos respectivos anuncios.

Foram coletadas 120 janelas esparsas USD-M Futures, 60 por ativo incluindo `BTCUSDT`. Todas tem 1.472 velas de um minuto, sem lacunas, duplicatas ou metadados divergentes. A ultima vela anterior a cada ancora e a do minuto-base, a primeira causal e a do minuto seguinte e o horizonte de 24h esta completo. Os quatro consolidadores (`BIOUSDT`, BTC para BIO, `ZECUSDT` e BTC para ZEC) tem 44.160 timestamps unicos cada. Os baselines e comparacoes foram reproduzidos em `%TEMP%` com CSVs byte a byte identicos aos canonicos.

| ativo | horizonte | excursao evento bps | mediana controles bps | p75 controles bps | p90 controles bps | percentil | excesso absoluto evento bps | mediana excesso absoluto controles bps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BIO | 5m | 75,1562 | 27,6583 | 45,9982 | 78,3290 | 0,8667 | 20,9917 | 11,7383 |
| BIO | 15m | 111,8899 | 51,3256 | 74,5827 | 140,5229 | 0,8667 | 103,5751 | 30,4351 |
| BIO | 1h | 427,7149 | 105,0569 | 175,3077 | 275,1678 | 0,9333 | 56,7513 | 48,6412 |
| BIO | 4h | 427,7149 | 278,9274 | 344,5190 | 509,7745 | 0,7667 | 3,4909 | 112,2553 |
| BIO | 24h | 1.986,1510 | 643,9833 | 1.000,0000 | 1.197,7395 | 0,9667 | 1.310,4162 | 331,6854 |
| ZEC | 5m | 73,3661 | 30,4080 | 43,1748 | 74,8520 | 0,8667 | 10,9192 | 18,0241 |
| ZEC | 15m | 129,9051 | 44,1333 | 75,9692 | 101,4462 | 0,9333 | 17,0810 | 25,0417 |
| ZEC | 1h | 180,0498 | 95,2406 | 137,7461 | 173,3595 | 0,9333 | 2,5330 | 43,6753 |
| ZEC | 4h | 540,3177 | 249,4431 | 355,5324 | 403,9605 | 0,9333 | 311,8248 | 107,4126 |
| ZEC | 24h | 1.887,4941 | 870,3889 | 1.106,7807 | 1.422,0121 | 1,0000 | 1.280,0056 | 371,1609 |

BIO supera o p90 de excursao em 1h e 24h, mas nunca supera todos os controles e alterna o vies descritivo entre horizontes. ZEC supera o p90 em 15m, 1h, 4h e 24h e supera todos os controles somente em 24h; o vies observado e positivo nos cinco horizontes. Em ambos os casos existe apenas um evento real por mercado. Por isso as dez comparacoes terminam em `thin_event_sample` e `needs_more_data`, mesmo com 30 controles por horizonte.

O `audit.json` raiz registra metodo, cobertura, hashes, reproducao e limitacoes. A comparacao formal usa excursao absoluta maxima; direcao e excesso contra BTC continuam descritivos. Nenhuma estatistica combinada BIO/WLFI/ZEC foi calculada. O proximo gate e predefinir e documentar a agregacao entre ativos antes de usar os tres eventos em conjunto, mantendo separacao por horizonte, um voto por evento e sinal separado de magnitude. `btengine`, paper/live e promocao permanecem bloqueados.

### Contrato de agregacao predefinido

O gate metodologico seguinte foi fechado sem calcular resultados combinados. O contrato legivel esta em `docs/publication_cohort_aggregation_contract.md` e a representacao estruturada canonica em `config/publication_cohort_aggregation_contract.json`. A coorte v1 fica congelada nos tres `event_id`, cinco horizontes separados e 30 controles locais por evento e horizonte. Cada evento tem exatamente um voto de mesmo peso; nao ha peso por liquidez, capitalizacao, volume ou magnitude.

A excepcionalidade de movimento usa somente `event_percentile_vs_controls`, derivado da excursao absoluta contra controles do proprio ativo. A agregacao permitida por horizonte e limitada a mediana, minimo, maximo e contagens acima de p90 ou iguais a 1. Direcao e apurada separadamente pelo sinal de `excess_return_bps` contra `BTCUSDT`, sem peso pela magnitude. Media de bps entre ativos, retorno de carteira, score composto, mistura de horizontes e escolha posterior do melhor horizonte foram proibidos.

Como os resultados individuais ja eram conhecidos antes da escrita, o contrato classifica a proxima rodada como exploratoria predefinida, nao confirmatoria. Com tres eventos, toda saida deve permanecer `thin_event_sample`, `needs_more_data` e `research_only`, mesmo sob unanimidade. Os hashes dos seis insumos foram congelados; divergencia de hash, cardinalidade ou cobertura deve bloquear o calculo. O proximo incremento e implementar essa agregacao como uma transformacao deterministica com CSV, JSON, Markdown, auditoria e reproducao byte a byte, ainda sem `btengine`.

### Agregacao deterministica da coorte v1

O comando `build-publication-cohort-aggregation` implementa o contrato em `src/tbot_cripto_news/cohort_aggregation.py`. A rodada canonica esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_aggregation_bio_wlfi_zec_20260715/` e contem `aggregation.csv`, `aggregation.json`, `aggregation.md` e `audit.json`. Antes do calculo, o comando validou os seis SHA-256 congelados, os tres `event_id`, os cinco horizontes por evento, os mapeamentos de mercado, a excursao entre os arquivos de evento e comparacao, os dois audits de cobertura e exatamente 30 controles por evento e horizonte.

| horizonte | mediana percentil | minimo | maximo | eventos >= p90 | eventos = 1 | long | short | maioria |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 5m | 0,8667 | 0,8667 | 0,8667 | 0/3 | 0/3 | 2 | 1 | long |
| 15m | 0,8667 | 0,7000 | 0,9333 | 1/3 | 0/3 | 2 | 1 | long |
| 1h | 0,9333 | 0,8000 | 0,9333 | 2/3 | 0/3 | 1 | 2 | short |
| 4h | 0,7667 | 0,6667 | 0,9333 | 1/3 | 0/3 | 1 | 2 | short |
| 24h | 0,9667 | 0,4333 | 1,0000 | 2/3 | 1/3 | 2 | 1 | long |

Os tres eventos tem maioria direcional de apenas `2/3` e ela muda de long em 5m/15m para short em 1h/4h e volta a long em 24h. O percentil alto de 24h tambem e heterogeneo: o minimo da coorte e `0,4333`, enquanto apenas ZEC chega a `1,0`. Portanto a agregacao nao estabelece consistencia long/short nem repetibilidade suficiente.

Uma segunda execucao em `%TEMP%` reproduziu os quatro arquivos byte a byte. Os SHA-256 canonicos sao `6470DC9586845548026E91BF729BED8BB5C00C4A18707B20FFFBE91780FEAF9C` para CSV, `3E3D41E7A2E07E4F096EF6338E9E5271A1F1C63EFDD85DA49B23FD8FE4C47E23` para JSON, `8D83DBCAE5BA9DC99A174BB005878C41446E7E40593EB73B3CF734C34852183B` para Markdown e `8D01DB6AA9EF5D346FBD1B3003C7BC4316BC5899D178BA8D9A414684790930D7` para auditoria. Todos os horizontes permanecem `thin_event_sample/needs_more_data`; `btengine`, paper/live e promocao seguem bloqueados. O proximo gate e ampliar a coorte com novos eventos reais independentes que satisfacam o mesmo requisito de mercado pre-existente e controles completos, em vez de otimizar estatisticas sobre os tres eventos atuais.

### Agregacao deterministica da coorte v2

O quarto evento elegivel foi congelado em contrato separado, sem alterar o v1: `config/publication_cohort_aggregation_contract_v2.json` e `docs/publication_cohort_aggregation_contract_v2.md`. A coorte v2 e BIO, WLFI, ZEC e PENGU, com cinco horizontes separados, um voto de peso igual por `event_id`, 30 controles completos por ativo/horizonte e `BTCUSDT` como benchmark. O agregador passou a aceitar multiplos CSVs de medicao identificados por papeis `*_event_measurements`; ele rejeita qualquer chave `event_id`/horizonte duplicada, ausente ou excedente em vez de concatenar insumos sem contrato.

A rodada canonica esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_aggregation_bio_wlfi_zec_pengu_v2_20260715/`. Ela validou nove hashes de entrada, quatro `event_id`, 20 chaves evento/horizonte, quatro comparadores, tres audits de controles, mapeamentos de mercado, excursao consistente entre medicao e comparador e exatamente 30 controles por evento/horizonte. O `audit.json` confirma `validation_status=pass`, `event_count=4`, `event_detail_rows=20`, `research_only=true`, `real_trading=false`, `paper_trading=false`, `promotion_claim=false` e `btengine_executed=false`.

| horizonte | mediana percentil | minimo | maximo | eventos >= p90 | eventos = 1 | long | short | maioria |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 5m | 0,8667 | 0,6667 | 0,8667 | 0/4 | 0/4 | 2 | 2 | mixed |
| 15m | 0,9000 | 0,7000 | 1,0000 | 2/4 | 1/4 | 2 | 2 | mixed |
| 1h | 0,9167 | 0,8000 | 0,9333 | 3/4 | 0/4 | 1 | 3 | short |
| 4h | 0,8500 | 0,6667 | 0,9333 | 2/4 | 0/4 | 1 | 3 | short |
| 24h | 0,9667 | 0,4333 | 1,0000 | 3/4 | 1/4 | 2 | 2 | mixed |

As maiorias short em 1h e 4h sao descritivas, nao um sinal: as demais janelas ficaram empatadas e os percentis continuam heterogeneos, em especial 24h com minimo `0,4333`. Uma segunda execucao em `%TEMP%` reproduziu CSV, JSON, Markdown e auditoria byte a byte. Os hashes canonicos finais sao `981A9B2E1F5AB19943E635EF348C1F527CBC27AE5A563FE17D4E6C5CE92296A7` para CSV, `60C07D0C09863F0304C6BEDD83B51C628150826D83EC6F990124E51DBCB3B2D7` para JSON, `EE63AE6472ABA8B485F1EEAAF9A3F36854FC6ED7F6699F1CF8E5F42FABA4C228` para Markdown e `C90427F1BE156EDBA1B678D38C64727D64F3E33A5AED63A633F77B82A69A7167` para auditoria. A amostra de quatro eventos ainda e `thin_event_sample/needs_more_data`; o proximo gate e obter pelo menos seis novos eventos reais independentes, elegiveis sob um contrato futuro definido antes de observar seus resultados.

### Busca de quarto evento: checkpoint CMS 190

O primeiro lote posterior ao contrato v1 adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 185 para 190 artigos, com 190 `event_id` e 190 article codes distintos. O filtro reteve 74 listagens cripto e rejeitou 116 artigos: 67 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e quatro `event_type_not_selected`.

Dos cinco artigos novos, quatro foram rejeitados como anuncios operacionais. Apenas `XPLUSDT`, publicado em `2025-08-22T08:30:03.071Z`, foi mantido como listagem cripto. Ele nao possui no corpus retido outro contrato XPL com cotacao diferente e anuncio independente. Portanto nao atende ao requisito `EVENT_SYMBOL=TARGET_MARKET`, nao justifica coleta de candles ou 30 controles e nao permite criar o contrato v2.

O resultado negativo esta preservado em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_190_20260715/audit.json`, com os cinco article codes, classificacoes, hashes dos insumos e a fronteira `research_only`. A coorte continua BIO/WLFI/ZEC e o contrato v1 permanece inalterado. O proximo incremento e repetir a busca em outro lote CMS pequeno; somente um novo evento com mercado equivalente pre-existente, vela anterior a `published_at` e 30 controles completos pode abrir a versao v2.

### Busca de quarto evento: checkpoint CMS 195

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 190 para 195 artigos, com 195 `event_id` e 195 article codes distintos. O filtro reteve 78 listagens cripto e rejeitou 117 artigos: 67 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e cinco `event_type_not_selected`.

Quatro artigos foram retidos: `CUDISUSDT`, `USELESSUSDT`, `AIOUSDT`/`XNYUSDT` e `YALAUSDT`/`CARVUSDT`. O artigo de `ALLUSDT` foi rejeitado porque e um indice composto da Binance, fora do recorte de listagens cripto. Para cada um dos seis contratos cripto novos, a busca em todo o corpus retido encontrou somente o proprio anuncio: nao ha anuncio independente de contrato equivalente com outra cotacao. `LINK` no texto de YALA/CARV e somente contexto, nao um contrato listado. Assim, nenhum ativo satisfaz o requisito `EVENT_SYMBOL=TARGET_MARKET`.

O resultado negativo esta preservado em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_195_20260715/audit.json`. O filtro foi reproduzido em `%TEMP%`: JSONL e CSV foram byte a byte identicos, enquanto o Markdown diferiu apenas pelos caminhos de saida. Nenhum candle, controle ou execucao de `btengine` foi iniciado. A coorte v1 continua BIO/WLFI/ZEC, com `eligible_new_events=0`, `contract_v2_allowed=false` e fronteira `research_only`; o proximo incremento permanece outro lote CMS pequeno, seguido da mesma prova de mercado pre-existente antes de qualquer coleta de mercado.

### Busca de quarto evento: checkpoint CMS 200

O lote seguinte acrescentou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 195 para 200 artigos, com 200 `event_id` e 200 `metadata.binance_article_code` distintos. O filtro reteve 79 listagens cripto e rejeitou 121 artigos: 70 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e seis `event_type_not_selected`.

Tres artigos eram atualizacoes de collateral, alavancagem e margem, portanto foram rejeitados como operacionais. A suspensao de `MINAUSDT` tambem foi rejeitada por estar fora do recorte de listagem. O unico anuncio novo retido foi `ZRCUSDT` e `ESPORTSUSDT`, publicado em `2025-07-29T07:46:40.881Z`, com horarios operacionais distintos de `09:45Z` e `10:00Z` no mesmo artigo.

`ZRC` e `ESPORTS` aparecem somente nesse `event_id` no corpus retido. Assim, nao existe anuncio independente de contrato equivalente com outra cotacao, nem prova documental de que um mercado-alvo ja negociava antes de `published_at`. Os dois contratos USDT do mesmo artigo nao satisfazem independencia, pelo mesmo motivo que `DATAIPUSDC=DATAIPUSDT` permanece rejeitado. Nenhum candle, controle, contrato v2 ou execucao de `btengine` foi iniciado.

O checkpoint esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_200_20260715/audit.json`, com cardinalidade, classificacoes, hashes e fronteira `research_only`. A coorte v1 continua BIO/WLFI/ZEC com `eligible_new_events=0` e `contract_v2_allowed=false`. O proximo incremento e reproduzir mecanicamente o filtro deste checkpoint e, em seguida, avancar outro lote CMS pequeno; somente um novo anuncio que prove mercado equivalente pre-existente, vela anterior a `published_at` e capacidade de 30 controles completos pode abrir a coorte v2.

### Busca do quarto evento: checkpoint CMS 205

O lote seguinte levou o corpus de 200 para 205 artigos unicos, sem erro de lista ou detalhe. O filtro reteve 84 listagens cripto. Entre os cinco novos artigos, `PENGUUSDC` foi elegivel porque um anuncio oficial independente lancou `PENGUUSDT` em `2024-12-17`, antes da publicacao de `PENGUUSDC` em `2025-07-23T06:00:02.225Z`. Os demais contratos novos nao apresentaram mercado USD-M equivalente pre-existente e independente.

O checkpoint e sua evidencia oficial estao em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_205_20260715/`. Depois da prova de candle anterior e dos 30 controles completos, PENGU entrou na coorte v2 separada, descrita acima, sem alterar a coorte v1.

### Busca do quinto evento: checkpoint CMS 210

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 205 para 210 artigos, com 210 `event_id` e 210 article codes distintos. O filtro reteve 85 listagens cripto e rejeitou 125 artigos: 74 `not_direct_listing_announcement`, 37 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e seis `event_type_not_selected`.

Quatro artigos novos eram atualizacoes operacionais de collateral, alavancagem ou margem. O unico anuncio retido foi `MUSDT`, de MemeCore, publicado em `2025-07-07T07:30:13.952Z` e lancado as `09:30Z`. O proprio anuncio informa que M ja estava no Binance Alpha, mas o contrato congelado exige um mercado Binance USD-M independente e pre-existente. O `exchangeInfo` oficial encontra somente `MUSDT`, com onboarding exatamente as `09:30Z`; o arquivo historico publico nao possui prefixo `MUSDC`, e o corpus CMS nao contem `MUSDC`. Portanto, Alpha nao substitui o mercado-alvo USD-M exigido e `MUSDT` e inelegivel para a coorte de publicacao.

O site oficial `https://memecore.com/` liga diretamente `https://github.com/memecore-foundation/Go-MemeCore`, aceito como Git oficial para procedencia; esse vinculo nao foi usado como evidencia de mercado. A auditoria completa esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_210_20260715/audit.json`. A reproducao em `%TEMP%` confirmou JSONL e CSV byte a byte e Markdown identico salvo pelos caminhos de saida. `eligible_new_events=0`: nenhum candle ou controle foi coletado, `btengine` nao foi executado e a coorte v2 BIO/WLFI/ZEC/PENGU permaneceu inalterada.

### Busca do quinto evento: checkpoint CMS 215

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 210 para 215 artigos, com 215 `event_id` e 215 article codes distintos. O filtro reteve 87 listagens cripto e rejeitou 128 artigos: 75 `not_direct_listing_announcement`, 39 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e seis `event_type_not_selected`.

Dois artigos novos eram TradFi e um tratava de contratos trimestrais BTC/ETH. Os anuncios cripto mantidos foram `BULLAUSDT`/`IDOLUSDT`, publicado em `2025-07-04T07:11:27.864Z`, e `OLUSDT`, publicado em `2025-06-25T09:30:41.537Z`. Embora os anuncios informem disponibilidade anterior no Binance Alpha, o gate congelado exige mercado Binance USD-M independente. O `exchangeInfo` oficial encontra somente os tres contratos USDT, com onboarding exatamente nos horarios de lancamento; o arquivo publico comeca no mesmo mes e nao contem `BULLAUSDC`, `IDOLUSDC` ou `OLUSDC`. A busca no corpus por igualdade exata em `metadata.symbols` encontra cada USDT somente no proprio evento e nenhuma contraparte USDC.

Os sites oficiais de BULLA, MEET48 e Open Loot nao expuseram link direto para Git. `meet48/IDOL` e `bigtimestudios/openloot-erc20-token` foram preservados apenas como candidatos plausiveis de procedencia, sem status oficial; nenhum Git foi usado como evidencia de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_215_20260716/audit.json`. A reproducao em `%TEMP%` confirmou JSONL e CSV byte a byte e Markdown identico salvo pelos caminhos de saida. `eligible_new_events=0`: nenhum candle ou controle foi coletado, `btengine` nao foi executado e a coorte v2 BIO/WLFI/ZEC/PENGU permaneceu inalterada.

### Busca do quinto evento: checkpoint CMS 220

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 215 para 220 artigos, com 220 `event_id` e 220 article codes distintos. O filtro reteve 88 listagens cripto e rejeitou 132 artigos: 77 `not_direct_listing_announcement`, 41 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e seis `event_type_not_selected`.

Dois artigos novos eram TradFi e dois eram atualizacoes operacionais de collateral, alavancagem ou margem. O unico anuncio cripto mantido foi `NEWTUSDT`, de Newton Protocol, publicado em `2025-06-19T11:01:36.672Z` e lancado como contrato pre-market as `14:30Z`. O gate congelado exige outro mercado Binance USD-M independente e anterior a publicacao. O `exchangeInfo` oficial encontra somente `NEWTUSDT`, com onboarding exatamente as `14:30Z`; o arquivo historico publico comeca em `2025-06` e nao contem `NEWTUSDC`; a igualdade exata em `metadata.symbols` encontra `NEWTUSDT` somente no proprio evento e nenhuma contraparte USDC. Portanto, `NEWTUSDT` e inelegivel para a coorte ancorada em publicacao.

O site oficial `https://newton.xyz` nao expos link Git direto. A organizacao `newt-foundation` aponta para esse site e `newt-foundation/newton-token` descreve explicitamente NEWT, com commit anterior ao evento, mas foi preservado apenas como candidato plausivel de procedencia; Git nao foi usado como evidencia de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_220_20260721/audit.json`. A reproducao em `%TEMP%` confirmou JSONL e CSV byte a byte e Markdown identico salvo pelos caminhos de saida. `eligible_new_events=0`: nenhum candle ou controle foi coletado, `btengine` nao foi executado e a coorte v2 BIO/WLFI/ZEC/PENGU permaneceu inalterada.

### Busca do quinto evento: checkpoint CMS 225

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 220 para 225 artigos, com 225 `event_id` e 225 article codes distintos. O filtro reteve 90 listagens cripto e rejeitou 135 artigos: 78 `not_direct_listing_announcement`, 43 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e seis `event_type_not_selected`.

TradFi e uma atualizacao operacional foram rejeitados. `MYXUSDT`/`FUSDT` nao tinham mercado USD-M equivalente pre-existente. O anuncio conjunto `AAVEUSDC`/`UNIUSDC`, publicado em `2025-06-16T06:45:08.887Z`, tinha dois mercados USDT independentes anteriores: `AAVEUSDT` e `UNIUSDT`, ambos desde 2020. Como os dois compartilham o mesmo `event_id`, a regra congelada de um voto por evento selecionou `AAVEUSDC=AAVEUSDT` por ordem lexical e excluiu `UNIUSDC=UNIUSDT` como alternativa correlacionada.

O preflight de cobertura verificou 62/62 janelas completas para `AAVEUSDT` e `BTCUSDT`, incluindo vela totalmente fechada antes de `published_at`; nenhum preco foi persistido e nenhum retorno, excursao ou controle foi calculado. O site oficial da Aave liga diretamente `https://github.com/aave`, usado somente como procedencia. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_225_20260728/audit.json`. Inventario pos-v2: 1/6 eventos independentes; faltam 5 antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 230

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 225 para 230 artigos, com 230 `event_id` e 230 article codes distintos. O filtro reteve 92 listagens cripto e rejeitou 138 artigos: 81 `not_direct_listing_announcement`, 43 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e seis `event_type_not_selected`.

Tres artigos novos eram atualizacoes operacionais. Os anuncios cripto mantidos foram `TAIKOUSDT`/`SQDUSDT`, publicado em `2025-06-11T10:15:20.919Z`, e `LAUSDT`, publicado em `2025-06-05T06:06:29.514Z`. O `exchangeInfo` oficial, o arquivo historico USD-M e a igualdade exata em `metadata.symbols` mostraram somente os contratos USDT lancados apos os respectivos `published_at`, sem `TAIKOUSDC`, `SQDUSDC` ou `LAUSDC`. Assim, nenhum novo evento passou no gate de mercado equivalente independente.

Os sites oficiais vinculam `taikoxyz`, `subsquid`/`subsquid-labs` e `Lagrange-Labs` no GitHub; esses vinculos foram preservados somente como procedencia, nao como evidencia de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_230_20260728/audit.json`. `eligible_new_events=0`: nenhum candle, retorno ou controle foi consultado. O inventario pos-v2 permaneceu 1/6 e a coorte v2 ficou inalterada.

### Busca do quinto evento: checkpoint CMS 235

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 230 para 235 artigos, com 235 `event_id` e 235 article codes distintos. O filtro reteve 95 listagens cripto e rejeitou 140 artigos: 81 `not_direct_listing_announcement`, 44 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e sete `event_type_not_selected`.

Um artigo novo era TradFi (`PYPLUSDT`, `GSUSDT`, `SMHUSDT`) e outro era delisting/ajuste de `LUNA`, fora do recorte. Os anuncios cripto mantidos foram `1000000BOBUSDT`, `PUFFERUSDT`/`PORT3USDT` e `HYPEUSDT`. O `exchangeInfo` oficial, verificacoes HEAD do arquivo publico USD-M e busca de igualdade exata no corpus mostraram somente os contratos lancados nos proprios eventos. `BOBUSDT` existe apenas meses depois, em novembro de 2025, e nao serve como mercado anterior para `1000000BOBUSDT`; tambem nao foram encontrados `1000000BOBUSDC`, `BOBUSDC`, `PUFFERUSDC`, `PORT3USDC` ou `HYPEUSDC`.

O site da Puffer liga diretamente `https://github.com/PufferFinance`; Port3 e Hyper Foundation nao expuseram Git direto nos HTMLs consultados, e BOB ficou apenas com evidencia Binance/Binance Alpha. Git continua sendo procedencia, nao gate de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_235_20260729/audit.json`. `eligible_new_events=0`: nenhum candle, retorno, controle ou `btengine` foi executado. O inventario pos-v2 permanece 1/6, a coorte v2 fica inalterada e faltam 5 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 240

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 235 para 240 artigos, com 240 `event_id` e 240 article codes distintos. O filtro reteve 98 listagens cripto e rejeitou 142 artigos: 83 `not_direct_listing_announcement`, 44 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e sete `event_type_not_selected`.

Duas atualizacoes operacionais de collateral, alavancagem ou funding foram rejeitadas. Os anuncios cripto mantidos foram `MERLUSDT`, `SOONUSDT` e `BUSDT`. O `exchangeInfo` oficial mostra somente esses tres contratos para as bases exatas MERL, SOON e B, todos com onboarding no proprio `event_time` e depois de `published_at`. Verificacoes HEAD no arquivo historico USD-M encontram o primeiro mes apenas em `2025-05`, e a igualdade exata no corpus encontra cada USDT somente no proprio evento, sem `MERLUSDC`, `SOONUSDC` ou `BUSDC`. Nenhum deles satisfaz o gate de mercado equivalente independente e pre-existente.

O site da Merlin liga seus docs, que ligam diretamente `https://github.com/MerlinLayer2/merlin-docs`; o site da SOON liga diretamente `https://github.com/soonlabs`. O site da BUILDon exibe o contrato exato do anuncio, mas nao expos Git direto. Esses vinculos servem somente para procedencia. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_240_20260729/audit.json`. `eligible_new_events=0`: nenhum candle, retorno, controle ou `btengine` foi executado. O inventario pos-v2 permanece 1/6, a coorte v2 fica inalterada e faltam 5 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 245

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 240 para 245 artigos, com 245 `event_id` e 245 article codes distintos. O filtro reteve 102 listagens cripto e rejeitou 143 artigos: 84 `not_direct_listing_announcement`, 44 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e sete `event_type_not_selected`.

Uma atualizacao de margem de `MEMEFIUSDT` foi rejeitada. Os anuncios cripto mantidos foram `AGTUSDT`, `CVCUSDT`, `ZKJUSDT`/`SKYAIUSDT` e `B2USDT`/`MILKUSDT`. O `exchangeInfo` oficial encontra somente esses contratos USDT para as seis bases exatas, todos com onboarding no horario de lancamento e depois de `published_at`; a igualdade exata no corpus encontra cada USDT somente no proprio evento e nenhuma contraparte USDC. Os arquivos mensais comecam no mes do evento para AGT, ZKJ, SKYAI, B2 e MILK.

`CVCUSDT` exigiu verificacao adicional porque o arquivo publico conserva um ciclo anterior ate `2025-05-15T23:59Z`. No dia do anuncio, tanto o ZIP diario quanto a API oficial comecam somente em `2025-05-16T08:30Z`, depois da publicacao as `06:36:15.939Z`; nao existe candle entre a publicacao e o lancamento. O ciclo historico do mesmo ticker nao e mercado equivalente independente e nao satisfaz o gate de vela pre-publicacao.

Os sites oficiais ligam `civicteam`, `PolyhedraZK` e `b2network` no GitHub. `blockdao1/SkyAI` e `milkyway-labs/milkyway` foram preservados apenas como Gits plausiveis porque apontam para os dominios dos projetos, mas nao houve vinculo direto verificavel do site; AGT ficou sem Git confirmado. Git continua sendo procedencia, nao evidencia de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_245_20260729/audit.json`. `eligible_new_events=0`: nenhum candle foi persistido e nenhum retorno, excursao, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 1/6, a coorte v2 fica inalterada e faltam 5 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 250

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 245 para 250 artigos, com 250 `event_id` e 250 article codes distintos. O filtro reteve 107 listagens cripto e rejeitou 143 artigos: 84 `not_direct_listing_announcement`, 44 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e sete `event_type_not_selected`.

Os cinco anuncios novos foram mantidos: `ASRUSDT`/`ALPINEUSDT`, `SXTUSDT`, `AIOTUSDT`/`DOLOUSDT`/`HAEDALUSDT`, `PUNDIXUSDT`/`CTKUSDT` e `JSTUSDT`. O `exchangeInfo` oficial encontra somente esses nove mercados USDT para as bases exatas, todos iniciados nos horarios anunciados e depois de `published_at`; nao ha contraparte USDC nem outro mercado atual equivalente. Os arquivos mensais confirmam o inicio no mes do lancamento para todos, exceto `CTKUSDT`.

`CTKUSDT` exigiu preflight adicional porque o arquivo publico conserva um ciclo anterior ate `2025-04-29T23:59Z`. No dia do novo anuncio, tanto o ZIP diario quanto a API oficial comecam somente em `2025-04-30T10:15Z`, depois da publicacao as `08:30:31.246Z`; nao existe candle pre-publicacao no ciclo anunciado. O ciclo anterior do mesmo ticker nao e um mercado equivalente independente e nao satisfaz o gate.

O site oficial da Space and Time liga diretamente `https://github.com/spaceandtimefdn/sxt-node-op-contracts`. `dolomite-exchange/dolomite-margin-modules` ficou apenas como Git plausivel de DOLO porque seu homepage aponta para `dolomite.io`, mas o site nao expos link direto; os demais projetos ficaram sem Git oficial verificavel nesta busca. Git continua sendo procedencia, nao evidencia de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_250_20260729/audit.json`. `eligible_new_events=0`: nenhum preco foi persistido e nenhum retorno, excursao, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 1/6, a coorte v2 fica inalterada e faltam 5 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 255

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 250 para 255 artigos, com 255 `event_id` e 255 article codes distintos. O filtro reteve 111 listagens cripto e rejeitou 144 artigos: 85 `not_direct_listing_announcement`, 44 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e sete `event_type_not_selected`.

Uma atualizacao de frequencia de funding foi rejeitada como operacional. Os anuncios cripto mantidos foram `MEMEFIUSDT`/`FISUSDT`, `DEEPUSDT`, `BANKUSDT` e `AERGOUSDT`. O `exchangeInfo` oficial mostra MEMEFI, FIS, DEEP e BANK somente nos contratos USDT iniciados nos proprios horarios anunciados; AERGO ja nao consta na API atual. Os arquivos mensais comecam em abril de 2025 para MEMEFI, FIS, DEEP e BANK, sem contrapartes USDC, enquanto AERGO preserva um ciclo anterior.

`AERGOUSDT` exigiu preflight adicional: o arquivo diario anterior termina em `2025-04-15T23:59Z`, mas o arquivo de 16/04 comeca somente em `2025-04-16T11:00Z`, exatamente no `event_time` e depois da publicacao as `07:47:38.622Z`. Nao ha vela pre-publicacao no ciclo anunciado. A API atual responde `Invalid symbol` porque o contrato foi removido do `exchangeInfo`; o arquivo historico oficial preserva a fronteira de ciclos. O mesmo ticker relancado nao e mercado equivalente independente.

Os sites oficiais ligam diretamente `https://github.com/stafiprotocol`, `https://github.com/MystenLabs/deepbookv3` e `https://github.com/aergoio`. `Lorenzo-Protocol/lorenzo` ficou como Git plausivel porque seu homepage coincide com `lorenzo-protocol.xyz`, mas o site nao expos link direto; MemeFi ficou sem Git oficial verificavel. Git continua sendo procedencia, nao evidencia de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_255_20260729/audit.json`. `eligible_new_events=0`: nenhum preco foi persistido e nenhum retorno, excursao, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 1/6, a coorte v2 fica inalterada e faltam 5 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 260

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 255 para 260 artigos, com 260 `event_id` e 260 article codes distintos. O filtro reteve 113 listagens cripto e rejeitou 147 artigos: 88 `not_direct_listing_announcement`, 44 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e sete `event_type_not_selected`.

Tres artigos operacionais foram rejeitados: uma atualizacao de collateral e margem, uma retomada de frequencia de funding e a conversao de `PUMPUSDT` pre-market para contrato padrao. As duas listagens mantidas foram `INITUSDT`, publicada em `2025-04-16T03:16:03.448Z` para inicio as `06:30Z`, e `XCNUSDT`, publicada em `2025-04-11T13:15:13.517Z` para inicio as `15:30Z`.

O `exchangeInfo` oficial confirma que ambos os contratos foram onboarded exatamente nos respectivos `event_time`, depois de `published_at`, e nao encontra outra cotacao USD-M para as bases INIT e XCN. Os arquivos mensais anteriores ao lancamento retornam 404; somente os arquivos USDT de abril existem. A igualdade exata no corpus encontra `INITUSDT` e `XCNUSDT` uma vez cada, nos proprios anuncios, e nao encontra `INITUSDC` nem `XCNUSDC`. Assim, nenhum dos dois eventos possui mercado equivalente independente pre-existente e nao houve motivo para abrir preflight de candles.

O site oficial da Onyx liga diretamente `https://github.com/Onyx-Protocol`. Para Initia, `https://github.com/initia-labs` aponta de volta para `initia.xyz`, mas o site nao expos link Git direto, portanto ficou como procedencia plausivel. As consultas GitHub foram feitas sem proxy e Git continua sem valor probatorio para timing de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_260_20260730/audit.json`. `eligible_new_events=0`: nenhum preco foi persistido e nenhum retorno, excursao, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 1/6, a coorte v2 fica inalterada e faltam 5 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 265

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 260 para 265 artigos, com 265 `event_id` e 265 article codes distintos. O filtro reteve 117 listagens cripto e rejeitou 148 artigos: 88 `not_direct_listing_announcement`, 45 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e sete `event_type_not_selected`.

Quatro listagens cripto foram mantidas: `PROMPTUSDT`, `FORTHUSDT`, `BABYUSDT` pre-market e `ATHUSDT`. O artigo conjunto de `FUNUSDT` e `MLNUSDT` foi rejeitado pelo filtro como `tradfi_or_stock_underlying`, portanto nao entrou no gate de coorte. O `exchangeInfo` oficial confirma que PROMPT, FORTH, BABY e ATH foram onboarded exatamente nos respectivos `event_time`, sempre depois de `published_at`; tambem confirma FUN e MLN iniciados nos proprios horarios do artigo rejeitado.

Os arquivos mensais da Binance Vision existem apenas para os contratos USDT no mes do lancamento ou depois; as contrapartes `PROMPTUSDC`, `FORTHUSDC`, `BABYUSDC`, `ATHUSDC`, `FUNUSDC` e `MLNUSDC` retornaram 404 nos meses checados e nao aparecem no `exchangeInfo`. A igualdade exata no corpus encontra `PROMPTUSDT`, `FORTHUSDT`, `BABYUSDT` e `ATHUSDT` somente nos proprios anuncios, sem contraparte independente. Assim, nenhum evento novo possui mercado USD-M equivalente pre-existente antes da publicacao e nenhum preflight de candles foi aberto.

Como procedencia, os sites oficiais ligam `fragmentsorg` para Ampleforth/FORTH e `babylonlabs-io` para Babylon/BABY. `enzymefinance` ficou plausivel por homepage coincidente com Enzyme/MLN, enquanto Wayfinder/PROMPT, Aethir/ATH e FUN nao tiveram Git oficial confirmado nesta busca; a busca GitHub terminou com rate limit nao autenticado depois das checagens diretas. Git continua sendo procedencia, nao evidencia de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_265_20260730/audit.json`. `eligible_new_events=0`: nenhum preco foi persistido e nenhum retorno, excursao, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 1/6, a coorte v2 fica inalterada e faltam 5 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 270

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 265 para 270 artigos, com 270 `event_id` e 270 article codes distintos. O filtro reteve 121 listagens cripto e rejeitou 149 artigos: 89 `not_direct_listing_announcement`, 45 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e sete `event_type_not_selected`. Quatro artigos foram mantidos, cobrindo `WALUSDT`, `PAXGUSDT`, `JELLYJELLYUSDT`/`MAVIAUSDT` e `BRUSDT`/`PLUMEUSDT`; o artigo de contratos trimestrais foi rejeitado por nao ser uma listagem direta spot ou perpetual.

O `exchangeInfo` oficial coloca todos os seis contratos mantidos depois dos respectivos `published_at`, e nao encontra as contrapartes USDC. Os arquivos anteriores tambem nao existem, com uma excecao que exigiu preflight: `MAVIAUSDT` tem um ciclo antigo continuo ate `2025-03-25T23:59Z`, seguido por um intervalo de 1.021 minutos; o ciclo atual comeca somente em `2025-03-26T17:00Z`, depois da publicacao as `15:16Z`. Pelo contrato congelado, o ciclo antigo do proprio simbolo nao e mercado equivalente independente e o ciclo atual nao possui vela fechada pre-publicacao. A igualdade exata no corpus encontra cada USDT somente no proprio anuncio e nenhum USDC, portanto nenhum candle ou preco foi persistido.

Como procedencia, o site de Walrus liga diretamente `MystenLabs/walrus`; a cadeia entre Mavia, Skrice e `SkriceStudios/mavia-token` tambem foi verificada. `paxosglobal/paxos-gold-contract`, `Bedrock-Technology` e `plumenetwork/contracts` ficaram como Gits plausiveis por repositorio ou homepage de projeto, sem link Git direto nos sites oficiais; Jelly-My-Jelly ficou sem Git oficial verificavel. As consultas GitHub foram feitas sem proxy e Git continua sem valor probatorio para timing de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_270_20260730/audit.json`. `eligible_new_events=0`: nenhum retorno, excursao, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 1/6, a coorte v2 fica inalterada e faltam 5 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 275

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 270 para 275 artigos, com 275 `event_id` e 275 article codes distintos. O filtro reteve 123 listagens cripto e rejeitou 152 artigos: 92 `not_direct_listing_announcement`, 45 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e sete `event_type_not_selected`.

Tres artigos novos foram rejeitados como fora do recorte direto de listagem. Dois anuncios cripto foram mantidos: `BMTUSDT`/`MUBARAKUSDT`, publicados em `2025-03-17T11:31:00.548Z`, e `VICUSDT`, publicado em `2025-03-12T14:59:27.497Z`. O `exchangeInfo` oficial mostra `BMTUSDT`, `MUBARAKUSDT` e `VICUSDT` iniciados exatamente nos respectivos `event_time`, depois de `published_at`; nao ha `BMTUSDC`, `MUBARAKUSDC` ou `VICUSDC`, nem outro mercado USD-M atual para as bases exatas. Os arquivos mensais da Binance Vision retornam 404 em fevereiro de 2025 e 200 em marco de 2025 para os tres USDT, consistente com inicio no mes do proprio lancamento, nao com mercado independente anterior.

Como procedencia, a busca GitHub sem proxy encontrou `BuildOnViction/victionchain` e `BuildOnViction/vic-geth` com homepage `viction.xyz`, mas a verificacao direta do site oficial ficou inconclusiva por erro local de cliente HTTP/TLS. As buscas diretas por Bubblemaps/BMT e Mubarak nao retornaram repositorios oficiais. Git continua sendo procedencia, nao evidencia de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_275_20260730/audit.json`. `eligible_new_events=0`: nenhum preco foi persistido e nenhum retorno, excursao, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 1/6, a coorte v2 fica inalterada e faltam 5 eventos independentes antes de congelar um contrato futuro. A repeticao de checkpoints negativos fortalece o criterio pragmatico de pivotar a fonte principal caso os proximos lotes continuem sem eventos independentes.

### Busca do quinto evento: checkpoint CMS 280

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 275 para 280 artigos, com 280 `event_id` e 280 article codes distintos. O filtro corrigido reteve 124 listagens cripto e rejeitou 156 artigos: 95 `not_direct_listing_announcement`, 45 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e oito `event_type_not_selected`.

O resultado importante foi um falso negativo real no filtro: o artigo `79460a05e2194d44bf05d083563f4cf4` usava titulo generico de "Multiple Perpetual Contracts" e colocava os simbolos apenas na secao de lancamento. Antes da correcao, o gate exigia par no titulo e rejeitava o artigo. A regra agora extrai simbolos da secao de lancamento antes de "More details" para titulos futures de multiplos contratos, preservando a rejeicao de simbolos soltos em notas operacionais. O teste de regressao cobre esse formato em `tests/test_binance_filter.py`.

O artigo recuperado publicou `KAITOUSDC`, `IPUSDC`, `TRUMPUSDC`, `ADAUSDC`, `PNUTUSDC` e `HBARUSDC` em um unico `event_id`. O `exchangeInfo` oficial mostra que os respectivos USDT equivalentes ja existiam antes da publicacao para todas as bases, enquanto os USDC foram lancados pelo proprio artigo depois da publicacao. Para manter um voto por evento independente antes de observar resultado, a regra congelada selecionou apenas `ADAUSDC=ADAUSDT` por ordem lexical e excluiu `HBARUSDC=HBARUSDT`, `IPUSDC=IPUSDT`, `KAITOUSDC=KAITOUSDT`, `PNUTUSDC=PNUTUSDT` e `TRUMPUSDC=TRUMPUSDT` como alternativas correlacionadas.

O preflight de cobertura, ainda sem persistir precos, verificou `62/62` janelas completas para `ADAUSDT` e `BTCUSDT`, com 1.472 linhas por parte, passos de um minuto e vela totalmente fechada antes da publicacao em `2025-02-28T07:59:00Z` a `08:00:00Z`. Como procedencia, o site oficial da Cardano liga `cardano-foundation/cardano-org`; Git continua sendo procedencia, nao timing nem evidencia de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_280_20260730/audit.json`. `eligible_new_events=1`: o inventario pos-v2 sobe para 2/6 (`AAVEUSDC=AAVEUSDT` e `ADAUSDC=ADAUSDT`), sem retorno, excursao, controle, `btengine`, paper/live ou promocao.

### Busca do quinto evento: checkpoint CMS 285

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 280 para 285 artigos, com 285 `event_id` e 285 article codes distintos. O filtro reteve 129 listagens cripto e rejeitou 156 artigos, mantendo os mesmos totais de rejeicao do checkpoint anterior: 95 `not_direct_listing_announcement`, 45 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e oito `event_type_not_selected`. Os cinco artigos novos foram mantidos pelo filtro: `GPSUSDT`/`SHELLUSDT`, `IPUSDT`, `B3USDT`, `VVVUSDT` e `VINEUSDT`/`PIPPINUSDT`.

Nenhum dos cinco eventos passou pelo gate de mercado USD-M equivalente pre-existente. O `exchangeInfo` oficial mostra `GPSUSDT`, `SHELLUSDT`, `IPUSDT`, `B3USDT`, `VVVUSDT`, `VINEUSDT` e `PIPPINUSDT` iniciados exatamente nos horarios anunciados, sempre depois de `published_at`. As contrapartes `GPSUSDC`, `SHELLUSDC`, `B3USDC`, `VVVUSDC`, `VINEUSDC` e `PIPPINUSDC` nao aparecem no `exchangeInfo` nem nos arquivos mensais checados; `IPUSDC` existe apenas a partir de `2025-03-05T10:15:00Z`, depois da publicacao de `IPUSDT`.

A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_285_20260730/audit.json`. `eligible_new_events=0`: nenhum candle foi persistido e nenhum retorno, excursao, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 2/6, a coorte v2 fica inalterada e faltam 4 eventos independentes antes de congelar um contrato futuro. A recomendacao pragmatica atual e continuar esta fonte somente ate formar seis eventos pos-v2 independentes sem observar resultado; se a taxa de achados voltar a travar nos proximos checkpoints, pivotar a proxima linha para upgrades oficiais, releases e eventos GitHub filtrados.

### Busca do quinto evento: checkpoint CMS 290

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 285 para 290 artigos, com 290 `event_id` e 290 article codes distintos. O filtro reteve 132 listagens cripto e rejeitou 158 artigos: 97 `not_direct_listing_announcement`, 45 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e oito `event_type_not_selected`.

Tres artigos novos foram mantidos: `VTHOUSDT`, `OGUSDT` e `MELANIAUSDT`. Dois artigos foram rejeitados como atualizacao operacional/copy trading sem listagem direta. O `exchangeInfo` oficial e os arquivos mensais da Binance Vision mostram que os tres contratos USDT iniciaram nos proprios horarios anunciados, depois de `published_at`; `VTHOUSDC`, `OGUSDC` e `MELANIAUSDC` estavam ausentes. A igualdade exata no corpus tambem encontrou cada USDT somente no proprio anuncio.

Como procedencia, `VTHO` teve backlink verificado para `https://github.com/vechain`; `OG` ficou apenas como ecossistema Chiliz, nao repositorio especifico do ativo; `MELANIA` ficou sem Git oficial verificado. Git continua sendo procedencia, nao evidencia de timing de mercado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_290_20260730/audit.json`. `eligible_new_events=0`: nenhum preco, retorno, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 2/6 e faltam 4 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 295

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 290 para 295 artigos, com 295 `event_id` e 295 article codes distintos. O filtro reteve 136 listagens cripto e rejeitou 159 artigos: 98 `not_direct_listing_announcement`, 45 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e oito `event_type_not_selected`.

Quatro artigos novos foram mantidos: `TRUMPUSDT`, `ARCUSDT`/`AVAAIUSDT`, `PROMUSDT` e `SONICUSDT`; um artigo de copy trading foi rejeitado. O gate de mercado independente reprovou todos: os contratos USDT iniciaram no horario anunciado, `TRUMPUSDC` so apareceu em evento posterior, e as demais contrapartes USDC nao apareceram no `exchangeInfo` nem nos arquivos mensais. `FTMUSDT` existia antes de `SONICUSDT`, mas foi rejeitado como ciclo/ticker anterior, nao como mercado equivalente independente sob o contrato congelado.

Como procedencia, `PROM` e `SONIC` tiveram backlinks de dominio para GitHub; `ARC` ficou como framework subjacente e `AVAAI`/`TRUMP` sem Git oficial verificado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_295_20260730/audit.json`. `eligible_new_events=0`: nenhum preco, retorno, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 2/6 e faltam 4 eventos independentes antes de congelar um contrato futuro.

### Busca do quinto evento: checkpoint CMS 300

O lote seguinte adicionou cinco detalhes CMS sem erro de lista ou detalhe. O corpus passou de 295 para 300 artigos, com 300 `event_id` e 300 article codes distintos. O filtro reteve 137 listagens cripto e rejeitou 163 artigos: 102 `not_direct_listing_announcement`, 45 `tradfi_or_stock_underlying`, oito `commodity_or_macro_underlying` e oito `event_type_not_selected`.

Apenas um artigo novo foi mantido, com `COOKIEUSDT`, `ALCHUSDT` e `SWARMSUSDT`; quatro artigos operacionais de collateral, funding, leverage e margin tiers foram rejeitados. O `exchangeInfo` oficial e os arquivos mensais confirmam que os tres USDT iniciaram depois de `published_at`, nos horarios anunciados, e que `COOKIEUSDC`, `ALCHUSDC` e `SWARMSUSDC` estavam ausentes. Assim, nenhum evento novo possui mercado USD-M equivalente pre-existente.

Como procedencia, `SWARMS` teve backlink para `https://github.com/The-Swarm-Corporation`; `COOKIE` e `ALCH` ficaram sem Git oficial verificado. A auditoria esta em `runs/binance_announcements_cms_backfill_20260709/publication_cohort_candidate_search_300_20260730/audit.json`. `eligible_new_events=0`: nenhum preco, retorno, controle ou `btengine` foi calculado. O inventario pos-v2 permanece 2/6, a coorte v2 fica inalterada e faltam 4 eventos independentes antes de congelar um contrato futuro.

### Ranking direcional de statuspages oficiais

A rodada local `runs/statuspage_candidate_leaderboard_20260730/` consolida as statuspages oficiais ja coletadas para `SOLUSDT`, `FLOWUSDT`, `ICPUSDT` e `IMXUSDT`. O ranking compara a excursao absoluta maxima contra controles locais sem evento e adiciona uma leitura direcional por retorno excedente contra `BTCUSDT`. A fronteira permanece `research_only`: o arquivo registra `btengine_run=false`, `real_trading=false` e `promotion_claim=false`.

O melhor resultado com amostra suficiente continua sendo `SOLUSDT` em incidentes oficiais de Solana no horizonte de 1h. O agregado tem 25 eventos, 720 controles, mediana de excursao maxima de `169.6097` bps, percentil `0.7847` contra controles e direcao `mixed`. O subtipo `network_incident_minor` tem 19 eventos, mediana de retorno excedente de `32.3070` bps, fracao positiva de `0.6316`, percentil `0.7778` e vies `long`, mas ainda abaixo do p90 dos controles.

Os sinais aparentemente mais fortes de short em `SOLUSDT/network_incident_major` e `SOLUSDT/network_incident_critical` sao finos demais: 2 e 4 eventos, respectivamente. `FLOWUSDT`, `ICPUSDT` e `IMXUSDT` nao sustentaram vantagem agregada contra controles com amostra suficiente. A decisao pratica e nao abrir matriz ampla no `btengine` por statuspage agora; se insistir em SOL, o proximo passo deve ser ampliar incidentes/fontes oficiais ou rodar somente uma matriz exploratoria pequena e explicitamente nao-promocional.

### Auditoria de tese economica 2026-07-31

A rodada `runs/thesis_audit_20260731/` transforma a recomendacao pratica em gate reproduzivel. O comando `python -m tbot_cripto_news.cli build-thesis-audit` le os principais candidatos locais, aplica split temporal cronologico 70/30, escolhe direcao apenas no treino, testa holdout com custos conservadores de 10 e 20 bps e preserva a fronteira `research_only`, com `real_trading=false`, `paper_trading=false` e `promotion_claim=false`.

#### Fechamento das amostras oficiais

A API oficial da Solana Statuspage possui 30 incidentes entre 2022-01-06 e 2024-02-06. Depois dos filtros congelados de mainnet e severidade `minor|major|critical`, restam exatamente 25 incidentes; todos os 25 IDs ja estavam em `data/raw/solana_statuspage_incidents_v2_20260730.jsonl`. O historico oficial dessa fonte esta esgotado no estado atual: nao ha incidente independente faltante para elevar `network_incident_minor` de 19 para o minimo de 20.

Para Ethereum, a primeira vela `ETHUSDT` da Binance e `2017-08-17T04:00:00Z`. Byzantium era o unico upgrade mainnet elegivel omitido depois desse inicio. A ativacao foi confirmada no bloco `4.370.000`, em `2017-10-16T05:22:11Z`, hash `0xb1fcff633029ee18ab6482b58ff8b6e95dd7c82a954c852157152a7a6d32785e`, com anuncio oficial da Ethereum Foundation e implementacao no repositorio oficial `ethereum/execution-specs`. Forks anteriores sao inelegiveis por antecederem o mercado `ETHUSDT` da Binance.

A rodada final `runs/ethereum_mainnet_upgrades_byzantium_20260731/` cobre `12/12` upgrades, usa 498 controles validos entre 528 gerados e produz o seguinte resultado:

| horizonte | eventos | controles | percentil contra controles | veredito |
| ---: | ---: | ---: | ---: | --- |
| 1h | 12 | 498 | 0.8133 | `continue_research` mecanico, ainda abaixo do p90 |
| 4h | 12 | 498 | 0.5663 | `deprioritize` |
| 24h | 12 | 498 | 0.5904 | `deprioritize` |

Em 1h, Byzantium elevou o percentil anterior de `0.7692` para `0.8133`. A direcao escolhida somente no treino continua `long`; o holdout tem quatro eventos, mediana bruta de `43.8285` bps, fracao positiva de `0.75` e medianas liquidas de `33.8285` e `23.8285` bps depois de 10 e 20 bps de custo. Esses numeros sao promissores, mas insuficientes: faltam oito eventos para `min_events=20`, dois no holdout para `min_holdout_events=6` e o efeito continua abaixo de `min_percentile=0.9`. Como o historico elegivel esta esgotado, nao existe ampliacao retrospectiva honesta dentro desse contrato.

#### Decisao final da tese atual

O gate final registra `tradable_thesis=0`, `continue_research=0` e `blocked_or_pivot=4`, hash `995c502675e87d7c92f9344bd62c6aed48b216ba49e9160c74e4564c0bb8b51d`. Os candidatos oficiais de Solana e Ethereum foram reclassificados como `blocked_or_pivot` porque suas amostras historicas estao esgotadas sem atingir os limiares congelados. `sol_github_commit_1h` permanece bloqueado por duplicidade material de SHA/horario e fracao positiva insuficiente no holdout; `sol_statuspage_all_1h` permanece bloqueado por holdout negativo e retorno liquido negativo depois de custos.

Conclusao sincera: o projeto funciona como pipeline de pesquisa, mas a tese atual de sinal direcional de curto prazo por noticias/updates nao demonstrou vantagem suficiente e nao justifica mais trabalho no `btengine`, paper trading ou trading real. A linha atual deve ser encerrada como nao validada. Uma retomada so e justificavel com uma familia de eventos materialmente mais ampla, timestamp publico independente e contrato de selecao congelado antes de observar retornos; Git de projetos continua util para procedencia e descoberta, nao como gatilho direcional bruto.

## Referencias

- Binance Spot API market data: https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints
- Binance USD-M futures klines: https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Kline-Candlestick-Data
- CoinGecko trading/backtesting API guide: https://docs.coingecko.com/docs/trading
- CoinMarketCap OHLCV historical API: https://coinmarketcap.com/api/documentation/pro-api-reference/cryptocurrency
