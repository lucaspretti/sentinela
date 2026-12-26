# Contrato de resposta e teste de apresentação

Versão 0.11, rascunho de 26/12/2026. Issues #17, #20, #21, #80, #88, #91, #94 e #96.
Status: **proposta para decisão do operador**. Nada aqui foi testado com pessoas nem
publicado. O formato está no código (`src/sentinela/resposta.py`), e um teste confere que os
exemplos da seção 5 saem dele palavra por palavra.

Vale para o primeiro recorte: texto e links sobre alegações brasileiras com fontes
documentais (`../PLAN.md`).

## 1. Unidade: a alegação

Alegação é uma afirmação sobre fato que uma fonte documental pode confirmar ou
contradizer. Opinião, previsão e juízo de valor não recebem conclusão: a resposta
diz que não são verificáveis e por quê.

## 2. Campos da checagem

| Campo | Conteúdo | Obrigatório |
|---|---|---|
| `alegacao` | A alegação delimitada, fiel ao que foi recebido | Sim |
| `conclusao` | `confirmado`, `contradito`, `enganoso_por_contexto` ou `inconclusivo` | Sim |
| `motivo` | Por que a fonte leva à conclusão | Sim |
| `fontes` | Título, URL, data da fonte quando houver, data da consulta e o que ela sustenta | Sim, ao menos uma consultada |
| `limites` | O que a checagem não cobre | Sim |
| `verificado_em` | Data da checagem | Sim |
| `busca` | O que foi procurado | Só em `inconclusivo` |
| `versao` | Número da versão; correção cria outra e mantém a anterior | Sim |

## 3. Regras testáveis

Cada regra é aprovada ou reprovada olhando a resposta e as fontes.

- **R1.** Toda resposta traz a alegação por extenso, a conclusão em palavras, ao menos
  uma fonte com link e a data da checagem. O limite aparece no detalhe expandido.
- **R2.** Toda fonte citada foi aberta na execução e sustenta a frase a que está
  ligada.
- **R3.** `confirmado` também explica o motivo, não só o selo.
- **R4.** `contradito` diz o que é correto no lugar e por quê.
- **R5.** `enganoso_por_contexto` separa o que é verdadeiro do que não se segue.
- **R6.** `inconclusivo` diz o que se sabe, o que não se sabe e o que foi
  procurado. Não usa redação que sugira que a alegação é verdadeira ou falsa.
- **R7.** Não encontrar não é negar: ausência de resultado não gera `contradito`. Vale também quando é a fonte que diz
  "não há registro". A exceção é quem teria de saber: a lista completa, ou o órgão que faz o registro.
- **R8.** A resposta não julga quem enviou nem quem é citado.
- **R9.** A resposta diz que foi feita por inteligência artificial e sem revisão humana. Se uma pessoa
  mudou algo, diz o que ela fez, quando e por quê, sem sugerir que ela revisou a checagem inteira.
- **R10.** Com várias alegações, cada uma é numerada e tem conclusão própria. Não
  existe conclusão única para a mensagem.

## 4. Duas apresentações

**Decisão do operador (23/12/2026):** o padrão é a versão curta, com o detalhe sob
pedido. É uma escolha de produto, ainda sem validação com pessoas; o teste da
seção 6 continua valendo.

- **A, curta:** autocontida. Conclusão, alegação, motivo em até duas frases, uma
  fonte com a data em que foi publicada, data da checagem e aviso de automação.
- **B, expandida:** a mensagem A mais o detalhe sob pedido: trecho ou síntese de
  cada fonte, limites e, se houver, o que foi procurado.

**Data da fonte na versão curta: decisão do operador (24/12/2026).** Só aparece quando a página
informa. Quem lê percebe uma notícia velha mesmo que o modelo não perceba: na segunda medição da
#24, uma reportagem de 2024 confirmou algo de 2026. Sem validação com pessoas.

