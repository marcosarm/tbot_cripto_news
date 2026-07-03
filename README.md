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
  research_audit_status.md
  roadmap.md
src/tbot_cripto_news/
  cli.py
  datasets.py
  events.py
  feeds.py
  labels.py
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
python -m tbot_cripto_news.cli collect-binance-announcements --sources config/sources.json --output data/raw/news_events.jsonl
python -m tbot_cripto_news.cli collect-binance-announcements --article-url https://www.binance.com/en/support/announcement/detail/62a6eb8ae962461abea07b371ee51b9d --output data/raw/binance_xrpusdc_zero_fee_events.jsonl
python -m tbot_cripto_news.cli collect-schedules --sources config/sources.json --output data/raw/news_events.jsonl
python -m tbot_cripto_news.cli build-manifest --input data/raw/news_events.jsonl
python -m tbot_cripto_news.cli build-labels --input data/raw/news_events.jsonl --candles data/market/xrpusdc_1m.csv --symbol XRPUSDC --horizon-s 300 --horizon-s 900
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
O comando `collect-binance-announcements` coleta posts recentes da visualizacao publica do canal oficial de anuncios da Binance no Telegram e tambem aceita `--article-code`/`--article-url` para backfill historico pela API publica de CMS da Binance.
O comando `collect-schedules` coleta cronogramas oficiais em formato `icalendar` ou itens `static_schedule` auditaveis registrados no `config/sources.json`.
O comando `build-manifest` gera um manifesto JSON com hash SHA256 e um relatorio Markdown de cobertura por fonte, ativo e periodo.
O comando `build-labels` gera `MarketReactionLabel` em JSONL a partir de eventos canonicos e candles OHLCV em CSV/JSONL, usando o primeiro candle aberto depois do `event_time` como entrada para evitar vazamento intrabar.
O comando `build-dataset` junta eventos canonicos e labels em uma tabela CSV/JSONL de pesquisa, com uma linha por evento e horizonte para treino/validacao temporal.
O comando `split-dataset` separa o dataset em `train`, `validation` e `test` por ordem temporal de evento, mantendo todos os horizontes do mesmo `event_id` no mesmo split.
O comando `build-btengine-backtests` cria planos de backtest `entry_exit` para eventos com `event_time`. Por padrao ele nao executa o motor; para rodar o `btengine`, use `--execute`. Use `--direction-override long|short` para testar explicitamente uma direcao sem alterar o evento original.
O comando `summarize-btengine-runs` consolida manifests/fills gerados pelo `btengine` em `summary.json` e `report.md`, mantendo bloqueios de pesquisa formal quando a matriz ainda for diagnostica.
O comando `build-baseline-events` cria horarios-controle sinteticos e auditaveis para testar se um resultado pos-noticia supera horarios sem noticia. Use `--hour` para manter apenas horas UTC especificas em grades maiores.
O comando `compare-btengine-baseline` compara um run de evento contra a distribuicao desses controles para evitar conclusoes baseadas em um unico movimento.
O comando `compare-directions-baseline` consolida comparacoes long/short contra baseline para um mesmo simbolo/horizonte.
O comando `run-poc` executa um POC controlado em `XRPUSDC`, uma cripto menor com dados locais de trades/orderbook, para validar o processo noticia -> plano -> `btengine` -> fills/relatorio.
O comando `build-research-audit` ranqueia comparacoes locais `btengine` contra baselines em `runs/` e gera uma fila de triagem em `runs/research_audit/`. Ele separa candidatos fracos, near-misses e bloqueios formais, mas nao promove sinal nem aprova paper/live.
O comando `build-artifact-index` cria um inventario JSON/Markdown dos artefatos locais em `data/` e `runs/`, incluindo hashes, totais, manifests do `btengine` e campos de bloqueio de pesquisa. Ele nao promove sinal nem altera a fronteira `research_only`.

## Estado documentado

O snapshot versionado mais recente da auditoria de pesquisa esta em `docs/research_audit_status.md`.

Resumo atual:

- a auditoria varre comparacoes locais em `runs/**/comparison*.json`;
- `formal_research_ready_true=0`;
- nenhum candidato esta aprovado para paper/live;
- o melhor item de estudo e `XRPUSDC long hold=900 delay=0`, tratado como near-miss contra o baseline pre-anuncio de 48 runs;
- o unico `beats_all_baselines=true` e fraco, pois usa baseline com apenas 1 run.

## Fronteiras importantes

- Coleta historica e pesquisa ficam separadas de qualquer execucao real.
- Dados de rede social devem ser obtidos por API, exportacao autorizada ou fonte licenciada.
- O modelo deve ser validado por janela temporal: treino no passado, validacao no futuro.
- Toda promocao para paper/live precisa registrar versao de dados, versao de modelo, regras de risco e resultado do backtest.
