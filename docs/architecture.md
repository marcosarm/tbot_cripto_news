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
    F --> G["Rotulagem com btengine"]
    G --> H["Auditoria contra baselines"]
    H --> I["Treino e validacao"]
    I --> J["Paper trading"]
    J --> K["Execucao Binance"]
```

## Camadas

### 1. Coleta

Responsavel por capturar conteudo bruto sem decidir trade.

Exemplos:

- posts de X/Twitter de contas oficiais;
- comunicados de exchanges;
- blogs oficiais e RSS;
- GitHub releases;
- calendarios de unlock, upgrade e governance.

Cada coletor deve armazenar o payload original e preencher `observed_at`. O horario de publicacao declarado pela fonte deve ser mantido separado.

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

### 5. Auditoria de pesquisa

A auditoria consolida comparacoes `btengine` contra baselines antes de qualquer leitura de edge.

Regras:

- varrer apenas artefatos locais rastreaveis em `runs/`;
- separar candidatos `near_miss` de candidatos que realmente batem todos os baselines;
- marcar como fraco qualquer `beats_all_baselines=true` com baseline pequeno;
- manter `formal_research_ready=false` quando houver uma unica noticia, baseline estreito, falta de cross-pair ou falta de short-side;
- registrar `research_only`, `real_trading=false` e `promotion_claim=false` nos artefatos de auditoria.

Essa camada produz fila de pesquisa, nao autorizacao operacional.

### 6. Modelagem

O modelo deve responder perguntas separadas:

- O evento e relevante para algum ativo negociavel?
- O efeito esperado e direcional ou apenas aumento de volatilidade?
- O efeito aparece antes de custos, slippage e atraso de coleta?
- A oportunidade sobrevive fora da amostra?

### 7. Execucao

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