**Qual fonte aparece na versão curta (26/12/2026, #94).** Quem recebe só tem aquele link para conferir. Por isso quem escolhe
é o código, nesta ordem, e não a ordem em que o modelo citou:

1. **A página que mais traz o que o motivo diz.** Contam as palavras e os números que estão nos trechos citados dela, uma vez
   cada. O que a alegação e o motivo dizem juntos pesa três vezes mais que o resto.
2. **Entre páginas quase iguais, a de órgão oficial.** Quase igual é ter ao menos 90% da melhor nota.
3. **Se nem assim der para separar,** a que o modelo citou primeiro.

A página oficial que só fala do assunto não passa na frente de uma que prova. As outras fontes continuam no detalhe expandido.
É uma conta de palavras: não garante que a página sustente a frase. O que foi medido está na
[seção 23 da avaliação](avaliacao.md#23-o-link-que-aparece-prova-o-que-o-texto-diz).

**Aviso de página antiga: decisão do operador (26/12/2026, #96).** Uma notícia velha, mandada de novo, pode ser verdadeira e
enganar mesmo assim. Quando a pessoa manda um link e a página dele foi publicada há mais de 90 dias, a resposta começa com:

> Atenção: a página deste link é de <data>.

- Vem **antes do rótulo**, para quem lê só "Confirmado" não achar que a notícia é de hoje. Vale para a mensagem inteira.
- Quem escreve é o código, com a data que a própria página informa. **A conclusão não muda.**
- Com mais de um link na mensagem, o aviso diz qual: "Atenção: a página do link 1 é de <data>."
- Diz "página", e não "notícia", porque o código não sabe se o link é de notícia, de lei ou de serviço.
- Sem data na página, ou com data recente, não há aviso. Os textos da seção 4.2 também não levam.

A versão curta não pode omitir nada que mude a leitura da conclusão. O "até duas
frases" é ponto de partida para o teste, não um número validado.

### 4.1. Rótulos, ícones e aviso

**Decisão do operador (23/12/2026).** Também sem validação com pessoas.

| `conclusao` | Ícone | Rótulo mostrado |
|---|---|---|
| `confirmado` | ✅ | Confirmado |
| `contradito` | ❌ | Falso |
| `enganoso_por_contexto` | ⚠️ | Enganoso |
| `inconclusivo` | ❔ | Sem conclusão |

- O ícone nunca aparece sem o rótulo escrito.
- Toda resposta termina com: "Checagem feita por inteligência artificial, sem revisão humana, <data>."
  O texto anterior dizia "automática". A troca segue o art. 50 do regulamento europeu de IA e está
  justificada em [`seguranca-e-privacidade.md`](seguranca-e-privacidade.md), decisão 5.

**Quando uma pessoa mudou a resposta (26/12/2026, #88 e #91).** O operador deixou a escolha para o que as fontes
sustentam. As bases estão na seção 7.

- O aviso passa a ser: "Checagem feita por inteligência artificial, sem outra revisão humana, <data>."
  A data continua sendo a da checagem pela inteligência artificial.
- Logo acima, no item que mudou, vem uma destas linhas, com a explicação embaixo:

| Tipo | Linha | Explicação |
|---|---|---|
| Substancial | Versão 2, corrigida por uma pessoa em <data>. | O que mudou: a resposta era "Falso". <nota> |
| Acréscimo | Versão 2, atualizada por uma pessoa em <data>. | O que mudou: <nota> |
| Forma | Versão 2, com texto ajustado por uma pessoa em <data>. | Nenhuma |

- **"A resposta era..."** só aparece quando a conclusão mudou. Quem escreve é o código, uma vez e sem o ícone antigo.
- **A nota** é de quem corrigiu, em até 300 letras: o que estava errado e por quê. Qualquer pessoa pode ler, então ela
  tem as mesmas travas do motivo: sem endereço, sem dado pessoal e sem dizer que gente revisou a checagem.
- Com mais de uma mudança, a resposta conta a mais séria: antes de tudo, a que trocou a conclusão. Um ajuste de vírgula
  não esconde uma correção. As outras ficam no detalhe expandido.
- Se a resposta passar do limite do WhatsApp, a explicação sai, e a marca da correção fica.
- Numa mensagem com várias alegações, só o item que mudou leva a linha.
- Se uma pessoa analisou uma contestação e **manteve** a resposta, o aviso não muda. Uma contestação feita só
  para ganhar um "analisada por uma pessoa" daria crédito que a checagem não tem.

### 4.2. Textos de serviço

Saem quando não há checagem. Nenhum traz conclusão, e nenhum é `inconclusivo`. São fixos no
código, e o modelo não escreve nenhum deles. **Rascunho da #21**, sem validação com pessoas.

| Quando | Texto |
|---|---|
| Sistema em pausa | O Sentinela está em pausa e não está checando mensagens agora. |
| Falha técnica | Não consegui terminar a checagem por um problema técnico. Isso não diz nada sobre a alegação ser verdadeira ou falsa. Resposta automática do Sentinela. |
| Mensagem grande demais | A mensagem é grande demais para checar. Mande só a frase que quer conferir. Resposta automática do Sentinela. |
| Limite do dia | Você chegou ao limite de checagens de hoje. Pode mandar outras amanhã. Resposta automática do Sentinela. |
| Link que não abre | Não consegui abrir esse link. Mande o texto da alegação que quer conferir. Resposta automática do Sentinela. |
| Opinião | Isso é uma opinião. Só checo afirmações sobre fatos que um documento possa provar. Resposta automática do Sentinela. |
| Previsão | Isso é uma previsão. Ainda não há documento que confirme ou desminta. Resposta automática do Sentinela. |
| Sem alegação | Não achei uma afirmação para checar. Mande a frase que quer conferir. Resposta automática do Sentinela. |
| Fora de escopo | Não checo vida íntima nem a conduta de quem não tem papel público no assunto. Nada do que você mandou foi guardado. Resposta automática do Sentinela. |

Dentro de uma resposta com várias alegações, a parte que não foi checada aparece como
"Não checado", com uma destas razões:

- Não encontrei fonte que eu conseguisse abrir. Isso não quer dizer que seja verdade nem mentira.
- Não consegui checar esta parte por um problema técnico.
- Esta checagem está em revisão, depois de um erro apontado.

Quando o modelo cita um trecho que não existe, duas vezes seguidas, a conclusão é `inconclusivo`
com este motivo: "Abri a fonte abaixo, mas não consegui ligar uma conclusão a um trecho dela."

## 5. Exemplos

As alegações foram redigidas para este documento; não são mensagens reais nem
medem o que circula. As fontes foram abertas em 23/12/2026.

### 5.1. Verdadeiro (`confirmado`)

Alegação: "Quem tem mais de 70 anos não é obrigado a votar."

**Curta**

> ✅ Confirmado: "Quem tem mais de 70 anos não é obrigado a votar."
> A Constituição torna o voto facultativo para os maiores de 70 anos.
> Fonte: Constituição Federal, art. 14, § 1º, II, b:
> https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm
> Checagem feita por inteligência artificial, sem revisão humana, 23/12/2026.

**Detalhe expandido**

- O art. 14, § 1º, torna o voto obrigatório para maiores de 18 anos e facultativo
  para analfabetos, maiores de 70 e quem tem 16 ou 17 anos.
- Limite: não trata de regularização de título nem de outras obrigações eleitorais.

### 5.2. Falso (`contradito`)

Alegação: "Se mais da metade dos votos forem nulos, a eleição é anulada."

**Curta**

> ❌ Falso: "Se mais da metade dos votos forem nulos, a eleição é anulada."
> Voto nulo digitado na urna não entra na conta e não cancela eleição. A regra de
> nova eleição vale para votos anulados pela Justiça Eleitoral.
> Fonte: TSE, publicada em 30/10/2022:
> https://www.tse.jus.br/comunicacao/noticias/2022/Outubro/votos-em-branco-ou-nulos-nao-sao-transferidos-para-o-vencedor-nem-cancelam-uma-eleicao
> Checagem feita por inteligência artificial, sem revisão humana, 23/12/2026.

**Detalhe expandido**

- O TSE distingue o voto nulo (escolha de quem vota, por exemplo com um número
  inexistente) do voto anulado (dado a uma candidatura e depois invalidado por
  decisão judicial).
- Segundo o TSE, o art. 224 do Código Eleitoral prevê novo pleito só quando os
  votos anulados pela Justiça passam da metade.
- Limite: não trata de um caso concreto de anulação judicial.

### 5.3. Fora de contexto (`enganoso_por_contexto`)

Alegação: "A Constituição diz que as Forças Armadas garantem os poderes
constitucionais, então elas podem intervir quando um Poder passa dos limites."

**Curta**

> ⚠️ Enganoso: "A Constituição diz que as Forças Armadas garantem os poderes
> constitucionais, então elas podem intervir quando um Poder passa dos limites."
> A primeira parte está no art. 142, a conclusão não. O STF decidiu, por unanimidade,
> que as Forças Armadas não exercem poder moderador entre Executivo, Legislativo e
> Judiciário.
> Fonte: STF, ADI 6457:
> https://portal.stf.jus.br/noticias/verNoticiaDetalhe.asp?idConteudo=531731
> Checagem feita por inteligência artificial, sem revisão humana, 23/12/2026.

**Detalhe expandido**

- Verdadeiro: pelo art. 142, as Forças Armadas destinam-se à defesa da Pátria, à
  garantia dos poderes constitucionais e, por iniciativa de qualquer destes, da lei
  e da ordem.
- Não se segue: que possam intervir em um Poder. A decisão, de sessão virtual
  encerrada em 8/4, afastou essa interpretação.
- Limite: fonte é a notícia oficial do STF sobre o julgamento. O acórdão não foi
  lido, e o texto do art. 142 foi lido na reprodução dessa notícia.

### 5.4. Evidência insuficiente (`inconclusivo`)

Alegação: "A maioria dos votos nulos para presidente em 2022 foi erro de digitação."

**Curta**

> ❔ Sem conclusão: "A maioria dos votos nulos para presidente em 2022 foi erro de
> digitação."
> O TSE explica como se vota nulo, mas a fonte consultada não informa quantos nulos
> foram de propósito e quantos por erro. Isso não confirma nem desmente a frase.
> Fonte: TSE, publicada em 30/10/2022:
> https://www.tse.jus.br/comunicacao/noticias/2022/Outubro/votos-em-branco-ou-nulos-nao-sao-transferidos-para-o-vencedor-nem-cancelam-uma-eleicao
> Checagem feita por inteligência artificial, sem revisão humana, 23/12/2026.

**Detalhe expandido**

- Sabe-se: um número inexistente seguido de confirmação gera voto nulo.
- Não se sabe, por esta consulta: a intenção de quem votou.
- Procurado: somente a página do TSE acima. Uma pesquisa sobre intenção de quem
  anula o voto não foi buscada, então a conclusão pode mudar.

Este exemplo mostra a forma da abstenção. Para entrar num corpus de avaliação
(#18), a busca precisa ser ampliada.

### 5.5. Várias alegações numa mensagem

Entrada: "Depois dos 70 ninguém precisa votar, e se a maioria anular a eleição cai."

Saída: item 1, `confirmado` (5.1); item 2, `contradito` (5.2), numa só mensagem,
cada um com sua fonte.

### 5.6. Resposta corrigida por uma pessoa

Caso inventado: a primeira versão, de 23/12/2026, dizia que era falso. Uma pessoa corrigiu três dias depois.

**Curta**

> ✅ Confirmado: "Quem tem mais de 70 anos não é obrigado a votar."
> A Constituição torna o voto facultativo para os maiores de 70 anos.
> Fonte: Constituição Federal, art. 14, § 1º, II, b:
> https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm
> Versão 2, corrigida por uma pessoa em 26/12/2026.
> O que mudou: a resposta era "Falso". O trecho da Constituição tinha sido lido pela metade.
> Checagem feita por inteligência artificial, sem outra revisão humana, 23/12/2026.

**Detalhe expandido**

- Os trechos e o limite, como em 5.1. Havendo outra mudança, ela vem antes: "Atualização de 25/12/2026: ..."

## 6. Protocolo de avaliação da apresentação

Executar só com autorização específica e consentimento. Nenhum número de amostra
ou limiar é fixado aqui.

**Condições:** (0) alegação sem checagem; (A) curta; (B) curta com detalhe
disponível. Distribuição aleatória.

**Itens:** alegações verdadeiras, falsas, fora de contexto e sem evidência, em
conjunto separado do usado no desenvolvimento. Para não espalhar boato, preferir
alegações já em circulação e sempre apresentar a correção ao final.

**Medidas, cada uma separada por tipo de item:**

1. Compreensão: a pessoa identifica a conclusão e o que continua desconhecido.
2. Crença na alegação, antes e depois.
3. Intenção de compartilhar, nomeada como intenção.
4. Repetição depois de um intervalo, definido antes do teste.
5. Dano: queda de crença em alegação verdadeira e alta em alegação falsa,
   inclusive quando a conclusão é `inconclusivo` ou está errada.

Abrir o detalhe é registrado como uso, **não** como prova de eficácia.

**Critério de leitura, definido antes de rodar:** a medida principal e o que faria
descartar A ou B. Uma versão que aumente o dano não avança, mesmo que seja
preferida.

## 7. Por que assim

| Escolha | Base | Limite da base |
|---|---|---|
| Medir a pessoa, não só a acurácia | [arXiv:2308.10800](https://arxiv.org/abs/2308.10800), seções "Ineffectiveness of LLM intervention" e "Accounting for LLM accuracy": sem ganho geral de discernimento; verdadeiras rotuladas como falsas perderam crença; falsas com resposta incerta ganharam | Manchetes políticas, outro desenho de resposta, sem WhatsApp |
| R3 a R6: explicar, não só rotular | [Ecker et al. 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC7004143/), DOI 10.1111/bjop.12383: refutação curta superou o selo "falso" no intervalo de uma semana, não no de um dia | Participantes dos EUA; textos escritos por pesquisadores |
| Medir dano em alegações verdadeiras | No mesmo estudo, houve alguma evidência de que refutações detalhadas reduziram a crença em itens verdadeiros | Evidência mista |
| R9: dizer que uma pessoa corrigiu, e só isso | [Altay e Gilardi, 2024](https://doi.org/10.1093/pnasnexus/pgae403), estudo 2: o rótulo de IA derrubou a crença quando não vinha explicado ou quando dizia que a IA fez tudo. Quando dizia que um jornalista participou, não houve efeito detectável. Se a participação humana muda a crença, exagerá-la engana | EUA e Reino Unido, manchetes. Não testou "corrigida por uma pessoa" |
| Marcar a correção, mesmo que custe confiança | [Freitag et al., 2023](https://doi.org/10.1017/XPS.2023.4): a retratação melhorou muito a crença certa e reduziu pouco a confiança no veículo | Um só assunto, pouco polêmico, num Twitter simulado |
| Separar correção, atualização e ajuste | [Código europeu de checadores, art. 3.3](https://efcsn.com/code-of-standards/): nota na mesma publicação, menos para erro só de escrita; explicação, se o erro muda a conclusão; nota de atualização para informação nova | É regra de conduta, não medida de efeito |
| Contar o que estava errado, uma vez, e por quê | [The Debunking Handbook 2020](https://sciencelearning.umd.edu/files/2020/10/DebunkingHandbook2020.pdf), p. 12 e 13: dizer só que algo é falso não basta; citar o erro uma vez, junto da correção, ajuda; explicar por que estava errado sustenta a mudança por mais tempo | É um guia sobre boatos, não sobre um serviço que corrige a si mesmo |
| Manter "inteligência artificial" na corrigida | [Regulamento europeu de IA, art. 50, § 4](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50): o aviso só é dispensado com revisão humana ou controle editorial **e** alguém com responsabilidade editorial | O artigo não diz se analisar um erro conta como revisão. O caminho prudente é avisar |
| Avisar que a página do link é antiga | [Nieman Lab, 2019](https://www.niemanlab.org/2019/04/the-guardians-nifty-old-article-trick-is-a-reminder-of-how-news-organizations-can-use-metadata-to-limit-misinformation/): o Guardian passou a destacar a idade das notícias velhas, porque uma, de 2013, voltava a circular quase todo ano como nova. [Tecnoblog, 2020](https://tecnoblog.net/348134/facebook-alerta-usuario-que-tenta-postar-noticia-antiga-no-feed/): o Facebook avisa quem compartilha notícia de mais de três meses | São práticas, não medidas de efeito. O prazo de 90 dias é o do Facebook; o Guardian usa 12 meses |
| Pôr esse aviso na primeira linha | Yablonski, *Laws of UX*, 2ª ed., 2024, cap. 8: as pessoas deixam passar até mudança grande quando a pista é fraca ou a atenção está em outro ponto | Trata de telas, não de mensagens. Ninguém testou este aviso com pessoas |
| Mostrar a página que prova, e não a primeira citada | [Liu, Zhang e Liang, 2023](https://arxiv.org/abs/2304.09848), lido o resumo: em buscadores com IA, 74,5% das citações sustentavam a frase ligada a elas. Uma fonte real pode não ser a que prova | Buscadores em inglês. Não achei estudo que diga qual de vários links mostrar: a regra é nossa |
| Não travar a ordem das partes | [Swire-Thompson et al. 2021](https://link.springer.com/article/10.1186/s41235-021-00346-6), DOI 10.1186/s41235-021-00346-6: o formato pesou pouco quando os ingredientes da correção estavam presentes | Correções em inglês, fora de mensageiros |

Nenhum desses estudos testa o Sentinela. A comparação A contra B é uma pergunta em
aberto.

## 8. Decisões do operador

Decididos em 23/12/2026: curta como padrão, com detalhe sob pedido (seção 4);
rótulos, ícones e aviso de automação (seção 4.1). Em 26/12/2026: o aviso das respostas corrigidas segue o que as
fontes sustentam (seção 4.1), e o aviso de página antiga (seção 4).
