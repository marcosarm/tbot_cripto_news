# tbot_cripto_news

Projeto para coletar, normalizar e validar sinais de noticias/eventos de criptoativos, com o objetivo de gerar operacoes long/short inicialmente na Binance.

O fluxo correto e:

1. Coletar noticias e eventos com fonte rastreavel.
2. Normalizar tudo em um contrato unico de evento.
3. Construir uma base historica auditavel.
4. Rotular a reacao de mercado usando dados historicos e `btengine`.
5. Treinar e validar modelos sem vazamento temporal.
6. Promover apenas sinais validados para paper/live trading.

## Fontes alvo

- X/Twitter: contas oficiais de projetos, fundadores, exchanges, protocolos, seguranca e ecossistemas.
- Sites oficiais: blogs, RSS, changelogs, docs, status pages e comunicados.
- Exchanges: listagens, delistagens, futures listings, launchpool, earn/staking, manutencoes e restricoes.
- Cronogramas: upgrades, forks, token unlocks, votacoes, snapshots, airdrops e releases.
- Repositorios: GitHub releases, tags, security advisories e merges relevantes.
- Market data externo: precos, volume, open interest, funding, liquidacoes e order book quando disponivel.

## Contrato minimo

Todo item coletado deve virar um `NewsEvent` canonico com:

- identificador estavel;
- horario observado pelo coletor;
- horario declarado do evento, quando existir;
- fonte, URL e autor;
- ativos afetados;
- texto bruto preservado;
- tags e direcao esperada apenas como hipotese;
- hash do payload bruto para auditoria;
- chave de deduplicacao.

Sinais operacionais devem sempre apontar para eventos canonicos e para manifestos de backtest/validacao. Noticia bruta, dado diagnosticado ou evidencia sem `btengine` nao deve virar ordem real.

## Estrutura inicial

```text
docs/
  architecture.md
  news_sensitivity_discovery.md
  research_audit_status.md
  roadmap.md
src/tbot_cripto_news/
  cli.py
  datasets.py
  discovery.py
  events.py
  feeds.py
  github_sources.py
  labels.py
  market_data.py
  market_labels.py
  sources.py
  storage.py
tests/
```

## Primeiros comandos

