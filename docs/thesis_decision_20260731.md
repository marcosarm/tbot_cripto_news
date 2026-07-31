# Decisao de tese economica 2026-07-31

## Veredito

A tese atual de sinal direcional de curto prazo por noticias, updates, statuspages, listagens e GitHub deve ser encerrada como nao validada.

O projeto continua util como pipeline de pesquisa offline, mas o estado atual nao justifica abrir matriz ampla no `btengine`, paper trading, trading real ou qualquer promocao operacional.

## Evidencia principal

Artefato local: `runs/thesis_audit_20260731/thesis_audit.json`

Hash da auditoria: `995c502675e87d7c92f9344bd62c6aed48b216ba49e9160c74e4564c0bb8b51d`

Totais finais:

- `tradable_thesis=0`;
- `continue_research=0`;
- `blocked_or_pivot=4`.

Fronteira preservada:

- `research_only=true`;
- `real_trading=false`;
- `paper_trading=false`;
- `promotion_claim=false`.

## Por que encerrar

- `eth_upgrade_1h`: 12 eventos e 498 controles; percentil `0.8133`. O holdout foi positivo, mas a amostra elegivel esta esgotada e nao atinge `min_events=20`, `min_holdout_events=6` nem `min_percentile=0.9`.
- `sol_statuspage_minor_1h`: 19 eventos e 720 controles; percentil `0.7778`. A fonte oficial esta esgotada no contrato atual e fica abaixo do p90.
- `sol_github_commit_1h`: bloqueado por duplicidade material de SHA/horario e fracao positiva insuficiente no holdout.
- `sol_statuspage_all_1h`: bloqueado por holdout negativo e retorno liquido negativo depois de custos.

O resultado agregado nao e um sinal ruim de engenharia; e uma resposta economica negativa. O pipeline conseguiu coletar, normalizar, comparar contra controles e impedir promocao indevida quando a evidencia nao sustentou a tese.

## Regra para retomada

Uma nova rodada so deve comecar depois de um contrato pre-registrado, antes de observar novos retornos.

O template operacional para esse contrato esta em `docs/hypothesis_preregistration_template.md`, com estrutura JSON em `config/hypothesis_preregistration_template.json`.

O contrato minimo deve fixar:

- familia de eventos materialmente maior que a atual;
- timestamp publico independente e auditavel;
- universo de ativos e pares elegiveis;
- regra de deduplicacao por evento economico;
- direcao selecionada somente por treino, com holdout cronologico;
- custos conservadores;
- limites minimos de eventos, controles, percentil e fracao positiva;
- criterio explicito de encerramento se a fonte esgotar.

Git de projetos pode ser usado como procedencia, descoberta e auditoria de origem. Git nao deve ser usado como gatilho direcional bruto por volume de commits ou releases sem contrato independente e filtro pre-registrado.

## Proximo passo recomendado

Nao continuar procurando moedas e parametros ate aparecer lucro. Isso aumentaria risco de selecao oportunista.

O proximo passo honesto e escolher uma nova familia de eventos com amostra maior e regra publica antes do mercado reagir, documentar o contrato e so depois coletar retornos. Se nao houver uma familia assim, o projeto deve permanecer como ferramenta de pesquisa e nao evoluir para operacao.
