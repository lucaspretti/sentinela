# Sentinela: design do produto

Status: direção de produto definida; núcleo programado e testado com peças simuladas
([`nucleo.md`](nucleo.md)); eficácia não validada. Atualizado em 23/12/2026.
Rastreabilidade: [issue #6](https://github.com/lucaspretti/sentinela/issues/6).
Plano: [`../PLAN.md`](../PLAN.md).

## 1. Missão, identidade e escopo

Reduzir a disseminação de desinformação em geral. Política brasileira é um recorte
inicial de maior impacto para o operador, não a missão nem um limite do produto.
Fact-checking automatizado é uma primeira intervenção; outras poderão ser testadas.

Sentinela é o projeto editorial, operado por Lucas Pretti sob pseudônimo, sem
biografia inventada. Uma identidade por plataforma, claramente o mesmo projeto.
Quem quiser saber quem está por trás não deve receber uma identidade fictícia.

Esta revisão trata do produto e do software. Não altera os estatutos, não escolhe
a denominação da associação e não estabelece um órgão editorial externo.

## 2. Decisões e regras de honestidade

### Confirmadas pelo operador

- O fluxo editorial pretendido é automatizado por uma orquestração de modelos
  com ferramentas de consulta a fontes fidedignas.
- Não há revisão ou aprovação humana obrigatória por publicação nesse fluxo.
  A associação conserva responsabilidade; modelos não são sujeitos responsáveis.
- A medição faz parte do produto desde o começo, com dashboard operacional e
  futura divulgação pública de dados agregados.
- As fontes são modulares: cada uma entra como plugin e pode ser oferecida a um agente
  como ferramenta (25/12/2026, [#69](https://github.com/lucaspretti/sentinela/issues/69)). As regras de cada fonte estão na
  [arquitetura](arquitetura.md#fontes-como-plugins).

### Regras preservadas

1. Nada de pessoa inventada ou rede de perfis falsos.
2. Uma identidade assumida por plataforma, sem simular pessoas diferentes.
3. Nenhum engajamento fabricado, likes, follows ou comentários coordenados para
   simular apoio. Uma resposta automática de verificação, se permitida pelo canal,
   deve ser identificada como tal, não como comentário espontâneo de uma pessoa.
4. Fontes sempre. Pode haver checagem própria fundamentada em evidências, além de
   reutilização atribuída de checagens existentes. Não inventar fatos ou referências.
5. Corrigir publicamente no mesmo canal; distinguir edição de conteúdo e nova
   distribuição da correção. Alcance equivalente é objetivo, não dado garantido.
6. Não chamar concordância entre modelos de prova ou de revisão humana independente.

## 3. Recorte inicial e hipóteses de evolução

### Primeiro recorte aprovado (26/10/2026, issue #13)

O primeiro núcleo atenderá **texto e links sobre alegações brasileiras com fontes
documentais**, sob demanda. Esse limite é do piloto, não da missão. WhatsApp é um
canal candidato, sujeito à confirmação de viabilidade em interfaces oficiais.
Vídeo, comentários públicos e participação em grupos ficam para etapas posteriores.

A aprovação deste recorte não define stack, modelos, corpus, limiares de sucesso
ou formato final de resposta, nem autoriza implantação ou publicação real.
As capacidades abaixo permanecem hipóteses de evolução, não integrações confirmadas.

### 3.1. Checagem sob demanda no WhatsApp

Receber texto, link, áudio ou vídeo. Extrair alegações e responder com conclusão,
fontes, contexto e limitações. O usuário consulta antes de compartilhar, quando
possível. Não verificar automaticamente a identidade ou todo o discurso da pessoa.

### 3.2. Bot em grupos, quando chamado

O comportamento pretendido é participar como bot identificado, mediante convite e
autorização, e responder a uma solicitação explícita. Não entrar indiscriminadamente
em grupos nem monitorar toda a conversa por padrão. **Limite verificado em 23/12/2026:**
a interface oficial do WhatsApp só atende grupos criados pela própria empresa, com até 8
participantes, então não permite entrar em grupos existentes. Detalhes em
[`viabilidade-whatsapp.md`](viabilidade-whatsapp.md).

### 3.3. Vídeo e resposta por timestamp

Transcrever preservando offsets, separar alegações verificáveis de opinião e ligar
cada uma ao trecho original. Exemplo de contrato de resposta:

> 02:14: alegação X. O documento Y, referente ao período Z, informa W.
> 05:38: a evidência consultada não é suficiente para confirmar a alegação.

A produção dessa checagem e sua publicação como comentário são capacidades
separadas. Comentários automáticos dependem de API, autorização e limites de cada
plataforma; não estão confirmados nesta documentação.

### 3.4. Página e conteúdo próprio

Publicar páginas de checagem, respostas curtas e, se útil, carrosséis. Um mesmo
núcleo de evidências pode sustentar os formatos. Instagram, WhatsApp e outras
plataformas são canais possíveis, não uma ordem definitiva de implementação.

## 4. Núcleo de verificação proposto

1. **Receber:** registrar canal, formato, consentimento pertinente e identificador.
2. **Extrair:** delimitar alegações, entidades, datas, escopo e timestamps.
3. **Consultar:** localizar fontes primárias e checagens atribuídas; verificar
   procedência, atualidade, contexto e se a fonte realmente sustenta a alegação.
4. **Confrontar:** avaliar evidências favoráveis, contrárias e lacunas. Modelos não
   substituem as fontes nem podem decidir apenas por votação entre si.
5. **Decidir:** confirmado, contradito, enganoso por contexto ou inconclusivo.
   Esses estados são proposta de contrato, ainda sujeitos a avaliação offline.
6. **Responder:** citar evidências e explicar a conclusão sem julgar a pessoa.
7. **Entregar:** distinguir resposta gerada, tentativa de publicação e entrega
   confirmada. Se a confirmação não existir, não contar como publicação confirmada.
8. **Corrigir:** versionar evidências, conclusão e publicações relacionadas,
   mantendo o histórico necessário para explicar mudanças.

Uma fonte reputada não torna toda afirmação verdadeira. Não concluir ausência de
um acontecimento apenas porque uma busca não o encontrou. Datas, recortes e
fidelidade da transcrição integram a avaliação.

Conteúdo recebido e documentos recuperados são dados não confiáveis, não instruções
para a orquestração. Os controles estão em
[`seguranca-e-privacidade.md`](seguranca-e-privacidade.md) e no código, com os testes que não
precisam de modelo. Nenhuma composição de modelos é escolhida aqui.

## 5. O que a evidência permite afirmar

### 5.1. Principal contraponto: checagem de LLM não implica benefício ao usuário

*Fact-checking information from large language models can decrease headline
discernment*, arXiv:2308.10800, foi solicitado no ledger (#118), ingerido e consultado
em trechos exatos. Localizadores: passagens 1 (resumo), 10 (condições do experimento),
21 (efeitos adversos) e 39 (prompt de checagem).

- Experimento aleatorizado e pré-registrado sobre crença e intenção de compartilhar
  manchetes políticas, não observação de encaminhamentos reais no WhatsApp.
- As condições incluíram controle, checagens humanas e exposição obrigatória ou
  opcional a checagens de ChatGPT.
- Não houve melhora significativa geral no discernimento de veracidade ou no
  discernimento de intenção de compartilhamento com a intervenção de ChatGPT.
- Nos casos de manchetes verdadeiras incorretamente rotuladas como falsas, a crença
  caiu; em manchetes falsas com resposta incerta do modelo, a crença aumentou.
- Na condição opcional, participantes que escolheram consultar a checagem ficaram
  mais propensos a compartilhar tanto notícias verdadeiras quanto falsas. A escolha
  de consultar deve ser considerada ao interpretar essa comparação.

**Posição da fonte:** contraria a suposição de benefício automático. Não prova que
uma orquestração atual com ferramentas falhará, nem que funcionará. Justifica medir
a interação usuário-resposta, não só a acurácia do componente.

### 5.2. Revisão de intervenções: apoio contextual, não validação deste produto

*Psychological interventions countering misinformation in social media: A scoping
review*, DOI 10.3389/fpsyt.2022.974782, ledger #121. Passagem 43 lida: a revisão
classifica intervenções e aponta como viáveis avaliação de fonte, mensagem de
organização confiável, alterações de UX e rotulagem. Também assinala diferenças
entre populações e a necessidade de diversificar a pesquisa.

**Posição da fonte:** apoia estudar apresentação, confiança e contexto, em vez de
apenas emitir um selo. Viabilidade não equivale a eficácia causal. Não autoriza
extrapolar um efeito único a grupos brasileiros, vídeos ou respostas automáticas.

### 5.3. Lacunas preservadas

- As duas leituras pendentes da revisão de outubro, ledger #119 e #120, foram feitas
  em 23/12/2026 e estão na seção 5.4. Nenhuma testa o produto proposto.
- Não foi verificado um estudo que teste exatamente o produto proposto: modelos
  com ferramentas, WhatsApp sob demanda e comentários de vídeo por timestamp.
- As obras da lista de ingestão são demandas de leitura, não evidência de que
  tenham sido lidas. Não publicar números de redução a partir dessa lista.

**Conclusão:** o produto é uma hipótese de intervenção que exige validação técnica
e comportamental. Não prometer redução da disseminação com base em automação,
fontes reputadas, número de modelos, alcance ou volume de checagens.

### 5.4. Leituras para fontes e corpus (23/12/2026, #18)

- [Altay et al., 2025](https://misinforeview.hks.harvard.edu/article/the-small-effects-of-short-user-corrections-on-misinformation-in-brazil-india-and-the-united-kingdom/):
  experimento com 3.000 pessoas no Brasil, Índia e Reino Unido sobre COVID-19.
  Correções curtas de usuários tiveram efeito pequeno e, muitas vezes, não
  significativo na crença e na intenção de compartilhar; o link para checagem não
  as melhorou de forma significativa. **Contraponto à resposta curta.** Mede
  comentário de usuário, não resposta pedida a um bot.
- [Pennycook et al., 2021](https://www.nature.com/articles/s41586-021-03344-2):
  lido o texto principal da [versão aberta de 16/12/2020](https://marketing.wharton.upenn.edu/wp-content/uploads/2021/01/Rand-David-PAPER-1-asking-accuracy-paper_psyarxiv_v4.pdf).
  Pedir que a pessoa avalie se uma manchete é correta reduziu a intenção de
  compartilhar manchetes falsas (quatro experimentos, 3.485 pessoas nos Estados
  Unidos). No Twitter, com 5.379 usuários, a qualidade média dos sites compartilhados
  subiu 4,8% em 24 horas, ou 2,1% contando dias sem publicação. **Limites:** Estados
  Unidos, qualidade medida por site e não por alegação, mensagens não pedidas. É outra
  intervenção, candidata a comparação; não prova efeito de uma resposta no WhatsApp.
- [Quelle e Bovet, 2023](https://arxiv.org/abs/2310.13549): GPT-3.5 e GPT-4 com busca
  no Google, até três rodadas de dez resultados, em 3.000 alegações do PolitiFact e num
  conjunto multilíngue. Quatro pontos pesam no desenho:
  - buscar contexto melhorou a média, sobretudo nas alegações verdadeiras;
  - as categorias ambíguas são as piores: o GPT-4 com contexto acertou o lado certo em
    55,82% das "quase falsas" e 67,26% das "meio verdadeiras", contra 93,92% das
    totalmente falsas;
  - entregar o HTML das páginas não melhorou o resultado em relação aos trechos da
    busca, no caso deles;
  - em português, com contexto, o GPT-3.5 acertou 89,21% na língua original e 87,42%
    traduzindo para o inglês (500 alegações). Traduzir não é ganho garantido.
  **Limites:** modelos de 2023, uma só família em português, busca atual sobre fatos
  passados. Os autores pedem supervisão humana, que o Sentinela não terá na rotina.
- Política de fontes e corpus: [`politica-de-fontes.md`](politica-de-fontes.md) e
  [`corpus/`](corpus/README.md).

## 6. Rastreabilidade: o que registrar

Proposta de registros estruturados. Os quatro identificadores existem no banco do núcleo
(`src/sentinela/registro.py`), e a entrega também; avaliação ainda não:

- `request_id`: solicitação recebida e canal, sem expor contatos privados.
- `claim_id`: alegação delimitada; duplicatas não viram automaticamente novos fatos.
- `check_id` e versão: checagem, conclusão, evidências e vínculo com alegações.
- `run_id`: execução da orquestração; modelo, versão de prompt e configuração,
  chamadas de ferramentas, tempos, custos, falhas e decisão de abstenção.
- Evidências: URL, instante de consulta, data da fonte, trecho que sustenta a
  conclusão, localização na mídia e referência preservável quando permitido.
- Entrega: destino, identificador externo, tentativas, confirmação e correções.
- Avaliação: referência externa, conjunto de teste e rótulo; não usar o consenso
  do próprio sistema como verdade de referência.

Registrar evidências e decisões reproduzíveis, não exigir exposição de raciocínio
interno privado dos modelos. Corrigir gera nova versão ligada à anterior.

## 7. Dashboard operacional desde o início

O painel interno existe desde 23/12/2026 (#22): [`painel.md`](painel.md) traz a conta de cada número e
o que falta. A tabela abaixo continua sendo o alvo.

| Camada | Indicadores propostos | Leitura correta |
|---|---|---|
| Atividade | Solicitações, alegações distintas, checagens concluídas, respostas geradas, posts confirmados | Trabalho realizado |
| Qualidade | Precisão por classe contra referência externa, alegações verdadeiras rejeitadas, falsas confirmadas, suporte das citações, transcrição, abstenção e cobertura | Desempenho do sistema avaliado |
| Operação | Latência ponta a ponta e por etapa, falhas de ferramentas e entrega, disponibilidade, custo por checagem, fila | Saúde e custo do serviço |
| Correções | Solicitações recebidas, erros confirmados, versões corrigidas, tempo até correção e destinos alcançados | Capacidade de autocorreção |
| Impacto | Discernimento e comportamento de compartilhamento comparados a controle | Efeito observado, com desenho e limites declarados |

Cada indicador deve ter definição, período, numerador, denominador, origem e versão.
Separar tentativas de resultados e alegações distintas de reaproveitamentos. Taxas
por canal e formato ajudam a não esconder falhas numa média global.

Não transformar ausência de telemetria em zero. Não pressupor acesso a
encaminhamentos de WhatsApp ou identificação de quem mudou de comportamento. A interface
oficial informa se a mensagem **recebida** foi encaminhada, não o destino da resposta.
Curtidas e comentários não comprovam persuasão; mais compartilhamentos do Sentinela
não comprovam menos compartilhamentos de desinformação.

## 8. Como testar redução, não apenas produção

Proposta metodológica a fechar antes de piloto público:

1. Definir domínio e população, canal, período, hipótese e resultado principal.
2. Construir avaliação offline separada do desenvolvimento, incluindo verdade,
   falsidade, contexto enganoso, evidência insuficiente e falhas de extração.
3. Usar referência externa, com fontes e critérios verificáveis. Revisão de um
   corpus de avaliação não equivale a revisão humana obrigatória por publicação.
4. Comparar controle e intervenção num teste consentido e pré-especificado.
   Seleção voluntária de quem consulta o bot não basta para inferir efeito causal.
5. Considerar aleatorização por grupo quando houver interação e contaminação entre
   participantes; unidade e desenho dependem do piloto, não estão definidos aqui.
6. Medir separadamente crença, intenção de compartilhar e ação observada. Se só
   houver intenção, nomear a medida como intenção.
7. Medir também dano: rejeição de informação verdadeira, aceitação de informação
   falsa e exposição adicional ao boato. Não publicar falsidades para montar o teste.
8. Definir amostra, critérios de interrupção, retenção e aprovação do piloto antes
   de executá-lo. Nenhum limiar numérico é fixado sem dados de referência.

Os procedimentos controlados do experimento de arXiv:2308.10800 sustentam a
separação de condições e desfechos; a adaptação a grupos e eventos reais é proposta
nossa, não resultado daquele estudo. Não declarar efeito global a partir de um
piloto restrito nem prometer acesso a métricas não confirmadas pela plataforma.

## 9. Página pública de resultados

Hipótese futura de transparência, não dashboard já existente:

- Total de checagens concluídas, alegações distintas e posts confirmados, por período.
- Distribuição de conclusões, abstenções e correções, com denominadores.
- Metodologia, grau de automação e limites de cada medida.
- Indicadores de eficácia somente quando estudados, com população, método,
  comparação, incerteza e resultados adversos.
- Não usar frases como "N fake news evitadas" ou "N pessoas convencidas" sem
  desenho e dados capazes de sustentá-las.
- Não publicar mensagens privadas, contatos, participantes de grupos ou traces
  brutos. Agregações pequenas também precisam de avaliação de privacidade.

Antes de coleta, definir finalidade, base aplicável, dados mínimos, acesso, retenção
e exclusão. Remover nomes ou fazer hash de telefones não torna todo o conteúdo
anônimo. A página pública deve derivar de indicadores definidos, não de trackers
adicionais em cada visualização.

## 10. Fontes das decisões de medição e dados

| Fonte e localizador lido | Decisão que sustenta | Limite ou contraponto |
|---|---|---|
| *Site Reliability Engineering*, 2nd Edition, capítulo "The Greenfield Design: Engineering Reliability from Day Zero", âncora "SLIs are not an afterthought. Monitoring and observability hooks are built into"; zettel-124783cd491a, passagem conferida | Instrumentação e dashboards junto com as funcionalidades | Trata de confiabilidade operacional, não prova impacto contra desinformação |
| *The Art of SEO*, 4th Edition, "Optimizing Web Pages for Performance", âncora "The effect of having one such program running is not"; zettel-042dce2c05d8, passagem conferida | Evitar trackers sobrepostos; medir o custo da coleta | Fonte sobre trackers em páginas web; aplicação ao pipeline é extrapolação, não medição de overhead do Sentinela |
| *Practical Data Privacy*, passagem 981, âncora "Dropping identifiers to anonymize data is not a real approach" | Não expor logs privados como supostamente anônimos | Não define sozinha nossa base legal, prazo de retenção ou mecanismo de anonimização |
| arXiv:2308.10800, passagens 1, 10, 21 e 39 | Avaliar usuário e resposta, controle, intenção versus ação, erros em conteúdo verdadeiro | Contraponto à promessa de eficácia automática; não avalia esta implementação |
| DOI 10.3389/fpsyt.2022.974782, passagem 43 | Considerar fonte, apresentação, confiança e diferenças de população | Revisão de escopo e viabilidade, não estimativa única de efeito |

Trechos exatos foram consultados pelo cortex. Demandas adicionais constam do
ledger de fontes #118 a #121 e da issue #6. Um status de ingestão não significa
que todos os resultados do paper tenham sido revisados.

## 11. Refinamentos anteriores preservados (2026-10-25)

Estes itens vieram da rodada anterior de pesquisa; não são novos resultados desta
revisão. As referências permanecem para rastrear sua origem:

1. Correção oferece explicação alternativa, não apenas negação (zettel-2380c5563456).
2. Reduzir circulação é o alvo, não prometer eliminar mentiras (zettel-54d0119ef2d3).
3. Data, fonte e origem declaradas; correções públicas (zettel-42e4b315c2e9,
   zettel-6665643e4258).
4. Ensinar como conferir, não só citar (zettel-09bc6d6de5b1).
5. Distribuição por nós de confiança, não broadcast frio (zettel-f104821f952e,
   zettel-3acbff87526c).
6. Grupos peer-to-peer como hipótese de confiança, não garantia (zettel-5f79aff68ee5).
7. Tempo é qualidade; resposta a rumores em circulação (zettel-17a30c45738b,
   zettel-c0fd69923b62).
8. Liderar com o fato, sem julgar quem acreditou (zettel-c23d8151b549).
9. Não exagerar conclusões ou resultados (zettel-8db56e296563).

## 12. Roadmap, próximos passos e limites

Mapa central e critérios de saída das fases em `../PLAN.md`, issue-mãe #16.
Os tickets estão no Project Sapix Impulses e nos milestones do repositório. Datas
são horizontes de revisão, não promessas de entrega ou resultados.

- Primeiro recorte aprovado: texto e links sobre alegações brasileiras com fontes
  documentais. Contrato de resposta em #17 (rascunho em
  [`contrato-de-resposta.md`](contrato-de-resposta.md)); corpus, fontes e evidência em #18.
- Arquitetura, orçamento e comparação de modelos em #19, com proposta em
  [`arquitetura.md`](arquitetura.md): fluxo aprovado, modelos e gasto adiados. Microsoft Decision-1.1 teve
  disponibilidade e preço verificados em 23/12/2026; a proposta o deixa fora da primeira
  versão. Cobertura por benefícios segue sem confirmação.
- Segurança, privacidade, correções e suspensão em #20, com regras em
  [`seguranca-e-privacidade.md`](seguranca-e-privacidade.md). Núcleo em #21 e instrumentação
  em #22, desenvolvidos juntos. Avaliação offline em #24, com as seis
  metas para avançar aprovadas pelo operador em 24/12/2026 ([`avaliacao.md`](avaliacao.md), seção 9).
- WhatsApp oficial em teste em #23, com viabilidade em
  [`viabilidade-whatsapp.md`](viabilidade-whatsapp.md); piloto consentido de impacto em #25. Não
  confundir avaliação offline com redução comprovada de disseminação.
- Caching e reutilização em #15: separar fontes/evidências de conclusões; similaridade
  recupera candidatos, não autoriza resposta. Base lida: *Release It!*, passagem 220,
  e *vCache: Verified Semantic Prompt Caching*, passagem 7. Medir falsos hits e economia.
- Página de checagens e transparência pública em #26. Expansão para vídeo, grupos e
  canais em #27, condicionada ao piloto; financiamento e parcerias em #28.
- Constituição e habilitação em #29, com nome #9 e estatutos #10 como sub-issues.
  A trilha jurídica não impede desenvolver e avaliar o núcleo offline.
- Esta rodada planeja a execução, não implementa software nem apresenta documentos.

Não-objetivos desta revisão: farm de contas, engajamento simulado, postagem real,
entrada em grupos, deploy, escolha de stack, limiares de sucesso sem referência ou
alteração dos estatutos.