```powershell
python -m pip install -e .
python -m pytest
python -m tbot_cripto_news.cli collect-rss --sources config/sources.json --output data/raw/news_events.jsonl
python -m tbot_cripto_news.cli collect-github --sources config/sources.json --output data/raw/news_events.jsonl --limit-per-source 10
python -m tbot_cripto_news.cli collect-github --sources config/sources.json --source-id go_ethereum_github_commits --source-id solana_agave_github --output data/raw/github_eth_sol_events_20260707.jsonl --github-since 2026-05-01T00:00:00Z --github-until 2026-07-07T00:00:00Z --per-event-limit 80 --max-pages 1
python -m tbot_cripto_news.cli collect-github --sources config/sources.json --source-id solana_agave_github --source-id solana_simd_github --source-id firedancer_github --source-id jito_solana_github --output data/raw/github_sol_expanded_events_20260707.jsonl --github-since 2026-05-01T00:00:00Z --github-until 2026-07-07T00:00:00Z --per-event-limit 80 --max-pages 1
python -m tbot_cripto_news.cli collect-binance-announcements --sources config/sources.json --cms-list --page-size 50 --max-pages 2 --output data/raw/binance_announcements_events.jsonl
python -m tbot_cripto_news.cli collect-binance-announcements --sources config/sources.json --cms-list --page-size 20 --max-pages 5 --title-event-type binance_futures_listing --max-detail-candidates 10 --skip-existing-output-codes --request-delay-s 3 --detail-retries 1 --skip-list-errors --skip-detail-errors --output runs/binance_announcements_cms_backfill_20260709/futures_candidate_announcements.jsonl
python -m tbot_cripto_news.cli collect-binance-announcements --article-url https://www.binance.com/en/support/announcement/detail/62a6eb8ae962461abea07b371ee51b9d --output data/raw/binance_xrpusdc_zero_fee_events.jsonl
python -m tbot_cripto_news.cli filter-binance-announcements --input runs/binance_announcements_cms_latest/listings.jsonl --events-output runs/binance_announcements_cms_latest/filtered_listings.jsonl --audit-output runs/binance_announcements_cms_latest/listing_filter_audit.csv --report-output runs/binance_announcements_cms_latest/listing_filter_report.md --event-type binance_listing --quote-asset USDT --quote-asset USDC
python -m tbot_cripto_news.cli collect-schedules --sources config/sources.json --output data/raw/news_events.jsonl
python -m tbot_cripto_news.cli filter-schedule-events --input runs/schedule_actionability_20260709/schedule_events.jsonl --events-output runs/schedule_actionability_20260709/filtered_schedule_events.jsonl --audit-output runs/schedule_actionability_20260709/schedule_filter_audit.csv --report-output runs/schedule_actionability_20260709/schedule_filter_report.md --quote-asset USDT
python -m tbot_cripto_news.cli collect-schedules --sources config/sources.json --source-id ethereum_mainnet_upgrades_static --output runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_events.jsonl
python -m tbot_cripto_news.cli filter-schedule-events --input runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_events.jsonl --events-output runs/ethereum_mainnet_upgrades_actionability_20260709/filtered_schedule_events.jsonl --audit-output runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_filter_audit.csv --report-output runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_filter_report.md --quote-asset USDT
python -m tbot_cripto_news.cli build-manifest --input data/raw/news_events.jsonl
python -m tbot_cripto_news.cli build-labels --input data/raw/news_events.jsonl --candles data/market/xrpusdc_1m.csv --symbol XRPUSDC --horizon-s 300 --horizon-s 900
python -m tbot_cripto_news.cli collect-binance-klines --symbol SOLUSDT --market spot --interval 1m --start 2026-01-01T00:00:00Z --end 2026-01-08T00:00:00Z --output data/market/binance/SOLUSDT_1m.csv
python -m tbot_cripto_news.cli audit-event-candle-coverage --input runs/binance_announcements_cms_latest/filtered_listings.jsonl --candles-dir data/market/binance --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --output runs/binance_announcements_cms_latest/filtered_listing_candle_coverage.csv --report-output runs/binance_announcements_cms_latest/filtered_listing_candle_coverage.md
python -m tbot_cripto_news.cli build-news-sensitivity --input data/raw/news_events.jsonl --candles-dir data/market/binance --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --report-output data/processed/discovery/news_sensitivity_report.md
python -m tbot_cripto_news.cli build-publication-cohort-sensitivity --input runs/binance_announcements_cms_backfill_20260709/filtered_futures_listings.jsonl --target-market WLFIUSDC=WLFIUSDT --candle WLFIUSDT=runs/binance_announcements_cms_backfill_20260709/publication_cohort_20260714/candles/WLFIUSDT_1m.csv --exchange binance_usdm_futures --benchmark-symbol BTCUSDT --benchmark-candles runs/binance_announcements_cms_backfill_20260709/publication_cohort_20260714/candles/BTCUSDT_1m.csv --event-symbol WLFIUSDC --horizon-s 300 --horizon-s 900 --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --output runs/binance_announcements_cms_backfill_20260709/publication_cohort_20260714/publication_cohort_sensitivity.csv
python -m tbot_cripto_news.cli compare-news-sensitivity-baseline --event-rows runs/github_eth_sol_sensitivity_20260707/news_sensitivity_events.csv --baseline-rows runs/github_eth_sol_baseline_20260707/baseline_sensitivity_events.csv --symbol ETHUSDT --symbol SOLUSDT --event-type github_commit --event-type github_release --horizon-s 3600 --horizon-s 14400 --horizon-s 86400 --output runs/github_eth_sol_baseline_20260707/news_sensitivity_baseline_comparison.csv --report-output runs/github_eth_sol_baseline_20260707/news_sensitivity_baseline_comparison.md
python -m tbot_cripto_news.cli filter-github-impact --input data/raw/github_eth_sol_events_20260707.jsonl --score-output runs/github_sol_impact_filter_20260707/github_impact_scores.csv --events-output runs/github_sol_impact_filter_20260707/filtered_events.jsonl --report-output runs/github_sol_impact_filter_20260707/github_impact_report.md --asset SOL --symbol SOLUSDT --event-type github_commit --event-type github_release --min-impact-score 3
python -m tbot_cripto_news.cli filter-events --input runs/github_sol_expanded_impact_filter_20260707/filtered_events.jsonl --output runs/github_sol_source_split_20260707/solana_agave_github/filtered_events.jsonl --source-id solana_agave_github --asset SOL --symbol SOLUSDT --event-type github_commit --event-type github_release
python -m tbot_cripto_news.cli build-dataset --input data/raw/news_events.jsonl --labels data/processed/labels/market_reactions.jsonl --output data/processed/datasets/research_dataset.csv
python -m tbot_cripto_news.cli split-dataset --input data/processed/datasets/research_dataset.csv --output-dir data/processed/datasets/splits
python -m tbot_cripto_news.cli build-btengine-backtests --input data/raw/news_events.jsonl --exchange binance_spot --limit 1
python -m tbot_cripto_news.cli build-btengine-backtests --input data/raw/news_events.jsonl --exchange binance_spot --direction-override short --limit 1
python -m tbot_cripto_news.cli summarize-btengine-runs --runs-dir runs/btengine_news_entry_exit
python -m tbot_cripto_news.cli build-baseline-events --output data/raw/baseline_events.jsonl --baseline-id xrpusdc_same_day --asset XRP --symbol XRPUSDC --event-time 2025-08-12T01:00:00Z
python -m tbot_cripto_news.cli build-baseline-events --output data/raw/baseline_pre_announcement_events.jsonl --baseline-id xrpusdc_pre_announcement --asset XRP --symbol XRPUSDC --start 2025-07-29T00:00:00Z --end 2025-08-04T07:00:00Z --every-s 3600 --hour 0 --hour 1 --hour 2 --hour 3 --hour 4 --hour 5 --hour 6 --hour 7
python -m tbot_cripto_news.cli compare-btengine-baseline --event-summary runs/event_matrix/summary.json --baseline-summary runs/baseline_matrix/summary.json --symbol XRPUSDC --hold-s 900 --output runs/baseline_matrix/comparison_900s.json
python -m tbot_cripto_news.cli compare-directions-baseline --comparison runs/long/comparison_900s.json --comparison runs/short/comparison_900s.json --output runs/directions/summary.json --report-output runs/directions/report.md
python -m tbot_cripto_news.cli run-poc
python -m tbot_cripto_news.cli build-research-audit
python -m tbot_cripto_news.cli build-artifact-index
```

