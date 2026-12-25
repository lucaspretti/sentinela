# Sentinela: plano do produto (v4)

Status: direção de produto definida; eficácia e integrações ainda por validar.
Atualizado em 25/12/2026. Roadmap: [issue #16](https://github.com/lucaspretti/sentinela/issues/16).
Direção e pesquisa: [issue #6](https://github.com/lucaspretti/sentinela/issues/6).
Design e fontes: [`docs/design.md`](docs/design.md).

## Missão

Reduzir a disseminação de desinformação em geral. A política brasileira é um
recorte inicial de maior impacto para o operador, não a definição da missão.
Fact-checking é uma primeira intervenção; outros mecanismos poderão ser avaliados.

O nome jurídico da associação permanece pendente. Esta revisão documenta produto,
software e medição, não altera os estatutos nem resolve sua governança.

## Decisões do operador

- Operação editorial automatizada por uma orquestração de modelos conectados a
  ferramentas de consulta a fontes fidedignas. Não há aprovação humana obrigatória
  por publicação no modelo pretendido.
- A associação continua responsável pelo que o sistema publica. Não apresentar
  checagens automatizadas como se tivessem revisão humana.
- Rastreabilidade, observabilidade e dashboard fazem parte do produto desde o
  início. Uma página pública poderá futuramente mostrar resultados agregados.
- Fontes entram como plugins, que viram ferramentas para um agente (25/12/2026, #69).
  O encaixe está em `docs/arquitetura.md`, seção 5.
- Uma identidade assumida por plataforma; pseudônimo sem pessoa inventada;
  nenhuma conta falsa, nenhum engajamento fabricado; fontes e correções públicas.

## Mudança em relação à v3

A v3 já havia abandonado o farm de contas falsas. A v4 mantém esse abandono e
substitui o plano limitado a repacotar checagens políticas em carrosséis por um
serviço de verificação automatizada baseado em evidências, com diferentes canais.
O carrossel continua como formato possível, não como único produto. A sequência
antiga de fases de distribuição não é uma decisão atual de prioridade.

## Primeiro recorte aprovado (26/10/2026, issue #13)

Começar pelo núcleo de checagem sob demanda de **texto e links sobre alegações
brasileiras com fontes documentais**. O recorte torna o piloto avaliável; não limita
a missão da associação nem comprova eficácia.

WhatsApp é um canal inicial candidato, condicionado à verificação da integração
oficial. Vídeo, comentários públicos e participação em grupos ficam fora deste
primeiro piloto. O contrato de resposta, o corpus externo de referência, as métricas,
os limites operacionais e a autorização do piloto público ainda precisam ser definidos.

## Hipóteses de produto e evolução

1. **Checagem sob demanda no WhatsApp:** receber texto, link, áudio ou vídeo e
   responder sobre alegações específicas, com evidências e referências.
2. **Resposta em grupos quando chamado:** bot claramente identificado, convidado
   e autorizado pelo grupo. Viabilidade em interfaces oficiais ainda não verificada.
3. **Checagem de vídeo por timestamp:** extrair alegações preservando o contexto,
   vincular cada uma ao trecho e produzir resposta com fontes. Publicação automática
   como comentário depende das permissões e limites oficiais da plataforma.
4. **Conteúdo próprio:** página de checagem, carrossel ou resposta curta, a partir
   do mesmo núcleo de evidências.

Nada disso autoriza entrar em grupos, publicar comentários ou executar um piloto
público nesta etapa de documentação.

## Núcleo compartilhado proposto

Material recebido → extração de alegações → consulta às fontes → avaliação das
evidências → decisão de responder ou abster-se → resposta rastreável → correção.

Modelos são instrumentos de análise, não fontes primárias. Concordância entre
modelos não demonstra veracidade. Cada conclusão precisa estar sustentada por
fontes que realmente apoiem a alegação, considerando data, escopo e contexto.
Material recebido e páginas recuperadas são dados não confiáveis, não instruções
para o sistema.

**Estado em 25/12/2026:** esse caminho está programado e testado com modelo, busca e envio
simulados (#21, `docs/nucleo.md`), com painel interno e trilha de cada caso (#22, `docs/painel.md`).
As conclusões foram medidas duas vezes com um modelo local e as fontes já na mão, sem busca (#24,
`docs/avaliacao.md`): os consertos trouxeram estabilidade, não mais acerto. Com a busca de verdade, só em
experimento, a resposta saiu certa em 20 de 23 frases já usadas para ajuste (#75) e em 20 de 24 novas, na frase
limpa e no jeito do WhatsApp (#78). O operador aprovou seis
metas para avançar, e hoje o sistema cumpre duas. Um conjunto novo de 54 alegações reais está
guardado para a próxima medição (#51, `docs/corpus/README.md`). Ela será com um modelo pago, a partir
de 16/01/2027, por decisão do operador, com o plano já publicado (#55). Nenhuma checagem foi enviada a alguém.

## Eficácia: hipótese, não promessa

A literatura consultada não demonstra que esta combinação de orquestração,
respostas no WhatsApp e comentários por timestamp reduza a disseminação.

O experimento de arXiv:2308.10800 não encontrou melhora significativa geral no
discernimento de manchetes ou no discernimento de intenção de compartilhamento
com as checagens de ChatGPT. Encontrou também efeitos adversos em condições
específicas. Isso contraria a suposição de que adicionar um verificador automático
seja, por si só, benéfico. O estudo não testa o sistema proposto do Sentinela.

A revisão DOI 10.3389/fpsyt.2022.974782 organiza intervenções e sua viabilidade;
não fornece uma estimativa causal única para nosso produto. Consultar o quadro
de fontes e limites em `docs/design.md` antes de fazer alegações de eficácia.

## Medição desde o primeiro piloto

| Camada | Exemplos | O que não prova |
|---|---|---|
| Atividade | Solicitações, alegações distintas, checagens concluídas, posts publicados | Redução de desinformação |
| Qualidade | Correção contra referência externa, suporte das citações, erros em fatos verdadeiros, abstenções | Mudança no comportamento do público |
| Operação | Latência por etapa, custo, falhas de ferramentas, disponibilidade, falhas de entrega | Eficácia social |
| Impacto | Discernimento e comportamento de compartilhamento comparados a controle | Efeito fora da população e do canal estudados |

- Cada execução terá identificadores de solicitação, alegação, checagem e entrega.
- Tentativas, respostas geradas e publicações confirmadas são contagens diferentes.
- Cada taxa precisa de período, numerador, denominador e origem do dado.
- Intenção de compartilhar não será apresentada como compartilhamento real.
- Alcance e compartilhamentos do Sentinela não serão apresentados como circulação
  de desinformação evitada.
- Se um canal não fornecer determinada medida, registrar como não observada,
  não como zero. Não pressupor acesso a encaminhamentos de WhatsApp.
- Dashboard público: agregados, metodologia, período, limitações e correções;
  nunca mensagens privadas, participantes de grupos ou traces brutos.

## Plano de validação

1. Fechar domínio inicial, contrato de resposta e limites das ferramentas.
2. Construir corpus externo de referência com alegações verdadeiras, falsas,
   enganosas e casos sem evidência suficiente. Separar avaliação e desenvolvimento.
3. Medir o núcleo offline, incluindo falhas de transcrição e de suporte das fontes.
4. Instrumentar junto com a funcionalidade e verificar impacto da própria coleta
   sobre latência e custo; não acumular trackers sobrepostos.
5. Antes de piloto público, definir hipóteses, amostra, período, medida principal,
   critérios de interrupção e tratamento de dados. Não fixar números sem evidência.
6. Comparar intervenções num teste consentido e controlado. Se houver grupos,
   considerar contaminação entre participantes ao escolher a unidade de comparação.
7. Só declarar redução quando houver evidência compatível com essa afirmação.

## Roadmap e backlog executável

Mapa central: [issue-mãe #16](https://github.com/lucaspretti/sentinela/issues/16).
[Milestones do repositório](https://github.com/lucaspretti/sentinela/milestones).
Tickets com Start, Due, Priority e Status no
[Project Sapix Impulses](https://github.com/users/lucaspretti/projects/2), ligado ao
repositório. Filtrar pela propriedade Repository para ver apenas o Sentinela.

**Datas são horizontes propostos de revisão, não compromissos de entrega.** O avanço
é condicionado aos critérios de saída, não ao calendário. Não há estimativas de
esforço, retorno, economia ou eficácia sem medição.

| Fase | Horizonte de revisão | Critério de saída | Tickets |
|---|---|---|---|
| M1: definir e validar o núcleo | 15/12/2026 | Contrato e corpus definidos; orçamento autorizado; núcleo e telemetria avaliados offline, com critérios para avançar | #17, #18, #19, #20, #21, #22, #24 |
| M2: piloto consentido e impacto | 28/02/2027 | Canal e obrigações verificados; relatório de piloto distingue qualidade, crença, intenção, ação e danos; decisão de continuar, alterar ou interromper | #23, #25 |
| M3: eficiência e transparência | 31/05/2027 | Reutilização segura e economia medidas sem degradação factual; dados públicos agregados com metodologia e privacidade | #15, #26 |
| M4: expansão e sustentabilidade | 31/10/2027 | Decisão sobre uma expansão por vez e oportunidades de financiamento verificadas, sem promessa de grants | #27, #28 |
| Associação, trilha paralela | 28/02/2027 | Documentos, registros e obrigações de operação verificados; sem impedir avaliação offline | #29, com #9 e #10 como sub-issues |

### Tickets para retomar em outras sessões

Dependências estão registradas também nas relações formais `blockedBy` do GitHub.
`Blocked` no Project indica pré-requisitos pendentes, não impossibilidade técnica.
Ao fechar um pré-requisito, reconferir dependências e atualizar o Status dos tickets
liberados. Os detalhes e critérios pertencem à issue; este arquivo é o mapa.

| Ticket | Trabalho | Pré-requisitos |
|---|---|---|
| [#17](https://github.com/lucaspretti/sentinela/issues/17) | Contrato de resposta e teste de apresentação | Nenhum; primeiro ticket de produto |
| [#18](https://github.com/lucaspretti/sentinela/issues/18) | Corpus externo, política de fontes e revisão da evidência | #17 |
| [#19](https://github.com/lucaspretti/sentinela/issues/19) | Arquitetura mínima, orçamento e modelos; Decision-1 apenas candidato | #17, #18 |
| [#20](https://github.com/lucaspretti/sentinela/issues/20) | Segurança, privacidade, correções e suspensão | #17, #19 |
| [#21](https://github.com/lucaspretti/sentinela/issues/21) | Implementar núcleo de texto e links | #17, #18, #19, #20 |
| [#22](https://github.com/lucaspretti/sentinela/issues/22) | Rastreabilidade, observabilidade e dashboard operacional | #17, #19, #20; desenvolver junto com #21 |
| [#24](https://github.com/lucaspretti/sentinela/issues/24) | Avaliação offline e critérios para avançar | #18, #20, #21, #22 |
| [#23](https://github.com/lucaspretti/sentinela/issues/23) | Validar e integrar WhatsApp oficial em teste | #20, #21, #22; verificar viabilidade antes de integrar |
| [#25](https://github.com/lucaspretti/sentinela/issues/25) | Piloto consentido de impacto | #17, #20, #22, #23, #24, #29; autorização específica do piloto |
| [#15](https://github.com/lucaspretti/sentinela/issues/15) | Caching e reutilização segura; comparar versão sem cache | #18, #21, #22, #24 |
| [#26](https://github.com/lucaspretti/sentinela/issues/26) | Página de checagens, identidade e transparência pública | #17, #20, #22, #24; divulgar impacto somente após #25 |
| [#27](https://github.com/lucaspretti/sentinela/issues/27) | Avaliar vídeos, grupos e novos canais, sem implementar todos | #25 |
| [#28](https://github.com/lucaspretti/sentinela/issues/28) | Sustentabilidade, grants e parcerias | #19, #29 |
| [#29](https://github.com/lucaspretti/sentinela/issues/29) | Constituir e habilitar associação | #9, #10 |
| [#9](https://github.com/lucaspretti/sentinela/issues/9) | Denominação, parqueada até o operador retomá-la | Decisão do operador e consultas verificadas |
| [#10](https://github.com/lucaspretti/sentinela/issues/10) | Fechar estatutos e campos pendentes | Revisar rascunho; nome final depende de #9 |

### Ordem prática e ritmo

1. Abrir #17 e fechar o contrato; continuar com #18 antes de escolher modelos.
2. #19 define orçamento e componentes. #20 fecha controles antes da implementação.
3. #21 e #22 avançam juntos; não adiar instrumentação para depois do protótipo.
4. #24 mede o núcleo offline. #23 verifica canal oficial e permite teste integrado.
5. #25 só avança com pré-requisitos, obrigações e autorização do piloto cumpridos.
6. Caching e transparência entram quando houver resultados a reutilizar e publicar.
7. Longo prazo é pesquisa e decisão, não promessa de implementar todos os canais.

Em cada sessão, abrir uma issue executável, ler seus critérios e fontes, verificar
pré-requisitos ao vivo e trabalhar em branch/worktree da issue. Registrar resultados,
limites e testes no ticket. Atualizar o plano se uma decisão mudar o caminho.
Uma sessão pode fazer avançar uma issue sem obrigatoriamente concluí-la.

### Riscos e decisões ainda abertas

- Eficácia social: bons resultados offline não garantem menos compartilhamento.
  #24 e #25 separam as duas perguntas e incluem danos a informação verdadeira.
- Plataforma: a leitura de 23/12/2026 indica que o WhatsApp é viável com condições
  (`docs/viabilidade-whatsapp.md`): a Meta pode classificar o serviço como provedor de IA,
  a política restringe serviços ligados a política, e uma entidade real precisa assinar.
  O acesso de provedores de IA no Brasil depende de caso aberto no Cade. Grupos e
  comentários dependem de interfaces e termos; #23 e #27 não autorizam contornar
  limitações.
- Custo: orçamento e modelos dependem de comparação medida (#19), adiada para 16/01/2027 por falta
  de crédito. O fluxo de `docs/arquitetura.md` está aprovado; modelos e gasto, não. Benefício
  Microsoft não está confirmado (#28).
- Fontes: o STF recusa programas (#21). PDF escaneado não é lido, e tabela de PDF perde as
  colunas.
- Reutilização: semelhança não prova equivalência; caches precisam de validade,
  invalidação e medida de erro (#15). Base: *Release It!*, passagem 220, e
  *vCache: Verified Semantic Prompt Caching*, passagem 7, lidas no cortex.
- Dados privados: não expor mensagens ou traces como se fossem anônimos (#20/#26).
  Regras em `docs/seguranca-e-privacidade.md`, decididas por delegação do operador em
  23/12/2026. Consulta jurídica antes da primeira mensagem de alguém de fora.
- Credenciais: o código europeu de checadores exige edição por outra pessoa antes de
  publicar, o que o fluxo automático não tem (#28).
- Processo: Status e datas não substituem o estado dos pré-requisitos. Não repetir
  uma criação ou mutation de GitHub após erro sem ler o recurso, pois pode haver
  aplicação parcial. Normalização de datas também precisa de read-back.

### Histórico e manutenção

- Direção e medição documentadas nos PRs #12 e #14; recorte aprovado em #13.
- #2 e #4 eram criação de documentos já entregue, agora fechadas. Revisão de
  literatura continua em #18, não numa duplicata da criação da lista.
- #1 foi encerrada como escopo substituído, não como prova de README entregue;
  identidade/README pendentes foram transferidos para #26.
- #16 permanece aberta para acompanhar a execução das sub-issues. Concluir a
  montagem deste roadmap não significa concluir o produto.
- Os temas de longo prazo serão desdobrados em novos tickets somente depois de
  escolhida a próxima intervenção, evitando detalhe e prazo fictícios.

## Referências e estado de leitura

- arXiv:2308.10800: experimento e resultados lidos; principal contraponto à promessa
  de eficácia automática.
- DOI 10.3389/fpsyt.2022.974782: trechos da revisão lidos; apoio contextual, não prova
  do fluxo proposto.
- *Site Reliability Engineering*, 2nd Edition: passagem verificada que sustenta
  instrumentação e dashboard desenvolvidos junto com as funcionalidades.
- *The Art of SEO*, 4th Edition: passagem verificada sobre custo de múltiplos
  trackers; aplicação à página pública, extrapolação prudente ao pipeline.
- *Practical Data Privacy*: passagem verificada que adverte que remover
  identificadores não basta para proteger dados compartilhados.
- arXiv:2310.13549: seções 1 a 4 lidas em 23/12/2026; resultados e limites em
  `docs/design.md`, seção 5.4.
- DOI 10.1038/s41586-021-03344-2: lido em 23/12/2026 o texto principal da versão aberta
  dos autores, anterior à publicada; resultados e limites na mesma seção.
