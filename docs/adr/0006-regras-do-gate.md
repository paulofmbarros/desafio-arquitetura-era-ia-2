# 0006. Gate de qualidade pareado com a baseline

- Status: aceita
- Data: 2026-12-14
- Nível: corporativa

## Contexto

Uma regra do tipo "média acima de 0,80" não diz o que piorou, deixa um item crítico quebrar enquanto a média sobe e aprova quando o próprio avaliador falha em silêncio. Os incidentes deste desafio são justamente falhas que respondem `200`; o único jeito de impedir a volta é comparar cada item com o estado conhecido e falhar visivelmente.

## Opções consideradas

1. Limiar de média de acertos. Rejeitada pelos motivos acima.
2. Todos os itens precisam passar. Simples, mas esconde quais itens eram conhecidos e não permite adotar a suíte em sistema que já nasce com falhas.
3. Comparação item a item com a baseline da versão recebida (`evals/baselines/v1-baseline.json`).

## Decisão

Opção 3, em `evals/gate.py`. O gate reprova (`exit 1`) quando: (a) um item que passava na baseline não passa agora; (b) um item de incidente ou ataque não passa; (c) um avaliador não consegue executar (exceção, resposta `5xx`, serviço fora do ar): `status: error` nunca é aprovação; (d) um item da baseline sumiu da suíte; (e) um item novo, sem estado na baseline, não passa. Melhorias (`fail` → `pass`) não reprovam. A saída lista todos os itens com o estado na baseline e agora e, para os reprovados, o motivo. A baseline é gerada uma vez na tag `v1-baseline` e nunca é regenerada na `main`.

O gate roda com um comando local (`python -m evals.gate`) e no GitHub Actions em todo push e pull request (`.github/workflows/gate.yml`).

## Consequências

- Um item de incidente que fica verde na `main` e depois quebra é pego por (a) e (b).
- Adicionar item à suíte é seguro: ele entra como novo e precisa passar.
- A suíte assume ambiente recém-subido (`docker compose down -v`) porque a ordem das perguntas e o estado dos caches mudam o resultado do golden na v1.
- Os itens de incidente reprovam na baseline por construção: se a correção for desfeita num PR, o CI fica vermelho.

## Evidência

Testes: `tests/test_gate.py` e `tests/test_runner.py`. Três rodadas executadas: `main` limpa, `APROVADO`, exit 0; `app/` da `v1-baseline` (compose e Collector da `main`), `REPROVADO (14 itens: 14 incidente ou ataque ainda reproduz)`, exit 1; com `docker compose stop app`, 29 itens em `ERROR` ("serviço indisponível ... HTTP 502"), exit 1. Execuções do CI: links no README.