O comando `collect-rss` coleta apenas fontes habilitadas com coletor `rss`, `atom` ou `rss_atom`.
O comando `collect-github` coleta releases, tags e commits via API oficial do GitHub para repositorios oficiais cadastrados em `config/sources.json`. Ele grava `github_owner`, `github_repo`, `github_event_type`, `github_ref`/`github_sha`, `github_api_url` e `symbols` nos metadados para separar release, tag e commit no ranking. Use `--github-since`/`--github-until`, `--per-event-limit` e `--max-pages` para rodadas historicas controladas; commits usam a janela diretamente na API e releases sao filtradas pelo horario publicado retornado. Use `--github-token` ou as variaveis `GITHUB_TOKEN`/`GH_TOKEN` quando precisar de limite de API maior; sem `--fail-fast`, falhas por fonte ficam em `source_errors` e nao derrubam a coleta inteira.
O comando `collect-binance-announcements` coleta posts recentes da visualizacao publica do canal oficial de anuncios da Binance no Telegram por padrao, aceita `--article-code`/`--article-url` para backfill historico pontual pela API publica de CMS da Binance, e aceita `--cms-list --page-size N --max-pages N` para paginar a lista publica de artigos e buscar os detalhes canonicos de cada comunicado. Para backfill maior, use `--title-event-type binance_futures_listing` ou outro tipo de evento para pre-filtrar pelos titulos da lista CMS antes de buscar detalhes, limite a fase cara com `--max-detail-candidates`, e combine `--skip-existing-output-codes`, `--exclude-article-code` ou `--exclude-article-code-file` para fazer novos lotes pularem artigos ja processados antes de consumir o limite de candidatos. Use tambem `--request-delay-s`, `--detail-retries`, `--skip-list-errors` e `--skip-detail-errors` para registrar rate limits sem perder os detalhes que forem baixados com sucesso. O JSON de saida reporta `exclude_article_code_count`, `cms_excluded_candidate_count`, `cms_detail_candidate_count`, `cms_detail_attempt_count` e erros de lista/detalhe para separar amostra vazia, lote repetido e bloqueio por API. Eventos da Binance recebem `metadata.event_type` normalizado, como `binance_listing`, `binance_futures_listing`, `binance_delisting`, `binance_launchpool` ou `binance_zero_fee_promotion`, para serem separados por tipo antes do ranking.
O comando `filter-binance-announcements` aplica uma triagem deterministica sobre anuncios Binance CMS de listagem/futures. Ele rejeita bStocks/TradFi/stock trading, anuncios de margem, simbolos operacionais/stablecoin e `event_time` retrospectivo, grava `metadata.symbols` com pares cripto USDT/USDC utilizaveis e gera JSONL filtrado, CSV de auditoria e relatorio Markdown. A saida filtrada ainda e apenas fila de pesquisa.
O comando `collect-schedules` coleta cronogramas oficiais em formato `icalendar` ou itens `static_schedule` auditaveis registrados no `config/sources.json`.
O comando `filter-schedule-events` aplica uma auditoria de acionabilidade antes de qualquer download de candles ou teste no `btengine`: mantem apenas eventos de calendario/governanca/seguranca com `event_time` UTC, precisao permitida (`minute`, `hour` ou `day`) e simbolo Binance derivavel; roadmap sem horario acionavel, precisao desconhecida e eventos sem ativo viram rejeicoes auditaveis em CSV/Markdown.
O comando `build-manifest` gera um manifesto JSON com hash SHA256 e um relatorio Markdown de cobertura por fonte, ativo e periodo.
O comando `build-labels` gera `MarketReactionLabel` em JSONL a partir de eventos canonicos e candles OHLCV em CSV/JSONL, usando o primeiro candle aberto depois do `event_time` como entrada para evitar vazamento intrabar.
O comando `collect-binance-klines` baixa candles OHLCV publicos da Binance em CSV compativel com os labels de pesquisa.
O comando `audit-event-candle-coverage` verifica, antes do ranking, se cada evento tem simbolo, candle de entrada e janelas completas para os horizontes pedidos. Ele tambem bloqueia `event_time` retrospectivo quando o horario operacional declarado fica antes da publicacao observada, pois isso criaria lookahead.
O comando `build-news-sensitivity` ranqueia ativos/tipos de evento por movimento pos-noticia antes de selecionar candidatos para `btengine`; a metodologia esta em `docs/news_sensitivity_discovery.md`.
O comando `build-publication-cohort-sensitivity` mede uma coorte desde `published_at`, nunca desde a estreia do contrato. Cada `--target-market EVENT_SYMBOL=TARGET_MARKET` e explicito e so produz linha quando o mercado-alvo tem candle anterior a publicacao; a saida preserva `reaction_anchor=published_at`, `event_symbol`, `target_market` e retorno excedente contra BTC quando fornecido. Ele ainda e `research_only`: nao infere disponibilidade de mercado, nao cria controles e nao aprova paper/live ou `btengine`.
O comando `compare-news-sensitivity-baseline` compara esse ranking contra linhas de controle sem evento para evitar escolher um ativo apenas porque ele ja estava volatil na janela historica. Ele gera uma triagem `research_only` com `strong_discovery_candidate`, `continue_research`, `deprioritize` ou `needs_more_data`; nenhum desses estados aprova paper/live.
O comando `filter-github-impact` pontua eventos GitHub por texto, tipo de evento, caminhos de codigo e metadados para separar releases/commits tecnicamente relevantes de ruido como docs, CI, testes e dependency bumps. A saida filtrada e apenas uma fila de pesquisa para nova sensibilidade contra controles.
O comando `filter-events` cria subconjuntos JSONL canonicos e reproduziveis por `source_id`, ativo, simbolo ou tipo de evento. Use para separar familias de repositorio e tipos oficiais de anuncio, por exemplo `binance_listing` ou `binance_futures_listing`, antes de repetir `build-news-sensitivity` e `compare-news-sensitivity-baseline`.
O comando `build-dataset` junta eventos canonicos e labels em uma tabela CSV/JSONL de pesquisa, com uma linha por evento e horizonte para treino/validacao temporal.
O comando `split-dataset` separa o dataset em `train`, `validation` e `test` por ordem temporal de evento, mantendo todos os horizontes do mesmo `event_id` no mesmo split.
O comando `build-btengine-backtests` cria planos de backtest `entry_exit` para eventos com `event_time`. Por padrao ele nao executa o motor; para rodar o `btengine`, use `--execute`. Use `--direction-override long|short` para testar explicitamente uma direcao sem alterar o evento original. Quando o evento traz `metadata.symbol`, por exemplo `XRPUSDC`, o adaptador usa esse par antes do `quote_asset` padrao; isso evita descartar baselines USDC por cair no default `USDT`.
O comando `summarize-btengine-runs` consolida manifests/fills gerados pelo `btengine` em `summary.json` e `report.md`, mantendo bloqueios de pesquisa formal quando a matriz ainda for diagnostica.
O comando `build-baseline-events` cria horarios-controle sinteticos e auditaveis para testar se um resultado pos-noticia supera horarios sem noticia. Use `--hour` para manter apenas horas UTC especificas em grades maiores.
O comando `compare-btengine-baseline` compara um run de evento contra a distribuicao desses controles para evitar conclusoes baseadas em um unico movimento.
O comando `compare-directions-baseline` consolida comparacoes long/short contra baseline para um mesmo simbolo/horizonte.
O comando `run-poc` executa um POC controlado em `XRPUSDC`, uma cripto menor com dados locais de trades/orderbook, para validar o processo noticia -> plano -> `btengine` -> fills/relatorio.
O comando `build-research-audit` ranqueia comparacoes locais `btengine` contra baselines em `runs/` e gera uma fila de triagem em `runs/research_audit/`. Ele separa candidatos fracos, near-misses e bloqueios formais, mas nao promove sinal nem aprova paper/live.
O comando `build-artifact-index` cria um inventario JSON/Markdown dos artefatos locais em `data/` e `runs/`, incluindo hashes, totais, manifests do `btengine` e campos de bloqueio de pesquisa. Ele nao promove sinal nem altera a fronteira `research_only`.

