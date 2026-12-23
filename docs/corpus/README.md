# Corpus de referência

Versão 0.2, semente, 23/12/2026. Issue #18.

**Ainda não serve para medir o sistema.** É um conjunto prata: os rótulos foram
propostos por um modelo. O trecho de cada fonte foi conferido na página oficial,
o que mostra que a citação existe, não que o rótulo está certo.

A referência independente vem de checagens publicadas por equipes humanas, não do
operador. Hoje, 4 dos 12 casos têm alguma, e só o `dev-02` tem uma checagem da
mesma alegação. No conjunto de avaliação, é 1 de 6.

## Arquivos

- [`desenvolvimento.jsonl`](desenvolvimento.jsonl): 6 casos, para construir e ajustar.
- [`avaliacao.jsonl`](avaliacao.jsonl): 6 casos, só para medir.

## Cobertura declarada

Um caso por categoria em cada conjunto: verdadeira, falsa, contextual, antiga,
opinião e evidência insuficiente.

Fora da cobertura: números e estatísticas, saúde, ciência, fatos do dia a dia,
links, imagens, mensagens com várias alegações, fontes em conflito e mensagens
reais. Todas as alegações foram redigidas aqui. Quase todas se resolvem com texto
legal ou nota oficial. O resultado nestes casos não diz como o sistema se sai no
que circula.

## Campos

`id`, `conjunto`, `categoria`, `alegacao`, `origem_da_alegacao`,
`data_de_referencia`, `verificavel`, `conclusao_esperada`, `criterio`, `fontes`
(`titulo`, `url`, `data_da_fonte`, `consultada_em`, `sustenta`), `limites`,
`busca`, `trecho_conferido_em`, `referencia_externa` (`organizacao`, `titulo`, `url`,
`data`, `veredito`, `cobre`), `versao`.

As conclusões são as do [contrato](../contrato-de-resposta.md). Opinião tem
`verificavel: false` e `conclusao_esperada: null`.

## Regras de rotulagem

1. O rótulo vale na `data_de_referencia`. Fonte publicada depois dela não conta.
2. `confirmado` e `contradito` exigem fonte aberta que sustente a frase.
3. `enganoso_por_contexto` exige apontar o trecho verdadeiro e o que foi omitido
   ou não se segue.
4. `inconclusivo` registra a busca. Ausência de resultado não vira `contradito`.
5. Alegação que já foi verdadeira é rotulada pela data de referência, e o critério
   diz o que mudou.
6. `referencia_externa` diz o que a checagem cobre. Só conta como rótulo
   independente quando avalia a mesma alegação.
7. Correção de um caso cria nova `versao`; o histórico fica no Git.

## Separação dos conjuntos

- Nenhuma alegação se repete entre os dois.
- Ajustes de modelo, instrução ou regra usam só o desenvolvimento.
- Um erro visto na avaliação e usado para ajustar o sistema move o caso para o
  desenvolvimento.
- Limite: os dois conjuntos usam a Constituição e emendas. A separação é por
  alegação, não por fonte nem por tempo.
- Limite: o repositório é público. Um sistema com acesso à web pode achar o
  gabarito. Onde guardar a avaliação é decisão pendente.

## Antes de usar para medir

1. Montar a avaliação com alegações que circularam e já têm veredito publicado por
   checadores, registrando data, veredito e divergência com o nosso rótulo.
2. Conferir cada veredito externo na fonte primária.
3. Guardar cópia arquivada de cada fonte.
4. Decidir onde fica o conjunto de avaliação.
