# Template de pre-registro de hipotese

Use este template antes de coletar, calcular ou observar retornos de uma nova tese. Ele existe para separar pesquisa honesta de ajuste retrospectivo.

O arquivo estruturado correspondente deve seguir `config/hypothesis_preregistration_template.json`. Uma hipotese real deve copiar esse template para um novo arquivo versionado, com `contract_id`, data, fontes, universo e limiares preenchidos antes da primeira medicao economica.

## Fronteira

- `research_only=true`;
- `real_trading=false`;
- `paper_trading=false`;
- `promotion_claim=false`;
- sem `btengine` amplo antes de passar pelos gates de amostra, controles e holdout.

## 1. Pergunta economica

Definir em uma frase qual evento publico deveria produzir deslocamento direcional mensuravel em um par Binance.

Campos minimos:

- familia de evento;
- razao causal esperada;
- direcao permitida, ou regra para selecionar direcao apenas no treino;
- horizonte primario;
- horizontes secundarios, se existirem.

## 2. Fonte e timestamp

A fonte deve ter timestamp publico independente do mercado medido.

Campos minimos:

- URL/API/fonte oficial;
- regra exata de `event_time`;
- timezone;
- criterio para corrigir, rejeitar ou congelar timestamps ambiguos;
- evidencia de que o timestamp existe antes de olhar retorno.

Git de projetos pode entrar como procedencia, release/changelog oficial ou descoberta de fonte. Git nao deve virar gatilho direcional bruto por quantidade de commits, releases ou tags sem filtro pre-registrado.

## 3. Universo elegivel

Fixar antes da coleta economica:

- ativos e pares permitidos;
- mercado medido;
- benchmark, se houver;
- periodo historico;
- regra para mercado pre-existente;
- filtros de liquidez/cobertura;
- regra de exclusao de ativos correlacionados ou eventos multi-simbolo.

## 4. Deduplicacao

Cada evento economico deve ter um voto. Nao multiplicar um evento por repositorio, SHA, simbolo correlacionado, fonte duplicada ou horizonte.

Campos minimos:

- chave canonica do evento;
- janela temporal de duplicidade;
- regra para escolher um representante;
- regra para eventos multiativo.

## 5. Medicao

Definir antes da execucao:

- candle de entrada causal;
- preco de entrada;
- preco de saida por horizonte;
- retorno bruto;
- retorno excedente contra benchmark;
- custos em bps;
- tratamento de gaps e candles incompletos.

A regra anti-lookahead padrao do repo continua: usar a primeira vela cuja abertura e maior ou igual ao horario do evento, salvo contrato especifico mais conservador.

## 6. Controles

A hipotese so deve ser ranqueada contra controles definidos antes do resultado.

Campos minimos:

- numero minimo de controles por evento/horizonte;
- regra de calendario para controles;
- janelas de exclusao ao redor de eventos reais;
- requisito de cobertura completa;
- bloqueio quando controles forem insuficientes.

## 7. Split e direcao

O split deve ser cronologico.

Campos minimos:

- fracao de treino;
- minimo de eventos no treino;
- minimo de eventos no holdout;
- regra para selecionar direcao no treino;
- proibicao de alterar direcao depois de observar holdout.

## 8. Gates minimos

Fixar os limiares antes de calcular resultados:

- `min_events`;
- `min_holdout_events`;
- `min_controls`;
- `min_percentile` contra controles;
- `min_positive_fraction` no holdout;
- custos conservadores;
- criterio de fonte esgotada;
- criterio de encerramento da tese.

## 9. Saidas permitidas

A primeira execucao deve produzir, no minimo:

- JSON de auditoria;
- Markdown legivel;
- CSV/JSONL de eventos normalizados;
- hashes dos insumos;
- decisao automatica: `tradable_thesis`, `continue_research` ou `blocked_or_pivot`.

Mesmo um resultado positivo permanece `research_only` ate existir uma decisao versionada posterior, com nova validacao e autorizacao explicita.

## 10. Acoes proibidas

Nao e permitido:

- trocar moeda, fonte, horizonte ou custo depois de ver retorno;
- escolher o melhor percentil entre varios horizontes como se fosse predefinido;
- somar eventos correlacionados como independentes;
- promover `continue_research` para paper/live;
- usar Git como sinal bruto sem contrato de impacto;
- esconder candidatos negativos de uma rodada.