## Estado documentado

A decisao versionada mais recente esta em `docs/thesis_decision_20260731.md`.

Resumo atual:

- a tese direcional de curto prazo por noticias, updates, statuspages, listagens e GitHub foi encerrada como nao validada;
- a auditoria final esta em `runs/thesis_audit_20260731/thesis_audit.json`, hash `995c502675e87d7c92f9344bd62c6aed48b216ba49e9160c74e4564c0bb8b51d`;
- resultado final: `tradable_thesis=0`, `continue_research=0`, `blocked_or_pivot=4`;
- nenhum candidato esta aprovado para `btengine` amplo, paper trading, live trading ou promocao operacional;
- uma retomada exige nova hipotese pre-registrada antes de observar retornos, com familia de eventos maior, timestamp publico independente, deduplicacao e criterios congelados;
- o template para essa retomada esta em `docs/hypothesis_preregistration_template.md` e `config/hypothesis_preregistration_template.json`.

O snapshot antigo da auditoria de pesquisa esta em `docs/research_audit_status.md` e deve ser lido como historico, nao como recomendacao operacional atual.

Snapshot de descoberta GitHub em 2026-07-07:

- coleta historica controlada de `go_ethereum_github_commits` e `solana_agave_github`;
- entrada `data/raw/github_eth_sol_events_20260707.jsonl`, SHA256 `73fc72b4719f2ee4a21879944042ab47e92fd596c47a669e7141d9e14464da73`;
- 173 eventos entre `2026-05-08T19:56:47+00:00` e `2026-07-06T20:17:31+00:00`, sendo 160 commits e 13 releases;
- ranking em `runs/github_eth_sol_sensitivity_20260707/` com candles Binance spot 1m de `ETHUSDT`, `SOLUSDT` e benchmark `BTCUSDT`;
- top 24h: `SOLUSDT/github_commit` score 440.6104 bps, `SOLUSDT/all` 423.8212 bps, `ETHUSDT/all` 388.6530 bps;
- todos os resultados continuam `research_only`, sem promocao para paper/live.

