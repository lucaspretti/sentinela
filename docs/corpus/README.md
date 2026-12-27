# Corpus de referência

Versão 0.10, 25/12/2026. Issues #18, #24, #51, #61 e #78.

O conjunto de avaliação passou a ter **alegações reais, com veredito publicado por
agências de checagem**. O rótulo vem da agência, não de um modelo nem do operador.
O modelo escolheu os casos pela regra abaixo, normalizou as frases e conferiu os
vereditos em fontes primárias.

Serve para um primeiro teste offline. É pequeno demais para afirmar uma taxa de
acerto: com 48 casos, acertar 80% é compatível com um valor real entre 67% e 89%
(intervalo de Wilson de 95%). Comparar dois sistemas com amostra pequena também
costuma falhar ([Card et al., 2020](https://arxiv.org/abs/2010.06595)).

## Arquivos

- [`desenvolvimento.jsonl`](desenvolvimento.jsonl): 39 casos redigidos aqui, para
  construir e ajustar. Continuam sendo um conjunto prata, com rótulo proposto por
  um modelo. Os casos `dev-07` a `dev-12` eram `eval-01` a `eval-06`. Os casos `dev-13`
  a `dev-20` são alegações novas, a partir dos padrões de erro achados na #24. Os casos `dev-21` a `dev-25` são da
  conferência de datas (#61): quatro em que "depois da eleição" é verdade e um de notícia velha. Os casos `dev-26` a
  `dev-39` são da [#80](https://github.com/lucaspretti/sentinela/issues/80): em sete a fonte só mostra que falta prova (`inconclusivo`), e em sete ela mostra o contrário, tem a lista completa
  ou é o órgão que responde pelo assunto (`contradito`).
- [`avaliacao.jsonl`](avaliacao.jsonl): 50 alegações reais, só para medir. Entram na
  medida 48. Já foi lido e usado para consertar o núcleo: não serve mais como prova.
- [`reserva.jsonl`](reserva.jsonl): 55 alegações reais que o sistema ainda não viu. Entram na
  medida 54. **Está lacrado:** ver a seção "Conjunto reserva".
- [`whatsapp.jsonl`](whatsapp.jsonl): 24 fatos, cada um escrito de dois jeitos, para medir com a busca de verdade (#78).
  Já foram usados: não são mais novos.
  Ver a seção "Frases no jeito do WhatsApp".
- [`whatsapp-2.jsonl`](whatsapp-2.jsonl): outros 24 fatos, com o mesmo método, para uma segunda rodada com mensagens novas (#115).
  Ver a seção "Segunda rodada de mensagens".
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
   `agencialupa.org`, `lupa.uol.com.br`, `aosfatos.org`, `projetocomprova.com.br` e
   `apublica.org`.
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
| 3 | 24/12/2026 | Nenhuma resposta nova. As respostas dos usos 1 e 2 foram lidas pelo Qwen4, para provar o segundo leitor: casos pares para ajustar a instrução dele, ímpares para a prova ([regras](https://github.com/lucaspretti/sentinela/issues/55#issuecomment-8031330914)) | [`avaliacao.md`](../avaliacao.md), seção 12 |
| 4 | 24/12/2026 | Nenhuma resposta nova. As respostas guardadas passaram, só com código, pela conferência de datas, para contar o que ela marca ([regras](https://github.com/lucaspretti/sentinela/issues/61)) | [`avaliacao.md`](../avaliacao.md), seção 14 |

As respostas foram lidas uma a uma, e o núcleo foi ajustado depois disso. Nenhum número novo neste conjunto será
independente, e isso precisa ser dito ao lado dele. Para estimar o acerto de novo são precisos casos novos.

### O que não cobre

Opinião (só no desenvolvimento), links, imagens, áudios, vídeos, várias alegações numa
mensagem e etiquetas de exagero. Quase tudo é de 2026, com muita eleição. Nas mensagens
de WhatsApp não há nenhuma verdadeira: agências escolhem o que checar, e quase sempre é
o que parece falso. A proporção de falsos não descreve o que circula.

## Frases no jeito do WhatsApp

Feito para uma pergunta: o sistema aguenta uma frase que nunca viu, escrita do jeito que chega? Cada caso tem a frase limpa
(`alegacao`) e a mesma alegação como alguém mandaria num grupo (`mensagem`). O método está na [#78](https://github.com/lucaspretti/sentinela/issues/78).

| Conclusão esperada | Casos | De onde veio a frase |
|---|---|---|
| `contradito` | 10 | Boatos que circularam, achados no Boatos.org |
| `enganoso_por_contexto` | 3 | Dois boatos que circularam, achados no Boatos.org, e uma notícia da Agência Brasil |
| `confirmado` | 7 | Notícias de dezembro de 2026 da Agência Brasil |
| `inconclusivo` | 4 | Um boato real e três frases redigidas aqui |

- **Sorteio:** a lista de postagens do Boatos.org desde 19/07/2026 e a de notícias da Agência Brasil de dezembro foram embaralhadas (sementes
  75 e 78) e percorridas em ordem. O Boatos.org só serviu para achar a frase. O rótulo sai da fonte aberta, e não do veredito dele.
- **Ficou fora, nos boatos:** conduta de pessoa, campanha, crime, previsão, golpe de compra, o que depende de imagem, áudio ou vídeo, o que não é
  do Brasil, o que não tem fonte que abra e resolva, e o que já está em outro conjunto. Contra o reserva, quem comparou foi um programa, que
  só mostra a frase nova que repete: ninguém leu o reserva. Três boatos saíram por isso.
- **Ficou fora, nas notícias:** o mesmo, mais notícia só local, aviso de serviço, julgamento em andamento e opinião.
- **Fonte:** é oficial, menos em três casos. Em `zap-12` é a empresa que faz o levantamento, em `zap-06`, o conselho dos médicos, e em `zap-21`, uma
  empresa de meteorologia.
- **Segunda leitura:** outro modelo leu a frase e as páginas de 21 casos, sem ver a resposta esperada. As 21 leituras caíram numa
  conclusão aceita, e 19 na principal. Os outros três casos não têm página para ler.
- **Mensagem:** um modelo que não conhecia o sistema nem a resposta escreveu as 24. A primeira versão repetia as palavras da frase limpa e
  foi refeita antes de qualquer medição. Não são mensagens reais: imitam o jeito, e nenhuma foi copiada.

**Uso:** medidas uma vez em 25/12/2026, nos dois jeitos, com o Gemini 4 Neon ([resultado](../avaliacao.md#20-frases-novas-no-jeito-do-whatsapp)). As
respostas foram lidas. Estas frases deixaram de ser novas: servem para consertar, e um número novo nelas não é independente.

**Correção depois da medição:** a `zap-20` esperava `confirmado`, só pela notícia. A página do Ministério da Saúde diz que o número é dos idosos e das
gestantes hospitalizados, e a resposta esperada passou a `enganoso_por_contexto`. O resultado mostra a conta com a versão antiga e com a nova. Lição: quando a
notícia repete um dado de órgão público, a resposta esperada sai da página do órgão.

## Segunda rodada de mensagens

As 24 mensagens de cima já serviram para consertar. Estas, `zap-25` a `zap-48`, são novas, para achar erros que os testes ainda não conhecem
([#115](https://github.com/lucaspretti/sentinela/issues/115)). O método é o da rodada anterior, e só o que mudou está aqui.

| Conclusão esperada | Casos | De onde veio a frase |
|---|---|---|
| `contradito` | 10 | Boatos que circularam, achados no Boatos.org |
| `enganoso_por_contexto` | 2 | Boatos que circularam, achados no Boatos.org |
| `confirmado` | 8 | Notícias de dezembro de 2026 da Agência Brasil |
| `inconclusivo` | 4 | Um boato real e três frases redigidas aqui |

- **Sorteio:** a lista do Boatos.org continua de onde a rodada anterior parou, mais as postagens de 25 a 27/12/2026. Quando ela acabou, entraram as 200
  postagens de 25/05 a 18/07/2026, embaralhadas (semente 115). As notícias são as novas da Agência Brasil (semente 113) e, depois, as que sobraram da
  lista anterior.
- **Ficou fora:** os mesmos tipos de antes. Cinco boatos saíram por repetir ou quase repetir outro conjunto. Outros, como o do radar que empurra nuvem,
  o do confisco da poupança e o da volta do DPVAT, saíram porque nenhuma página que abre resolve a frase na data de hoje.
- **Só um jeito:** só a mensagem (`zap`) é medida. A frase limpa (`alegacao`) fica para a conferência e para quem ler o resultado.
- **Fonte:** a de `zap-25`, `zap-26`, `zap-28`, `zap-34`, `zap-35` e `zap-36` é a imprensa, sozinha ou com a confederação de futebol, porque não se achou
  página oficial que abra. As outras têm página oficial, da Agência Brasil ou do instituto que fez o estudo.
- **Segunda leitura:** outro modelo leu a frase e as páginas de 21 casos, sem ver a resposta esperada. As 21 leituras caíram numa conclusão aceita, e
  18 na principal. Os outros três não têm página para ler. Foi essa leitura que derrubou a poupança e o DPVAT e pediu fonte melhor para `zap-33`.
- **Mensagem:** um modelo que não conhecia o sistema nem a resposta escreveu as 24. Uma foi refeita antes de medir, porque dizia mais que a frase.
- **Uso:** medidas uma vez, em 27/12/2026, com o Gemini 4 Neon ([seção 31](../avaliacao.md#31-mais-24-mensagens-novas)). Deixaram de ser novas: agora servem
  para consertar.

## Conjunto reserva

Feito para a próxima medição que precise valer como prova: comparar modelos (#19) ou decidir se o núcleo avança (#24).
O sistema **não rodou** neste conjunto.

| Conclusão esperada | Na medida |
|---|---|
| `confirmado` | 15 |
| `contradito` | 15 |
| `enganoso_por_contexto` | 14 |
| `inconclusivo` | 10 |

Por agência: Lupa 33, Aos Fatos 12, Truco (Agência Pública) 10. As 45 primeiras são de 2026; as do Truco, de 2017 e
2018. Responder sempre a mesma coisa acertaria no máximo 15 dos 54.

### O lacre

1. Antes de rodar, publicar o protocolo numa issue. O programa `experimentos/medir.py` recusa este conjunto sem o endereço dele.
2. O núcleo não muda entre a publicação do protocolo e o fim da medição.
3. Quem ler as respostas e ajustar qualquer coisa gasta o conjunto: ele passa a valer como o de avaliação vale hoje.
4. Cada uso entra na tabela "Usos do conjunto".

**Descuido de 24/12/2026.** Na [#61](https://github.com/lucaspretti/sentinela/issues/61#issuecomment-8036668843), um comando de conferência
percorreu os três conjuntos e mostrou a quem escreve o núcleo duas alegações deste, `res-44` e `res-50`. O sistema não rodou nelas, e
nenhuma regra saiu delas. O lacre continua, mas a próxima medição precisa dar o resultado também sem as duas.

**Descuido de 26/12/2026.** Na [#80](https://github.com/lucaspretti/sentinela/issues/80), uma busca por um número em `docs/` mostrou a quem escreve o núcleo a linha inteira
da `res-47`, com a resposta esperada. A regra nova já estava escrita e gravada, o sistema não rodou nela, e nada foi mudado por causa dela.
A próxima medição precisa dar o resultado também sem as três. Busca em `docs/corpus/` leva `--exclude=reserva.jsonl`.

### Como foi montado

A regra foi [publicada antes de ler as frases](https://github.com/lucaspretti/sentinela/issues/51), com a mesma origem e a
mesma ordem sorteada do conjunto anterior, a partir de onde ela parou.

| Origem | Lidas agora | Entraram |
|---|---|---|
| Lupa, Verdadeiro | 62 | 15 |
| Lupa, Falso | 30 | 7 |
| Lupa, Falta contexto | 32 | 11 |
| Aos Fatos, Falso, em ordem sorteada (semente 24) | 77 | 8 |
| Aos Fatos, Não é bem assim, todas | 29 | 4 |
| Truco, Impossível provar, todas as de 2016 a 2018 que o site lista | 23 | 10 |

Saiu o mesmo que saía antes: conduta de pessoa, campanha, crime, previsão, frase que não se sustenta sozinha, o que
depende de imagem e o que não trata do Brasil. Saíram também as repetidas e 33 frases para as quais não achei fonte que
abrisse e resolvesse a questão. No máximo três falas por pessoa em cada etiqueta.

### O que mudou na regra pelo caminho

- **Nenhuma checagem nova coletada na Lupa nem no Aos Fatos.** As regras dos dois sites para programas recusam os robôs da Anthropic,
  e quem monta o conjunto é um modelo dela. Foram usadas só as páginas baixadas antes, como referência e com link. Por
  isso as inconclusivas vêm do Truco ([aviso](https://github.com/lucaspretti/sentinela/issues/51#issuecomment-8028629766)).
- **"Falta contexto" aceita também `contradito`,** como já valia para o Aos Fatos e o Comprova. A segunda leitura, que não
  via o rótulo, respondeu `contradito` em 8 dos 11 casos. A mudança é anterior a qualquer resposta do sistema.
- **Cinco casos saíram porque a fonte não bastava para responder.** Quatro deram lugar aos seguintes da ordem, e um ficou
  sem substituto. Outros dois ganharam fonte melhor, e uma frase foi ajustada ao que a agência avaliou.

### Segunda leitura, sem ver o rótulo

Outro modelo, da mesma família do que montou o conjunto (Claude), recebeu só a frase, a data e o texto da fonte. Pode
errar do mesmo jeito que ele. As respostas finais estão em
[`segunda-leitura.jsonl`](../../experimentos/resultados/segunda-leitura.jsonl).

- **Na primeira passada concordou em 45 de 56,** já com a regra nova de "Falta contexto". Sem ela, 37 de 56.
- **Depois das trocas, 52 de 54.** Este número é alto por construção: os casos em que a leitura divergiu por falta de
  fonte saíram. Não é uma medida independente de acordo.
- As duas divergências que ficaram (`res-02` e `res-06`) são entre `inconclusivo` e `enganoso_por_contexto`.
- Contando só o rótulo principal, sem as alternativas aceitas, são 41 de 54. **Relate os dois números:** a diferença entre
  falso e enganoso é a parte menos firme deste conjunto.

### Limites

- **54 casos continuam poucos.** Com 15 por conclusão, acertar 12 é compatível com algo entre 55% e 93%.
- **O modelo pode ter visto as checagens no treino,** sobretudo as dez do Truco. Relate essas à parte.
- **Todas as inconclusivas são antigas e de outra agência.** Um acerto ali pode vir do estilo ou da época, não da dúvida.
- **Em cinco falsas a fonte é um desmentido oficial** (`res-13`, `res-16`, `res-38`, `res-44` e `res-46`). São mais fáceis.
- **Quem montou já conhece as frases,** embora não as respostas do sistema. Por isso vale o lacre.
- Em 10 casos a fonte cobre só parte da frase (`parcial`). Um ficou fora da medida, porque a fonte sustenta a frase que a
  agência criticou (`res-27`).
- Quatro páginas do IBGE foram lidas e, no mesmo dia, passaram a recusar programas. O texto guardado é o da primeira leitura.
- As fontes não têm cópia arquivada (`copia_arquivada: null`).

## Campos

Comuns: `id`, `conjunto`, `categoria`, `alegacao`, `origem_da_alegacao`,
`data_de_referencia`, `verificavel`, `conclusao_esperada`, `criterio`, `fontes`
(`titulo`, `url`, `data_da_fonte`, `consultada_em`, `sustenta`), `limites`, `busca`,
`trecho_conferido_em`, `referencia_externa` (`organizacao`, `titulo`, `url`, `data`,
`veredito`, `cobre`), `versao`.

Em `whatsapp.jsonl`: `mensagem`, a mesma alegação no jeito em que chega, e `conclusoes_aceitas`.

Só na avaliação e na reserva: `mapeamento`, `conferencia`,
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

- Nenhuma alegação se repete entre os quatro. `tests/test_corpus.py` confere a reserva e o `whatsapp` contra os outros.
- O `whatsapp` tem assuntos em comum com o desenvolvimento, com outra alegação: `zap-03` fala da mesma emenda de `dev-10`, `dev-12`,
  `dev-15` e `dev-23`.
- Ajustes de modelo, instrução ou regra usam só o desenvolvimento.
- Limite: algumas fontes aparecem em mais de um, com alegações diferentes: a Constituição, em outros artigos; o anuário de
  segurança (`dev-14`); e as páginas de `dev-16` a `dev-22`, `dev-24` e `dev-25`, que também são de `eval-w01`, `eval-w04`,
  `eval-w08`, `eval-r13` e `eval-r29`. A reserva repete quatro fontes: a Constituição, o anuário de 2026, a Lei
  Antifacção e a página do MDS sobre os R$ 691.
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
