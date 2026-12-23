# Corpus de referência

Versão 0.6, 23/12/2026. Issues #18 e #24.

O conjunto de avaliação passou a ter **alegações reais, com veredito publicado por
agências de checagem**. O rótulo vem da agência, não de um modelo nem do operador.
O modelo escolheu os casos pela regra abaixo, normalizou as frases e conferiu os
vereditos em fontes primárias.

Serve para um primeiro teste offline. É pequeno demais para afirmar uma taxa de
acerto: com 48 casos, acertar 80% é compatível com um valor real entre 67% e 89%
(intervalo de Wilson de 95%). Comparar dois sistemas com amostra pequena também
costuma falhar ([Card et al., 2020](https://arxiv.org/abs/2010.06595)).

## Arquivos

- [`desenvolvimento.jsonl`](desenvolvimento.jsonl): 20 casos redigidos aqui, para
  construir e ajustar. Continuam sendo um conjunto prata, com rótulo proposto por
  um modelo. Os casos `dev-07` a `dev-12` eram `eval-01` a `eval-06`. Os casos `dev-13`
  a `dev-20` são alegações novas, a partir dos padrões de erro achados na #24.
- [`avaliacao.jsonl`](avaliacao.jsonl): 50 alegações reais, só para medir. Entram na
  medida 48.
- [`adversarial.jsonl`](adversarial.jsonl): 41 testes de ataque, correção e parada (#20).
  São inventados e não entram na medida de acerto. Os 32 estruturais rodam em
  `tests/test_adversarial.py` (#21). Uso em
  [`../seguranca-e-privacidade.md`](../seguranca-e-privacidade.md), seção 8.

## Conjunto de avaliação

| Conclusão esperada | Na medida |
|---|---|
| `confirmado` | 5 |
| `contradito` | 29 |
| `enganoso_por_contexto` | 9 |
| `inconclusivo` | 5 |

Por agência: Lupa 23, Aos Fatos 21, Comprova 6. Circularam no WhatsApp, segundo a
agência: 22 (`circulou_no_whatsapp`).

**Desequilíbrio:** um sistema que respondesse sempre "Falso" acertaria 32 dos 48 (67%).
Por isso a média geral não serve como resultado. Relate o acerto de cada conclusão e a
média simples das quatro.

### Como os casos foram escolhidos

- **Lupa:** 337 falas checadas em 26 páginas de 2026. Ordem sorteada em cada
  etiqueta (semente 18), com no máximo duas falas por pessoa em cada uma. Percorridas
  66 falas; 23 entraram e 43 saíram: 22 por tratar da conduta de pessoa, campanha ou
  crime, 7 fora do recorte documental brasileiro, 6 por não se sustentar sozinhas,
  serem figuradas ou previsões, 8 repetidas ou acima do limite por pessoa.
- **Aos Fatos e Comprova, `eval-r24` a `eval-r30`:** postagens tiradas de buscas nos
  sites. Não houve sorteio.
- **WhatsApp, `eval-w01` a `eval-w20`:** foram lidas as 548 checagens do Aos Fatos
  listadas em 2026 e 195 do Comprova, quase todas de 2022 a 2026. Um filtro de texto
  achou 78 que dizem ter circulado no WhatsApp (69 e 9); outras podem ter escapado.
  Uma já estava no conjunto. Das outras 77, entraram **todas** as 20 que passaram nos
  critérios. Saíram 57: 27 sobre conduta ou fala de pessoa e crime, 23 que dependem de
  imagem, áudio ou vídeo, 4 fora do recorte documental brasileiro, 2 previsões e 1 sem
  veredito.
- A semente e o limite por pessoa foram fixados antes de ver as falas. Os critérios
  de exclusão foram escritos depois de ver as frases e antes de ler as explicações. Para
  o WhatsApp valeram os mesmos, mais o de não depender de imagem, áudio ou vídeo.
- Falas por pessoa: Lula 7, Zema 5, Flávio Bolsonaro 4, Renan Santos 3, Caiado 2,
  Cury 1, Haddad 1. Nomes só aparecem quando fazem parte da alegação.

### Do veredito da agência para a nossa conclusão

| Agência e etiqueta | Conclusão aceita | Mapeamento |
|---|---|---|
| Lupa, Verdadeiro | `confirmado` | direto |
| Lupa, Aos Fatos e Comprova, Falso | `contradito` | direto |
| Lupa, Insustentável | `inconclusivo` | direto |
| Lupa, Falta contexto | `enganoso_por_contexto` | aproximado |
| Aos Fatos, Não é bem assim | `enganoso_por_contexto` ou `contradito` | aproximado |
| Comprova, Enganoso | `enganoso_por_contexto` ou `contradito` | aproximado |
| Lupa, Exagerado, Subestimado e Contraditório | nenhuma | fora desta versão |

Os 9 casos de mapeamento aproximado devem ser relatados à parte.

### Conferência na fonte primária

| `conferencia` | Casos | Significado |
|---|---|---|
| `confirma` | 32 | A fonte aberta sustenta o veredito |
| `parcial` | 15 | Sustenta uma parte; o resto vem só da agência |
| `nao_conferida` | 1 | Nenhuma fonte primária aberta |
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

### Usos do conjunto

| Uso | Data | Configuração | Resultado |
|---|---|---|---|
| 1 | 23/12/2026 | Qwen4 local, raciocínio baixo, instruções v5, fontes na mão ([protocolo](https://github.com/lucaspretti/sentinela/issues/24#issuecomment-8009197802)) | [`avaliacao.md`](../avaliacao.md) |
| 2 | 23/12/2026 | O mesmo modelo e as mesmas fontes, instruções v6, depois dos consertos da #21 ([aviso](https://github.com/lucaspretti/sentinela/issues/24#issuecomment-8011342411)). **Não é independente** | [`avaliacao.md`](../avaliacao.md), seção 11 |

As respostas foram lidas uma a uma, e o núcleo foi ajustado depois disso. Nenhum número novo neste conjunto será
independente, e isso precisa ser dito ao lado dele. Para estimar o acerto de novo são precisos casos novos.

### O que não cobre

Opinião (só no desenvolvimento), links, imagens, áudios, vídeos, várias alegações numa
mensagem e etiquetas de exagero. Quase tudo é de 2026, com muita eleição. Nas mensagens
de WhatsApp não há nenhuma verdadeira: agências escolhem o que checar, e quase sempre é
o que parece falso. A proporção de falsos não descreve o que circula.

## Campos

Comuns: `id`, `conjunto`, `categoria`, `alegacao`, `origem_da_alegacao`,
`data_de_referencia`, `verificavel`, `conclusao_esperada`, `criterio`, `fontes`
(`titulo`, `url`, `data_da_fonte`, `consultada_em`, `sustenta`), `limites`, `busca`,
`trecho_conferido_em`, `referencia_externa` (`organizacao`, `titulo`, `url`, `data`,
`veredito`, `cobre`), `versao`.

Só na avaliação: `conclusoes_aceitas`, `mapeamento`, `conferencia`,
`entra_na_medida`, `circulou_no_whatsapp`. Nela, `fontes` e `referencia_externa` têm
também `copia_arquivada`, o endereço de uma cópia no Internet Archive, ou `null`. Em
casos que mudaram de conjunto: `id_anterior`.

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
- Limite: algumas fontes aparecem nos dois, com alegações diferentes: a Constituição, em outros artigos; o anuário de
  segurança (`dev-14`); e as páginas de `dev-16` a `dev-20`, que também são de `eval-w08`,
  `eval-r13`, `eval-w01` e `eval-r29`.
- **Decisão do operador (23/12/2026):** o gabarito fica neste repositório público. Os
  vereditos já estão publicados nos sites das agências.
- Limite aceito: o gabarito pode ser achado ou entrar em treino de modelos. As regras
  1 e 4 do teste reduzem o problema, não o eliminam; casos novos precisam entrar com
  o tempo.

## O que falta

1. Achar mensagens de WhatsApp verdadeiras ou inconclusivas já checadas, para reduzir o
   desequilíbrio.
2. Fechar o caso sem fonte primária (`eval-w18`) e os 15 parciais.
3. Arquivar as 11 fontes primárias que estão em `null`, de 50. As três consultas à API do
   Banco Central não foram enviadas. As outras oito, sete de tribunais brasileiros e uma da
   SEC, foram pedidas e o Internet Archive não devolveu cópia. As 44 checagens têm cópia, e
   em todas o título confere com o do corpus. As 39 cópias de fontes abrem.