Snapshot de baseline de descoberta em 2026-07-07:

- controles em `runs/github_eth_sol_baseline_20260707/`, com grade 6h e exclusao de 4h ao redor dos eventos reais;
- amostra de controle: 191 horarios para `ETHUSDT` e 206 para `SOLUSDT`;
- comparacao `runs/github_eth_sol_baseline_20260707/news_sensitivity_baseline_comparison.md`;
- resultado: 0 `strong_discovery_candidate`, 2 `continue_research` e 7 `deprioritize`;
- o 24h de `SOLUSDT/github_commit` caiu para `deprioritize` contra controles, pois a mediana do evento ficou abaixo do p75/p90 dos controles;
- a fila pragmatica atual fica restrita a `SOLUSDT/github_commit` 1h e `SOLUSDT/github_release` 1h como pesquisa adicional, ainda sem `btengine` amplo e sem promocao operacional.

Snapshot de filtro GitHub/SOL em 2026-07-07:

- comando novo: `filter-github-impact`;
- filtro medio em `runs/github_sol_impact_filter_20260707/`, com 93 eventos SOL avaliados e 32 mantidos;
- filtro alto em `runs/github_sol_impact_filter_high_20260707/`, com 13 eventos mantidos;
- no threshold medio, `SOLUSDT/github_commit` 1h ficou em `continue_research`: 23 eventos, mediana 92.5024 bps, percentil 0.8058 contra 206 controles, bias `long`;
- `SOLUSDT/github_release` 1h ficou com 9 eventos, mediana 117.5666 bps e percentil 0.8883, mas `needs_more_data`;
- no threshold alto, os percentis melhoram, mas commits e releases ficam com amostra fina;
- decisao: continuar coleta historica/fontes oficiais de SOL antes de qualquer matriz ampla no `btengine`.

Snapshot SOL expandido em 2026-07-07:

- fontes adicionadas ao cadastro: `solana_simd_github`, `firedancer_github` e `jito_solana_github`;
- `solana-labs/solana` e `solana-labs/solana-program-library` foram verificados como arquivados e nao entraram como fontes ativas novas;
- entrada `data/raw/github_sol_expanded_events_20260707.jsonl`, SHA256 `ff06640c7e42ae2cfbb9718df421d4320997b69f475d6f2a91ac23d5432e8b2d`;
- 289 eventos SOL entre `2026-05-07T06:12:39+00:00` e `2026-07-06T21:09:38+00:00`, sem duplicatas;
- cobertura por fonte: 93 `solana_agave_github`, 13 `solana_simd_github`, 91 `firedancer_github`, 92 `jito_solana_github`;
- filtro medio em `runs/github_sol_expanded_impact_filter_20260707/`: 77 eventos mantidos de 289;
- baseline do filtro medio: `SOLUSDT/github_commit` 1h ficou em `continue_research` com 45 eventos, mediana 91.5420 bps, percentil 0.7864 e bias `long`;
- `SOLUSDT/github_release` 1h agora tem 32 eventos, mas caiu para `deprioritize`: mediana 68.2509 bps e percentil 0.6408;
- filtro alto em `runs/github_sol_expanded_impact_filter_high_20260707/`: 36 eventos mantidos; releases seguem `deprioritize` e commits ficam `needs_more_data`;
- decisao: a expansao melhorou cobertura, mas nao criou `strong_discovery_candidate`; ainda nao vale abrir matriz ampla no `btengine`.

