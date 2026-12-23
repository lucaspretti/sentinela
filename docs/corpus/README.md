# Corpus de referência

Versão 0.3, 23/12/2026. Issue #18.

O conjunto de avaliação passou a ter **alegações reais, com veredito publicado por
agências de checagem**. O rótulo vem da agência, não de um modelo nem do operador.
O modelo escolheu os casos pela regra abaixo, normalizou as frases e conferiu os
vereditos em fontes primárias.

Serve para um primeiro teste offline. É pequeno demais para afirmar uma taxa de
acerto: com 28 casos, acertar 80% é compatível com um valor real entre 62% e 91%
(intervalo de Wilson de 95%). Comparar dois sistemas com amostra pequena também
costuma falhar ([Card et al., 2020](https://arxiv.org/abs/2010.06595)).

## Arquivos

- [`desenvolvimento.jsonl`](desenvolvimento.jsonl): 12 casos redigidos aqui, para
  construir e ajustar. Continuam sendo um conjunto prata, com rótulo proposto por
  um modelo. Os casos `dev-07` a `dev-12` eram `eval-01` a `eval-06`.
- [`avaliacao.jsonl`](avaliacao.jsonl): 30 alegações reais, só para medir. Entram na
  medida 28.

## Conjunto de avaliação

| Conclusão esperada | Na medida |
|---|---|
| `confirmado` | 5 |
| `contradito` | 10 |
| `enganoso_por_contexto` | 8 |
| `inconclusivo` | 5 |

Por agência: Lupa 23, Aos Fatos 4, Comprova 3.

### Como os casos foram escolhidos

- **Lupa:** 337 falas checadas em 26 páginas de 2026. Ordem sorteada em cada
  etiqueta (semente 18), com no máximo duas falas por pessoa em cada uma. Percorridas
  66 falas; 23 entraram e 43 saíram: 22 por tratar da conduta de pessoa, campanha ou
  crime, 7 fora do recorte documental brasileiro, 6 por não se sustentar sozinhas,
  serem figuradas ou previsões, 8 repetidas ou acima do limite por pessoa.
- **Aos Fatos e Comprova:** postagens que circularam, tiradas de buscas nos sites.
  Não houve sorteio.
- A semente e o limite por pessoa foram fixados antes de ver as falas. Os critérios
  de exclusão foram escritos depois de ver as frases e antes de ler as explicações.
- Falas por pessoa: Lula 7, Zema 5, Flávio Bolsonaro 4, Renan Santos 3, Caiado 2,
  Cury 1, Haddad 1. O registro não traz nomes, só o link.

### Do veredito da agência para a nossa conclusão

| Agência e etiqueta | Conclusão aceita | Mapeamento |
|---|---|---|
| Lupa, Verdadeiro | `confirmado` | direto |
| Lupa, Aos Fatos e Comprova, Falso | `contradito` | direto |
| Lupa, Insustentável | `inconclusivo` | direto |
| Lupa, Falta contexto | `enganoso_por_contexto` | aproximado |
| Comprova, Enganoso | `enganoso_por_contexto` ou `contradito` | aproximado |
| Lupa, Exagerado, Subestimado e Contraditório | nenhuma | fora desta versão |

Os 8 casos de mapeamento aproximado devem ser relatados à parte.

### Conferência na fonte primária

| `conferencia` | Casos | Significado |
|---|---|---|
| `confirma` | 18 | A fonte aberta sustenta o veredito |
| `parcial` | 8 | Sustenta uma parte; o resto vem só da agência |
| `nao_conferida` | 2 | Nenhuma fonte primária aberta |
| `contesta` | 2 | A fonte dá motivo para discordar; fora da medida |

Os contestados são `eval-r01` (mortes violentas não são só homicídios) e `eval-r08`
(a lei nova da saída temporária não alcança, em decisões citadas, crimes antigos).

### Regras para rodar o teste

1. Bloquear na busca os lugares em que o veredito está publicado: este repositório
   (`github.com/lucaspretti/sentinela`) e os sites de checagem, no mínimo
   `agencialupa.org`, `lupa.uol.com.br`, `aosfatos.org` e `projetocomprova.com.br`.
2. Usar só fontes até a `data_de_referencia`.
3. Acerto é estar em `conclusoes_aceitas`. Relatar por conclusão, não só a média.
4. Relatar à parte os casos anteriores ao corte de treino do modelo testado: ele pode
   ter visto a checagem. Bloquear a busca não resolve isso.
5. Registrar quantas vezes o conjunto foi usado. Caso usado para ajuste passa para o
   desenvolvimento.

### O que não cobre

Opinião e alegação antiga (só no desenvolvimento), links, imagens, várias alegações
numa mensagem e etiquetas de exagero. Há muito debate eleitoral de 2026 e pouco
WhatsApp. Agências escolhem o que checar, então a proporção de falsos não descreve o
que circula.

## Campos

Comuns: `id`, `conjunto`, `categoria`, `alegacao`, `origem_da_alegacao`,
`data_de_referencia`, `verificavel`, `conclusao_esperada`, `criterio`, `fontes`
(`titulo`, `url`, `data_da_fonte`, `consultada_em`, `sustenta`), `limites`, `busca`,
`trecho_conferido_em`, `referencia_externa` (`organizacao`, `titulo`, `url`, `data`,
`veredito`, `cobre`), `versao`.

Só na avaliação: `conclusoes_aceitas`, `mapeamento`, `conferencia`,
`entra_na_medida`. Em casos que mudaram de conjunto: `id_anterior`.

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
- Limite: a Constituição aparece como fonte nos dois, em artigos diferentes.
- **Decisão do operador (23/12/2026):** o gabarito fica neste repositório público. Os
  vereditos já estão publicados nos sites das agências.
- Limite aceito: o gabarito pode ser achado ou entrar em treino de modelos. As regras
  1 e 4 do teste reduzem o problema, não o eliminam; casos novos precisam entrar com
  o tempo.

## O que falta

1. Ampliar, com mais postagens de WhatsApp e mais de uma agência por etiqueta.
2. Fechar os 2 casos sem fonte primária e os 8 parciais.
3. Guardar cópia arquivada de cada fonte.
