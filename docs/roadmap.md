# Roadmap

## Fase 0 - Contrato e armazenamento

- Definir `NewsEvent` canonico.
- Definir rotulo de reacao de mercado.
- Salvar e ler JSONL local.
- Criar manifestos de dataset.
- Adicionar testes de serializacao e deduplicacao.

## Fase 1 - Base historica inicial

- Listar fontes oficiais prioritarias.
- Coletar comunicados de exchanges e blogs com APIs/RSS quando possivel.
- Registrar payload bruto e hash.
- Construir dataset historico inicial por ativo.
- Criar relatorio de cobertura por fonte, ativo e periodo.

## Fase 2 - Integracao com mercado historico

- Mapear ativos para simbolos Binance, por exemplo `SOL` para `SOLUSDT`.
- Juntar eventos com candles e dados de microestrutura.
- Gerar labels por horizonte.
- Validar alinhamento temporal e evitar look-ahead.

## Fase 3 - Validacao com btengine

- Criar adaptador que converte eventos em sinais do `btengine`.
- Testar regras simples: entrar no rompimento, entrar no pullback, operar volatilidade.
- Medir custos, slippage, drawdown e taxa de rejeicao.
- Gerar manifestos de backtest reproduziveis.
- Auditar comparacoes contra baseline para triagem de pesquisa, sem promocao para paper/live. `[feito: build-research-audit]`

## Fase 4 - Modelo

- Criar features de texto, fonte, ativo, horario e contexto de mercado. `[parcial: build-dataset tabular evento+label]`
- Separar treino/validacao/teste por tempo. `[feito: split-dataset temporal por event_id]`
- Comparar baseline manual contra modelo.
- Bloquear qualquer modelo com performance instavel fora da amostra.

## Fase 5 - Paper e live controlado

- Rodar paper trading com os mesmos coletores live.
- Comparar tempo de coleta versus horario real do evento.
- Promover apenas sinais com manifesto aprovado.
- Iniciar Binance com tamanho minimo, limites estritos e reconciliacao de posicao.

## Backlog imediato

- Criar cadastro de fontes oficiais. `[feito: config/sources.json]`
- Criar coletor de RSS/blogs. `[feito: collect-rss]`
- Criar coletor de comunicados Binance. `[feito: collect-binance-announcements via canal publico oficial e backfill historico por article-code/article-url]`
- Criar coletor de cronogramas oficiais. `[feito: collect-schedules com static_schedule e iCalendar]`
- Criar schema de manifestos. `[feito: build-manifest]`
- Criar script de rotulagem inicial com candles. `[feito: build-labels com OHLCV CSV/JSONL]`
- Criar dataset tabular e split temporal para modelagem. `[feito: build-dataset e split-dataset]`
- Criar adaptador `btengine`. `[feito: build-btengine-backtests entry_exit inicial]`
- Criar auditoria de comparacoes `btengine` contra baseline. `[feito: build-research-audit research_only]`
- Versionar snapshot do estado de auditoria para nao depender de `runs/` ignorado. `[feito: docs/research_audit_status.md]`
- Expandir baselines independentes para o near-miss `XRPUSDC long hold=900 delay=0` antes de qualquer nova leitura de edge.
