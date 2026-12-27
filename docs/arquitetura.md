# Arquitetura, orçamento e modelos do protótipo

Versão 0.3, 25/12/2026. Issue #19.

**O fluxo da seção 2 está aprovado e programado** (#21), em Python, com o código neste
repositório: ver [`nucleo.md`](nucleo.md). **Modelos, busca e orçamento não estão aprovados**
e continuam sendo decisões do operador (seção 8). A comparação foi adiada por falta de crédito. Preços e termos foram lidos nas páginas oficiais em 23/12/2026.
Nenhuma chamada paga foi feita. O método da seção 7 já rodou com um modelo local, que não é candidato
([`avaliacao.md`](avaliacao.md)): serve para achar defeitos e fica pronto para os pagos.

## 1. Resumo da proposta

- **Fluxo fixo em código**, com modelo só em duas etapas: entender a alegação e concluir
  a partir das fontes.
- **Busca própria**, para guardar e conferir cada trecho citado.
- **Cinco modelos de dois fornecedores** comparados no corpus antes de escolher um.
- **Teto de USD 30** para essa comparação e de **USD 20 por mês** para o protótipo.
- Sem servidor nesta fase: tudo roda localmente até existir um canal (#23).

## 2. O fluxo

| Etapa | Quem faz | Regra |
|---|---|---|
| 1. Receber | Código | Separa o texto da alegação de quem enviou. Remetente, telefone e grupo não seguem adiante |
| 2. Entender | Modelo barato | Devolve alegação, datas, lugar e até duas consultas, em formato fixo. Opinião para aqui |
| 3. Procurar checagem existente | Código, [API do Google](https://developers.google.com/fact-check/tools/api) | Resultado é pista, com atribuição. **Desligado na avaliação**, porque entrega o gabarito |
| 4. Buscar | Código, API de busca | Até quatro buscas por checagem. Limita datas e bloqueia domínios |
| 5. Abrir e separar trechos | Código | Guarda o texto da página, a data da consulta e trechos numerados |
| 6. Concluir | Modelo principal, **sem ferramentas** | Devolve uma das quatro conclusões do [contrato](contrato-de-resposta.md), a explicação curta e o número dos trechos usados |
| 7. Conferir | Código | O trecho citado existe no texto guardado? A data serve? Se não, uma nova tentativa e depois `inconclusivo` |
| 8. Responder | Código, com texto-padrão | Monta o formato do contrato, com fontes e aviso de checagem automática |
| 9. Registrar | Código | Modelo, versão do prompt, buscas, trechos, tempo, custo e falhas |

Se a etapa 6 disser que falta evidência, o código faz **uma** segunda rodada de busca e escolhe de novo os
trechos, também das páginas que já estavam abertas, com o que o modelo pediu. O modelo só relê se aparecer trecho
que ele ainda não viu (#111). Depois disso, a resposta é `inconclusivo`.

Falha técnica é registrada como falha, nunca como `inconclusivo`.

**Por que o modelo que lê páginas não tem ferramentas.** Uma página pode conter texto
feito para manipular o modelo. Sem busca, envio ou escrita ao seu alcance, o pior caso é
uma conclusão errada, não uma ação. Isso reduz o risco e não o elimina: a #20 define os
testes.

**Limite da etapa 7.** Ela prova que o trecho existe, não que ele sustenta a frase. Essa
segunda pergunta entra na medição.

## 3. Alternativas

| Alternativa | A favor | Contra |
|---|---|---|
| **A. Fluxo fixo com busca própria (proposta)** | Custo e caminho previsíveis; evidência guardada; troca de modelo sem refazer o sistema | Mais código; rígido em casos que pedem várias consultas |
| B. Modelo com a busca do fornecedor | Menos código | Na [Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool), o conteúdo volta cifrado e a citação traz até 150 caracteres. Não dá para guardar e conferir a evidência |
| C. Agente que decide cada passo | Adapta-se a casos abertos | Custo e caminho variam; mais exposto a páginas maliciosas |
| D. Cascata, do modelo barato ao caro | Pode reduzir custo | Exige um limiar de confiança calibrado, que só existe depois de medir |

A opção D pode virar uma evolução da A. B e C ficam como comparação, se a A falhar por
rigidez.

**Base e contrapontos**
- *Prompt Engineering for LLMs* (Berryman e Ziegler, 2024) recomenda manter o modelo
  restrito a tarefas dentro de um fluxo determinístico, mais fácil de depurar.
- [Agentless](https://arxiv.org/abs/2407.01489) relata que um processo fixo de três fases
  superou, a custo menor, os agentes abertos com que foi comparado. É correção de
  programas, não checagem.
- Contraponto: *Building Applications with AI Agents* (Albada, 2025) recomenda agente
  quando há muita variação e raciocínio aberto. Parte das checagens é assim.
- *Enterprise AI Agent Security* (De Vos, 2026) recomenda citar o trecho, e não o
  documento, e conferir a citação por programa.
- [Design Patterns for Securing LLM Agents](https://arxiv.org/abs/2506.08837) descreve o
  modelo isolado, que processa dado não confiável sem poder agir.
- *Evals for AI Engineers* (Shankar e Husain, 2026) descreve cascatas com um limiar
  calibrado por modelo.
- [Quelle e Bovet, 2023](https://arxiv.org/abs/2310.13549) usaram até três rodadas de busca.
  O contexto melhorou a média, e as categorias ambíguas foram as piores.

## 4. Modelos candidatos

Preços em USD por milhão de tokens.

| Modelo | Entrada | Saída | Papel no teste |
|---|---:|---:|---|
| Claude Haiku 5.5 | 0,10 | 0,50 | Etapas 2 e 6 |
| GPT-6 Luna | 0,10 | 0,50 | Etapas 2 e 6 |
| GPT-6.1 Terra | 1,00 | 5,00 | Etapa 6 |
| Claude Sonnet 5.6 | 2,00 | 10,00 | Etapa 6 |
| GPT-6.2 Sol | 2,00 | 10,00 | Etapa 6 |
| Claude Opus 5.6 | 4,00 | 20,00 | Só se os anteriores ficarem longe do aceitável |

Fontes: [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) e
[OpenAI](https://developers.openai.com/api/docs/pricing). O Haiku passa a 0,50 e 2,50 em
pedidos acima de 100 mil tokens.

São dois fornecedores de propósito. O vencedor vira o principal, e o melhor do outro
fornecedor vira a reserva. **Aviso de viés:** esta proposta e parte do corpus foram
preparadas com um modelo Claude, o que pode favorecer a mesma família.

### Microsoft Decision-1

O ticket citava a versão prévia. O quadro mudou:

- O `Microsoft-Decision-1` é prévia e tem [retirada marcada para 04/02/2027](https://learn.microsoft.com/en-us/azure/foundry/openai/concepts/model-retirement-schedule).
- O [`Microsoft-Decision-1.1`](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/how-to/use-foundry-models-microsoft-decision)
  está em disponibilidade geral [desde 17/11/2026](https://commandline.microsoft.com/microsoft-decision-model-ga),
  por USD 0,042 por milhão de tokens de entrada (USD 0,05 na zona europeia), sem cobrar
  saída.
- Ele escolhe entre opções e devolve probabilidades. Não escreve justificativa nem aponta
  o trecho usado, então **não serve para a etapa 6**.
- Serviria para uma pergunta fechada: "este trecho sustenta, contradiz ou não trata da
  alegação?".

**Recomendação: deixar fora da primeira versão.** Em 30 mil tokens ele custa cerca de USD
0,0013, contra USD 0,003 dos modelos mais baratos. A diferença some perto do custo da
busca. Exige conta Azure ou um intermediário, e nenhum benefício está confirmado para o
Sentinela (#28). Volta à mesa se a conferência de suporte da etapa 7 precisar de escala.

## 5. Busca

| Serviço | Preço | Observação |
|---|---|---|
| [Tavily](https://docs.tavily.com/documentation/api-credits) | 1.000 créditos grátis por mês, sem cartão; depois USD 0,008 por busca básica | [Filtra por data e bloqueia até 150 domínios](https://docs.tavily.com/api-reference/endpoint/search.md); os termos [permitem guardar o conteúdo](https://help.tavily.com/articles/1612400809-storing-caching-retaining-output); tem [ponto de acesso europeu](https://www.tavily.com/eu) |
| [Brave](https://api-dashboard.search.brave.com/documentation/pricing) | USD 5 por mil, com USD 5 de crédito mensal | Reserva. Falta conferir os termos para guardar resultados |

**Proposta: Tavily.** A data informada por ele é uma estimativa, então a etapa 7 confere a
data na própria página.

**Em experimento** ([#69](https://github.com/lucaspretti/sentinela/issues/69)), ele já é usado com a conta grátis do operador, que é
dividida com outro uso: o programa para quando restam 200 créditos no mês. Desde a `l5`, o padrão da loja é outra busca, a do Google pela
assinatura do operador, que só aponta endereços. Decisão do operador em 25/12/2026: quando a
associação estiver formalizada, ela terá a própria conta. Até lá, nenhuma conta é criada, e a escolha da busca do produto
continua aberta (#19).

### Fontes como plugins

Decisão do operador em 25/12/2026 ([#69](https://github.com/lucaspretti/sentinela/issues/69)): a arquitetura tem de aceitar fontes novas como plugins, que viram
ferramentas para um agente usar. Já funciona assim no experimento da loja. No núcleo, ainda não.

Cada fonte é **uma função e uma linha num registro**. A linha diz o nome, o que a fonte responde e, se ainda não há acesso, o que falta. Quem usa não
muda quando entra uma fonte nova. O encaixe está em `experimentos/fontes.py`, e as fontes da loja, em `FONTES`, no `experimentos/loja.py`.

A mesma linha serve a dois usos:

| Uso | Como | Estado |
|---|---|---|
| Caminho fixo | O código consulta todas as fontes ligadas, sempre na mesma ordem | É o que roda hoje |
| Ferramenta de um agente | A linha sai no formato do [MCP](https://modelcontextprotocol.io/specification/2025-06-18/server/tools), que não prende a um fornecedor de modelo | Pronto e testado com chamadas simuladas. Nenhum agente usa ainda |

Regras de toda fonte:

- **Não respondeu é diferente de nada consta.** A fonte que falha aparece na resposta como não consultada. Se ela é indispensável, a checagem para.
  Defeito no código da fonte não passa por silêncio: o erro sobe, para alguém consertar.
- **A página crua não sai da fonte.** Volta só dado conferido pelo código: data, lista, nota, ou frase curta copiada. Assim, um agente com ferramentas não lê
  a página de um desconhecido, e a regra da seção 2 continua valendo.
- **A descrição da ferramenta é escrita aqui,** e nunca vem do serviço, porque o modelo confia nela.
- **O pedido do agente é conferido:** nome da ferramenta, campo e endereço. O erro diz o que houve.
- **Fonte sem acesso não vira ferramenta.** Hoje são o Reclame Aqui e o Trustpilot, que têm API oficial, mas pedem conta ou contrato ([#71](https://github.com/lucaspretti/sentinela/issues/71)).

**Base e contrapontos**
- *Learning Domain-Driven Design* (Khononov, 2021), cap. 8: portas e adaptadores separam a regra do negócio da tecnologia. O núcleo já faz isso com modelo,
  busca e canal ([nucleo.md](nucleo.md)).
- *Building Applications with AI Agents* (Albada, 2025): ferramentas de encaixe estendem um agente com pouco código próprio. O cap. 1 traz o contraponto: se dá
  para enumerar os passos antes, o caminho fixo é mais fácil de controlar. Por isso a loja segue no caminho fixo.
- *MCP Engineering Handbook* (Pedersen, 2026), cap. 6: quanto mais ferramentas, maior o estrago possível; e a falha da ferramenta deve voltar como erro claro.
- *Agentic Engineering* (Osmani, 2027), cap. 3: dez ferramentas focadas valem mais que cinquenta sobrepostas. As três listas oficiais são uma ferramenta só.
- *Enterprise AI Agent Security* (De Vos, 2026): o MCP padroniza a interface e não protege nada. A proteção está no código em volta.
- [ToolChoiceConfusion](https://arxiv.org/abs/2606.06284): mostrar a um agente ferramentas que não servem ao passo atual piora a escolha.

Trocar o caminho fixo por um agente é a alternativa C da seção 3. Pede medição própria, com os mesmos casos, antes de qualquer mudança.

## 6. Custo por checagem

**É um cenário, não uma medição.** Supõe quatro buscas pagas, 30 mil tokens de entrada e
3 mil de saída na etapa 6. Referência para o tamanho: 24 fontes do corpus, já em texto,
têm mediana de 19 mil caracteres.

| Modelo na etapa 6 | Modelo | Busca | Total por checagem | Checagens com USD 20 |
|---|---:|---:|---:|---:|
| Haiku 5.5 ou Luna | 0,005 | 0,032 | 0,037 | 541 |
| GPT-6.1 Terra | 0,045 | 0,032 | 0,077 | 258 |
| Sonnet 5.6 ou Sol | 0,090 | 0,032 | 0,122 | 163 |
| Opus 5.6 | 0,180 | 0,032 | 0,212 | 94 |

Com os modelos baratos, **a busca custa cerca de sete vezes mais que o modelo**. Trocar um
modelo barato por outro ainda mais barato quase não muda a conta. Reduzir buscas muda.
Dentro da cota grátis da Tavily, 1.000 créditos cobrem 250 checagens por mês.

## 7. Como medir

**O plano em vigor está na [#55](https://github.com/lucaspretti/sentinela/issues/55),** publicado em 24/12/2026: Haiku 5.5 primeiro,
Sonnet 5.6 só se ele não cumprir as [seis metas](avaliacao.md#9-critérios-para-avançar), no
[conjunto reserva](corpus/README.md#conjunto-reserva). O que segue é a proposta original, de 23/12/2026, com cinco modelos e
busca de verdade, para quando houver orçamento para isso.

1. Ajustar o fluxo só com os casos de desenvolvimento.
2. Buscar **uma vez** para cada caso da avaliação e congelar as páginas. Todos os modelos
   recebem a mesma evidência, e o erro da busca fica separado do erro da conclusão.
3. Rodar os cinco modelos nos 50 casos, com as [regras de bloqueio](corpus/README.md).
   Só 48 entram na medida.
4. Repetir os dois melhores mais duas vezes, para ver se a resposta varia.
5. Medir latência em 10 casos por modelo, com chamadas normais. O resto vai em lote, que
   custa metade nos dois fornecedores ([Anthropic](https://platform.claude.com/docs/en/about-claude/pricing),
   [OpenAI](https://developers.openai.com/api/docs/guides/batch.md)).

**O que relatar**
- Acerto por conclusão e a média simples das quatro. Responder sempre "Falso" acerta 32 dos
  48 casos, então a média geral não decide nada.
- Conclusão firme e errada, contada à parte: é o erro mais grave.
- Abstenção: quantas vezes foi `inconclusivo`, e em quantas devia ser.
- Citações cujo trecho existe e citações que sustentam a frase.
- Em quantos casos a busca trouxe uma fonte que sustenta o gabarito.
- Custo e latência reais.

**Limites conhecidos antes de começar**
- Com 48 casos, só diferenças grandes entre modelos aparecem. Empate é resultado possível,
  e nesse caso vence o mais barato.
- Há só 5 casos verdadeiros e 5 inconclusivos.
- Escolher o modelo neste conjunto gasta a independência dele. A #24 precisará de casos
  novos para estimar o acerto final.
- A busca de hoje sobre fatos de meses atrás é mais fácil que checar algo que acabou de
  circular.

## 8. Orçamento, limites e decisões

**Comparação de modelos: cerca de USD 17, teto de USD 30.** São USD 6 para a primeira
passada em lote, até USD 9 para as repetições e USD 2 para a latência. As 200 buscas cabem
na cota grátis da Tavily.

**Protótipo: teto de USD 20 por mês**, enquanto não houver canal aberto.

**Como o teto se sustenta**
- Saldo pré-pago com recarga automática desligada. Sem saldo, os pedidos param, na
  [Anthropic](https://docs.claude.com/docs/en/about-claude/api-credits-for-subscribers) e na
  [OpenAI](https://help.openai.com/en/articles/6614457-troubleshooting-api-usage-and-spend-limits).
- Na OpenAI, também um [limite rígido por projeto](https://developers.openai.com/api/docs/guides/spend-limits),
  que pode passar um pouco do valor configurado.
- Chave própria do Sentinela, separada de outros projetos.
- No código: no máximo quatro buscas, oito páginas e 40 mil tokens por checagem, e parada
  ao atingir o teto do dia. São mais quatro páginas se o modelo pede outra busca, e até quatro
  endereços que não servem não gastam vaga (#75). Site que não atende é largado em 5 segundos (#83) e não é tentado de novo
  na mesma checagem. As páginas abrem em levas de até seis sites, e os últimos 45 dos 180 segundos ficam para concluir (#99). Até três alegações são checadas juntas, e cada pedido reserva o seu
  custo antes de sair, um de cada vez, então o teto vale para todas (#102). Abrir página não é cobrado, e a evidência que o
  modelo lê continua do mesmo tamanho.

**Componentes propostos:** Python, com os clientes oficiais dos fornecedores; SQLite para
evidências e registros, num arquivo local; nenhum framework de agentes. A justificativa é
ter poucas peças para operar e trocar. A primeira dependência é a `pypdf`, só para ler PDF. O cliente da
Anthropic entrou em 24/12/2026 só para a medição, num grupo à parte (`medicao`), e ainda não fez nenhuma chamada paga. O
código da medição fica em `experimentos/`.

### Decisões do operador

| # | Decisão | Recomendação | Estado |
|---|---|---|---|
| 1 | Aprovar o fluxo fixo com busca própria | Sim | **Aprovado em 23/12/2026** |
| 2 | Autorizar a comparação, com teto | USD 2 para o Haiku e, se preciso, USD 20 para o Sonnet ([#55](https://github.com/lucaspretti/sentinela/issues/55)) | **Só a partir de 16/01/2027** (operador, 24/12/2026). O teto ainda precisa de autorização |
| 3 | Teto mensal do protótipo | USD 20 | Adiado. No código, o teto é zero |
| 4 | Conta que paga e chaves próprias | Contas pré-pagas, criadas pelo operador | Adiado para a mesma data |
| 5 | Código neste repositório | Sim | **Aprovado em 23/12/2026** |
| 6 | Modelo principal e reserva | Só depois da medição | Adiado |

## 9. Dados enviados a fornecedores

| Fornecedor | Recebe | Guarda |
|---|---|---|
| Anthropic | Alegação e trechos de páginas públicas | [Até 30 dias, com exceções](https://privacy.anthropic.com/en/articles/7996866-how-long-do-you-store-personal-data); [não treina por padrão](https://privacy.claude.com/en/articles/7996868-is-my-data-used-for-model-training) |
| OpenAI | O mesmo | [30 dias para monitorar abuso; não treina por padrão](https://developers.openai.com/api/docs/guides/your-data). Processamento na União Europeia custa 10% a mais |
| Tavily | Consultas de busca | [Retenção zero é opcional](https://www.tavily.com/eu) e precisa ser ligada |
| Google | Consulta ao índice de checagens | Não verificado |

Nenhum recebe remetente, telefone ou grupo. O texto da mensagem pode trazer dado pessoal
por si só: detectar e tratar isso é da #20. Na avaliação não há esse risco, porque as
alegações já são públicas.

## 10. O que falta para a #19

- Decisões 2, 3 e 4.
- Medição e escolha dos modelos (decisão 6).
- Termos da Brave e do Google para guardar resultados.
- Hospedagem, que só faz sentido junto com o canal (#23).