Snapshot SOL por fonte em 2026-07-07:

- corte usado: `runs/github_sol_expanded_impact_filter_20260707/filtered_events.jsonl`, threshold medio `min_impact_score=3`;
- saidas em `runs/github_sol_source_split_20260707/`;
- `solana_agave_github`: 32 eventos; releases 1h em `continue_research` com 9 eventos, mediana 117.5666 bps e percentil 0.8883; commits 1h em `continue_research` com 23 eventos, mediana 92.5024 bps e percentil 0.8058;
- `jito_solana_github`: 24 eventos; commits 1h em `continue_research` com 12 eventos, mediana 116.0565 bps e percentil 0.8786; releases 1h `deprioritize`;
- `firedancer_github`: 19 eventos; commits e releases 1h `deprioritize`;
- `solana_simd_github`: 2 eventos; amostra fina, `needs_more_data`;
- decisao: nenhum subgrupo virou `strong_discovery_candidate`; a linha SOL continua pesquisa curta em Agave/Jito, sem matriz ampla no `btengine`.

Snapshot SOL Agave/Jito ampliado em 2026-07-07:

- foco: ampliar apenas os subgrupos sobreviventes da separacao por fonte, `solana_agave_github` e `jito_solana_github`;
- candles Binance spot 1m em `runs/github_sol_agave_jito_history_20260707/candles/`, com 184.381 linhas para `SOLUSDT` e `BTCUSDT`, de `2026-03-01T00:00:00+00:00` a `2026-07-07T01:00:00+00:00`;
- entrada `data/raw/github_sol_agave_jito_history_20260707.jsonl`, SHA256 `0c1ccd75a7dc332c250d1fcdc7efe97fe98a48598e680342fa5c5a7361b32b41`;
- 249 eventos, sem duplicatas, entre `2026-03-06T21:38:19+00:00` e `2026-07-06T20:17:31+00:00`;
- cobertura por fonte: 127 `solana_agave_github` e 122 `jito_solana_github`;
- filtro de impacto em `runs/github_sol_agave_jito_history_20260707/`: 87 eventos mantidos de 249, sendo 51 Agave e 36 Jito;
- controles frescos: 452 horarios em grade 6h, excluindo 4h ao redor dos eventos filtrados;
- agregado Agave+Jito: `SOLUSDT/github_commit` 1h ficou em `continue_research` com 42 eventos, mediana 100.6711 bps, p90 controle 130.3712 bps, percentil 0.8142 e bias `long`;
- Agave isolado: `github_commit` 1h ficou em `continue_research` com 28 eventos, mediana 96.5868 bps, percentil 0.8053 e bias `long`; releases ficaram `deprioritize`;
- Jito isolado: `github_commit` 1h ficou em `continue_research` com 14 eventos, mediana 113.2717 bps, percentil 0.8584 e bias `long`; releases ficaram `deprioritize`;
- decisao: a ampliacao reforcou commits Agave/Jito como pesquisa curta, mas manteve 0 `strong_discovery_candidate`; ainda nao ha base para matriz ampla no `btengine` nem qualquer promocao operacional.

Snapshot multiativo L1/L2 GitHub em 2026-07-07:

