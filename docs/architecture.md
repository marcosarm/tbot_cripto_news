# Arquitetura

## Objetivo

Capturar eventos informacionais de criptoativos e medir se eles antecipam movimentos negociaveis em mercados da Binance. O sistema deve preservar a evidencia original, deduplicar eventos, criar features temporais e validar qualquer hipotese contra dados historicos via `btengine`.

## Pipeline

```mermaid
flowchart LR
    A["Coletores"] --> B["Raw Store"]
    B --> C["Normalizacao"]
    C --> D["NewsEvent canonico"]
    D --> E["Deduplicacao e enriquecimento"]
    E --> F["Base historica"]
    F --> G["Descoberta com candles"]
    G --> H["Filtro de impacto GitHub"]
    H --> I["Baseline sem evento"]
    I --> J["Rotulagem com btengine"]
    J --> K["Auditoria contra baselines"]
    K --> L["Treino e validacao"]
    L --> M["Paper trading"]
    M --> N["Execucao Binance"]
```

## Camadas

### 1. Coleta

Responsavel por capturar conteudo bruto sem decidir trade.

Exemplos:

- posts de X/Twitter de contas oficiais;
- comunicados de exchanges;
- blogs oficiais e RSS;
- GitHub releases, tags e commits de repositorios oficiais;
- GitHub de clientes/ecossistema com escopo marcado, como Firedancer/Jito para SOL;
- calendarios de unlock, upgrade e governance.

Cada coletor deve armazenar o payload original e preencher `observed_at`. O horario de publicacao declarado pela fonte deve ser mantido separado.
Eventos de GitHub devem preservar owner/repo, ref ou SHA, URL da API e tipo (`github_release`, `github_tag`, `github_commit`) em metadados. A coleta GitHub aceita janela historica controlada (`since`/`until`) e paginacao limitada para evitar misturar backfill amplo com coleta operacional recente. Fontes de ecossistema que nao sejam o repositorio oficial principal devem carregar `source_note` explicando o escopo. Commits sao ruidosos por natureza e entram como evidencia fraca ate serem filtrados por recorrencia, texto e reacao de mercado.

### 2. Normalizacao

Responsavel por transformar cada payload em `NewsEvent`.

Regras:

- nunca sobrescrever o payload bruto;
- gerar `raw_payload_hash`;
- extrair ativos afetados como lista normalizada, por exemplo `BTC`, `ETH`, `SOL`;
- manter `direction_hint` como hipotese fraca, nao como decisao;
- manter `source_url` e `source_name` obrigatorios sempre que a fonte permitir.

### 3. Deduplicacao

O mesmo evento pode aparecer em varios canais. A deduplicacao deve combinar:

- fonte;
- URL canonica;
- texto normalizado;
- ativos afetados;
- janela temporal.

Eventos duplicados devem preservar referencias cruzadas em metadados, nao apagar evidencia.

### 4. Rotulagem de mercado

A rotulagem liga `NewsEvent` a reacoes de mercado por simbolo e horizonte.

Horizontes iniciais:

- 1 minuto;
- 5 minutos;
- 15 minutos;
- 1 hora;
- 4 horas;
- 24 horas.

Metricas iniciais:

- retorno em bps;
- max favorable excursion;
- max adverse excursion;
- volume relativo;
- spread/order book quando disponivel;
- slippage estimado.

O `btengine` deve ser usado para simular as regras de entrada, saida, custos e liquidez. Retorno simples depois da noticia serve para pesquisa, mas nao para promocao operacional.

### 5. Baseline de descoberta

Eventos GitHub podem passar antes por um filtro deterministico de impacto textual/tecnico para reduzir ruido antes da comparacao contra controles.

Regras:

- releases, upgrades, mainnet, consenso, runtime, validator, security e caminhos centrais de codigo recebem peso positivo;
- docs, CI, testes, formatacao, exemplos e dependency bumps recebem penalidade;
- drafts sao bloqueados para pesquisa mesmo quando o texto parece forte;
- `filter-github-impact` gera CSV de scores, JSONL filtrado e relatorio Markdown com fronteira `research_only`;
- `filter-events` separa subconjuntos por `source_id`, ativo, simbolo ou tipo de evento para comparar familias de fontes sem misturar repositorios;
- o filtro nao aprova sinal; ele apenas define a subamostra que volta para `build-news-sensitivity` e `compare-news-sensitivity-baseline`.

Antes de enviar um candidato para `btengine`, a sensibilidade pos-evento deve ser comparada contra horarios sem evento no mesmo simbolo, horizonte, benchmark e janela de candles.

Regras:

- gerar controles deterministicos e auditaveis, excluindo uma zona ao redor dos eventos reais;
- comparar mediana de `max_abs_excursion_bps` do evento contra mediana, p75 e p90 dos controles;
- tratar `strong_discovery_candidate` apenas como permissao para pesquisa mais cara, nao como sinal;
- manter `research_only`, `real_trading=false` e `promotion_claim=false`;
- depriorizar candidatos que so parecem fortes no ranking bruto, mas ficam abaixo dos controles.
- quando uma familia de fonte sobrevive apenas como `continue_research`, ampliar historico e refazer candles/controles frescos antes de qualquer matriz `btengine`.

Essa camada evita gastar backtests em moedas que se moveram apenas porque ja estavam volateis no periodo.

### 6. Auditoria de pesquisa

A auditoria consolida comparacoes `btengine` contra baselines antes de qualquer leitura de edge.

Regras:

- varrer apenas artefatos locais rastreaveis em `runs/`;
- separar candidatos `near_miss` de candidatos que realmente batem todos os baselines;
- marcar como fraco qualquer `beats_all_baselines=true` com baseline pequeno;
- manter `formal_research_ready=false` quando houver uma unica noticia, baseline estreito, falta de cross-pair ou falta de short-side;
- registrar `research_only`, `real_trading=false` e `promotion_claim=false` nos artefatos de auditoria.

Essa camada produz fila de pesquisa, nao autorizacao operacional.

### 7. Modelagem

O modelo deve responder perguntas separadas:

- O evento e relevante para algum ativo negociavel?
- O efeito esperado e direcional ou apenas aumento de volatilidade?
- O efeito aparece antes de custos, slippage e atraso de coleta?
- A oportunidade sobrevive fora da amostra?

### 8. Execucao

Execucao real so deve consumir sinais promovidos. Cada sinal precisa registrar:

- `event_id`;
- versao do coletor;
- versao do modelo;
- manifestos de dados/backtest;
- simbolo Binance;
- lado, tamanho, stop, take profit e tempo maximo de holding;
- motivo de bloqueio quando nao operar.

## Regras de seguranca operacional

- Nao operar com base em post isolado sem validacao historica.
- Nao misturar eventos coletados depois do movimento com features disponiveis antes do trade.
- Nao usar dados de diagnostico como certificacao.
- Nao promover sinais sem custos, latencia e liquidez no backtest.
- Nao acionar Binance live sem preflight de credenciais, conta, posicao e limites.