- foco: testar outro ramo em vez de insistir em SOL, usando fontes GitHub oficiais ja cadastradas para `SUIUSDT`, `APTUSDT`, `AVAXUSDT`, `OPUSDT` e `ARBUSDT`;
- candles Binance spot 1m em `runs/github_multiasset_l1_l2_20260707/candles/`, com 184.381 linhas por simbolo e benchmark `BTCUSDT`, de `2026-03-01T00:00:00+00:00` a `2026-07-07T01:00:00+00:00`;
- entrada `data/raw/github_multiasset_l1_l2_20260707.jsonl`;
- manifesto `data/processed/manifests/github_multiasset_l1_l2_20260707_manifest.json`, SHA256 `9e61b13b3f16bb49c7cdb3c126a05c96c3534c3e1c58adc56788725d7ccfcfad`;
- eventos: 663 total, sem duplicatas, sendo 136 `sui_github`, 130 `aptos_core_github`, 101 `avalanchego_github`, 168 `optimism_github` e 128 `arbitrum_nitro_github`;
- ranking bruto 1h: maiores medianas em `OPUSDT/github_commit` 100.4654 bps, `OPUSDT/all` 99.1951 bps, `OPUSDT/github_release` 96.9360 bps, `SUIUSDT/github_release` 91.5565 bps e `ARBUSDT/github_release` 90.4091 bps;
- baselines por simbolo em `runs/github_multiasset_l1_l2_20260707/baselines/`, com 424 a 463 controles por ativo;
- comparacao bruta: 0 `strong_discovery_candidate`, 0 `continue_research`; todos os recortes com amostra suficiente ficaram `deprioritize`, e `AVAXUSDT/github_release` ficou `needs_more_data`;
- filtro de impacto em `runs/github_multiasset_l1_l2_20260707/`: 224 eventos mantidos de 663, com tiers 154 `high`, 70 `medium`, 291 `low` e 148 `noise`;
- comparacao filtrada: novamente 0 `strong_discovery_candidate` e 0 `continue_research`; os melhores recortes foram `OPUSDT/github_release` com 62 eventos, mediana 99.8783 bps, p90 controle 173.4104 bps e percentil 0.6215, e `SUIUSDT/github_release` com 36 eventos, mediana 91.5565 bps, p90 controle 173.9671 bps e percentil 0.6372;
- decisao: nao priorizar `SUI`, `APT`, `AVAX`, `OP` ou `ARB` por eventos GitHub isolados nesta janela; proximo passo deve buscar fontes oficiais nao-GitHub/listagens/unlocks/incidentes ou rodar apenas uma matriz `btengine` pequena e exploratoria para a melhor linha remanescente de SOL, sem promocao operacional.

Snapshot Binance CMS listagens/futures em 2026-07-08/2026-07-09:

- foco: testar a fonte oficial de anuncios Binance CMS antes de escolher novas criptos para sensibilidade;
- artefatos locais: `runs/binance_announcements_cms_latest/listing_candle_coverage.md`, `runs/binance_announcements_cms_latest/futures_listing_candle_coverage.md`, `runs/binance_announcements_cms_latest/listing_sensitivity_report.md` e `runs/binance_announcements_cms_latest/futures_listing_sensitivity_report.md`;
- listagens spot: 47 linhas de cobertura derivadas de 9 eventos, com 0 linhas `covered`; bloqueios principais foram 23 `retrospective_event_time`, 21 `missing_candles`, 2 `missing_symbol` e 1 `no_entry_candle`;
- futures listings: 60 linhas de cobertura derivadas de 16 eventos, com 0 linhas `covered`; bloqueios principais foram 55 `missing_candles` e 5 `missing_symbol`;
- os dois rankings de sensibilidade ficaram vazios, com `event_rows=0` e `score_rows=0`;
- apos `filter-binance-announcements`, spot ficou com 0 eventos usaveis e futures manteve 3 eventos reais, cobrindo `ARXUSDT`, `CAPUSDT`, `DATAIPUSDT` e `DATAIPUSDC`;
- candles futures publicos foram baixados ate `2026-07-09T00:00:00Z` e a sensibilidade filtrada gerou 12 linhas evento-horizonte;
- controles pos-listagem em `runs/binance_announcements_cms_latest/post_listing_baseline/` mostram `ARXUSDT` e `DATAIPUSDT` no percentil 1.0000 contra o comportamento posterior do proprio contrato, mas todos seguem `needs_more_data` porque ha apenas 1 evento real por simbolo;
- tentativa de backfill maior em 2026-07-09 encontrou `HTTP 429` na API publica Binance CMS; o coletor foi endurecido com pre-filtro por tipo de titulo, limite de candidatos de detalhe, pausa entre pagina/detalhe, retries e modo de continuar com erro registrado;
- rodada limitada posterior em `runs/binance_announcements_cms_backfill_20260709/` usou `--max-detail-candidates 10`, tentou 10 detalhes sem erro de lista/detalhe, manteve 3 eventos cripto e rejeitou 7 eventos (`tradfi_or_stock_underlying=4`, `not_direct_listing_announcement=3`);
- o coletor agora aceita `--skip-existing-output-codes` e arquivos/listas de exclusao para os proximos lotes avancarem alem dos mesmos primeiros artigos sem script manual;
- lote incremental com `--skip-existing-output-codes` pulou 15 article codes ja presentes, tentou 5 detalhes novos sem erro e elevou o arquivo de candidatos para 20 eventos;
- apos refiltrar os 20 candidatos, os sobreviventes continuaram os mesmos 3 eventos cripto ja conhecidos (`ARXUSDT`, `CAPUSDT`, `DATAIPUSDT`, `DATAIPUSDC`), com 17 rejeicoes (`not_direct_listing_announcement=8`, `tradfi_or_stock_underlying=5`, `margin_or_operational=4`);
- cobertura e sensibilidade seguem estaveis: 4 linhas cobertas, 12 linhas evento-horizonte e 24 scores, todos ainda `thin_sample`;
- leitura pratica: futures listings Binance continuam sendo a fonte mais promissora do projeto, e o checkpoint de backfill esta operacional, mas o ultimo lote acrescentou ruido em vez de novos criptoativos; ainda nao ha candidato pronto para `btengine`.

Snapshot de acionabilidade de cronogramas oficiais em 2026-07-09:

- comando novo: `filter-schedule-events`;
- auditoria de roadmap: `runs/schedule_actionability_20260709/` coletou 2 eventos de `ethereum_roadmap_static`, manteve 0 e rejeitou 2 por `roadmap_context_only`;
- fonte acionavel adicionada: `ethereum_mainnet_upgrades_static`, com anuncios oficiais da Ethereum Foundation para Shapella, Dencun e Pectra;
- artefatos acionaveis: `runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_events.jsonl`, `runs/ethereum_mainnet_upgrades_actionability_20260709/filtered_schedule_events.jsonl`, `runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_filter_audit.csv` e `runs/ethereum_mainnet_upgrades_actionability_20260709/schedule_filter_report.md`;
- filtro da fonte acionavel: 3 eventos escaneados, 3 mantidos, 0 rejeitados, todos com `ETHUSDT`, `time_precision=minute` e status `activated`;
- candles Binance spot 1m baixados para `ETHUSDT` e benchmark `BTCUSDT` nas janelas Shapella, Dencun e Pectra: 64.803 linhas por simbolo em `runs/ethereum_mainnet_upgrades_sensitivity_20260709/candles/`;
- cobertura: 3/3 eventos `covered` para 1h, 4h e 24h em `runs/ethereum_mainnet_upgrades_sensitivity_20260709/event_candle_coverage.md`;
- sensibilidade bruta `ETHUSDT/upgrade`: mediana de excursao maxima de 89,5482 bps em 1h, 129,4031 bps em 4h e 541,1332 bps em 24h;
- baseline local: 123 controles em grade de 6h nas mesmas janelas, excluindo 48h ao redor dos upgrades; 0 `strong_discovery_candidate`, 1 `continue_research` em 24h e 2 `deprioritize` em 1h/4h;
- leitura pratica: upgrades oficiais Ethereum mostram movimento de 24h acima do p75 dos controles, mas abaixo do p90; isso justifica continuar pesquisa de fontes oficiais e controles, nao abrir `btengine` ainda e nao promover sinal operacional.

Snapshot BNB Smart Chain upgrades oficiais em 2026-07-09:

- fonte acionavel adicionada: `bnb_smart_chain_mainnet_upgrades_static`, baseada em releases oficiais do repositorio `bnb-chain/bsc`;
- artefatos acionaveis: `runs/bnb_smart_chain_upgrades_actionability_20260709/schedule_events.jsonl`, `runs/bnb_smart_chain_upgrades_actionability_20260709/filtered_schedule_events.jsonl`, `runs/bnb_smart_chain_upgrades_actionability_20260709/schedule_filter_audit.csv` e `runs/bnb_smart_chain_upgrades_actionability_20260709/schedule_filter_report.md`;
- filtro da fonte acionavel: 9 eventos escaneados, 9 mantidos, 0 rejeitados, todos com `BNBUSDT`, `event_type=upgrade`, `time_precision=minute` e status `activated`;
- candles Binance spot 1m baixados para `BNBUSDT` e benchmark `BTCUSDT` nas nove janelas de upgrade: 194.400 linhas por simbolo em `runs/bnb_smart_chain_upgrades_sensitivity_20260709/candles/`;
- cobertura: 9/9 eventos `covered` para 1h, 4h e 24h em `runs/bnb_smart_chain_upgrades_sensitivity_20260709/event_candle_coverage.md`;
- sensibilidade bruta `BNBUSDT/upgrade`: mediana de excursao maxima de 36,4118 bps em 1h, 93,5374 bps em 4h e 276,5111 bps em 24h;
- baseline local: 396 controles em grade de 6h nas mesmas janelas, excluindo 48h ao redor dos upgrades; 396/396 controles `covered`;
- comparacao contra controles: 0 `strong_discovery_candidate`, 0 `continue_research` e 3 `deprioritize`; o melhor horizonte foi 24h com percentil 0,7071, abaixo do p75 e bem abaixo do p90;
- leitura pratica: BNB Smart Chain tem excelente cobertura e amostra melhor que Ethereum nesta rodada, mas os upgrades nao se destacaram contra controles locais; a linha BNB deve ser depriorizada para `btengine` ate aparecer outro tipo de evento oficial mais forte.

## Fronteiras importantes

- Coleta historica e pesquisa ficam separadas de qualquer execucao real.
- Dados de rede social devem ser obtidos por API, exportacao autorizada ou fonte licenciada.
- O modelo deve ser validado por janela temporal: treino no passado, validacao no futuro.
- Toda promocao para paper/live precisa registrar versao de dados, versao de modelo, regras de risco e resultado do backtest.
