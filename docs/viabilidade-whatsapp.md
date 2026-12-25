# Viabilidade do WhatsApp como canal

Versão 0.1, 23/12/2026. Issue #23, só a parte de leitura.

Tudo foi lido em 23/12/2026 nas páginas ligadas em cada linha. Nenhuma conta foi criada,
nenhuma mensagem foi enviada e nada foi perguntado à Meta. Isto é leitura de regras, não
parecer jurídico.

## 1. Conclusão

**Viável, com três condições.** Há precedente direto: a
[Fátima, do Aos Fatos](https://www.aosfatos.org/noticias/aos-fatos-lanca-fatima-30-expansao-do-chatbot-com-ia-generativa),
responde com IA generativa no WhatsApp desde 2024, teve apoio do próprio WhatsApp e
[seguia no ar nas eleições de 2026](https://www.aosfatos.org/noticias/aos-fatos-eleicoes-2026-tempo-real-investigacoes-ferramentas-IA).

1. **A Meta decide se o Sentinela é "provedor de IA".** Se decidir que sim, é preciso
   pedir acesso a ela, cada mensagem custa USD 0,0625 em vez de USD 0,0068, e o Brasil só
   fica liberado enquanto valer a medida do Cade.
2. **O Sentinela precisa provar que é checagem apartidária**, porque a política proíbe
   serviços ligados a política.
3. **Uma entidade real tem de assinar.** A conta exige dados corretos do responsável.

Nenhuma delas impede construir e testar agora. Todas precisam estar resolvidas antes de um
piloto com o público.

## 2. As duas regras que podem barrar o projeto

### Provedores de IA

Os [termos da plataforma](https://www.whatsapp.com/legal/business-solution-terms), seção
4.7, proíbem provedores e desenvolvedores de IA de oferecer essa tecnologia quando ela é a
função principal, e não acessória. **Quem define é a Meta, a seu critério.** Há exceção
para países em que ela é legalmente obrigada a permitir.

| A favor de não ser "provedor de IA" | Contra |
|---|---|
| O serviço é checar uma alegação com fontes, não conversar com um modelo | A resposta é gerada por modelo, sem pessoa no meio |
| Não responde a perguntas gerais nem dá opinião | A decisão é da Meta e pode mudar |
| A Fátima usa IA generativa no WhatsApp desde 2024 | A Fátima responde com o acervo de uma redação; o Sentinela conclui sozinho |

**No Brasil a exceção existe por ordem do Cade, e o caso está aberto:**

| Data | O que aconteceu |
|---|---|
| 12/01/2026 | A Superintendência do Cade [suspende os novos termos](https://www.gov.br/cade/pt-br/assuntos/noticias/cade-abre-inquerito-contra-meta-e-aplica-medida-preventiva-suspendendo-novos-termos-do-whatsapp-sobre-ia) |
| Janeiro | A Justiça Federal no DF [derruba a suspensão](https://tecnoblog.net/noticias/justica-libera-restricoes-do-whatsapp-para-ias-concorrentes), segundo a imprensa |
| 04/03/2026 | O Tribunal do Cade [mantém a medida, por unanimidade](https://www.gov.br/cade/pt-br/assuntos/noticias/tribunal-do-cade-mantem-medida-preventiva-sobre-novos-termos-de-uso-do-whatsapp) |
| 11/03/2026 | A Meta libera o Brasil [e passa a cobrar](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers) |
| 23/04/2026 | O Cade [mantém multa diária](https://www.gov.br/cade/pt-br/assuntos/noticias/cade-mantem-multa-diaria-contra-meta-e-whatsapp-por-descumprimento-de-medida-preventiva) e diz que o acesso deve ser sem cobrança adicional |
| Fim de abril | A Justiça Federal em São Paulo [suspende a multa](https://tecnoblog.net/noticias/justica-impede-cade-de-multar-meta-por-limitar-ias-no-whatsapp) e manda conciliar, segundo a imprensa |
| 11/12/2026 | O Cade [abre processo administrativo](https://www.gov.br/cade/pt-br/assuntos/noticias/cade-instaura-processo-administrativo-contra-a-meta-por-restricoes-a-oferta-de-servicos-de-inteligencia-artificial-no-whatsapp). Ainda não há decisão final |

Na União Europeia, a Comissão [ordenou acesso gratuito](https://competition-policy.ec.europa.eu/about/news/commission-imposes-interim-measures-meta-preserve-free-access-whatsapp-rival-ai-assistants-2026-06-09_en)
em junho de 2026, também de forma provisória. A página da Meta aplica isso a usuários com
número desses países.

### Uso político

A [política de mensagens](https://whatsappbusiness.com/policy/) proíbe partidos, políticos,
candidatos e campanhas, e também **"entities that offer services related to politics"**.
Lida ao pé da letra, a frase poderia alcançar quem checa alegações políticas.

Na prática, o WhatsApp [diz](https://faq.whatsapp.com/5059120540855664) que mais de 50
organizações de checagem usam seus produtos para empresas e lista seis brasileiras: AFP
Checamos, Lupa, Aos Fatos, Estadão Verifica, UOL Confere e Reuters. **São organizações
ligadas à IFCN, a rede internacional de checadores. O Sentinela não é.** O risco restante é
ser confundido com serviço político.

O que reduz o risco: missão contra desinformação em geral, nenhum trabalho para partido ou
candidato, metodologia pública e correções visíveis.

A mesma política exige que quem publica principalmente notícias esteja registrado como
página de notícias no Facebook. Falta saber se isso alcança um serviço de checagem.

## 3. Matriz de viabilidade

| Tema | Regra atual | Para o Sentinela |
|---|---|---|
| Conversa um a um | Resposta livre [até 24 horas](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages) após a última mensagem da pessoa. Depois, só modelo aprovado | Atende: a pessoa sempre começa |
| Consentimento | Só contatar quem [deu o número e autorizou](https://whatsappbusiness.com/policy/) mensagens posteriores | Atende sob demanda. **Correção depois de 24 horas** exige modelo aprovado e autorização prévia |
| Sem pessoa no meio | Automação é permitida, com [caminho claro para ajuda](https://whatsappbusiness.com/policy/): e-mail, telefone, site ou formulário também valem | Atende com e-mail ou formulário de contestação. Não exige atendente na conversa |
| Identidade | Dados corretos, sem se passar por outro nem [enganar sobre a natureza do serviço](https://whatsappbusiness.com/policy/) | Coerente com as regras do projeto. O responsável real precisa constar |
| Nome exibido | Passa por [verificação](https://developers.facebook.com/documentation/business-messaging/whatsapp/display-names) quando o limite de envio sobe | Depende do nome (#9) |
| Conta | [Portfólio de empresa na Meta](https://www.whatsapp.com/legal/business-solution-terms), política de privacidade publicada e contato de suporte | Falta a associação (#29) e a política (#20) |
| Limite de envio | 250 pessoas por dia no início, [só para mensagens fora da janela de 24 horas](https://developers.facebook.com/documentation/business-messaging/whatsapp/messaging-limits) | Não limita respostas a quem escreveu |
| Tamanho | [4.096 caracteres](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/text-messages) por texto | Folga para a versão curta |
| Receber mensagens | Servidor público com [certificado válido](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint) e assinatura em cada aviso | Exige hospedagem. Validar a assinatura sempre |
| Avisos repetidos | A Meta [repete por até 7 dias](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview) e pode duplicar | Tratar cada mensagem uma única vez |
| Teste | Número de teste criado com o aplicativo, [até 5 destinatários, sem custo](https://developers.facebook.com/docs/whatsapp/getting-started/signing-up) | Serve para a demonstração que a #23 pede |
| Grupos | [Conta oficial verificada](https://developers.facebook.com/documentation/business-messaging/whatsapp/groups), grupos criados pela empresa, no máximo 8 participantes | **Não serve para entrar em grupos de família ou de bairro**, a hipótese da seção 3.2 do design. Fica registrado para a #27 |

### O que dá para observar

| Medida | Disponível? |
|---|---|
| Enviada, entregue, falhou | [Sim](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/status) |
| Lida | Sim, mas às vezes chega só "lida", sem "entregue". Contar como entregue |
| A mensagem recebida foi encaminhada | [Sim](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/text), com marca própria quando passou de 5 encaminhamentos |
| A resposta do Sentinela foi encaminhada | **Não observada** |
| A pessoa deixou de compartilhar o boato | **Não observada** |

A marca de encaminhamento é uma novidade útil: indica que o boato já circulava muito, sem
identificar ninguém.

## 4. Custo de entrega

Valores por mensagem entregue a número brasileiro. A pessoa não paga e as mensagens dela não
são cobradas.

| Classificação | Preço | 1.000 checagens por mês | 5.000 checagens por mês |
|---|---:|---:|---:|
| Empresa comum | [USD 0,0068](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing), com 1.000 grátis por mês | USD 0 | USD 27 |
| Provedor de IA | [USD 0,0625](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers) | USD 62,50 | USD 312,50 |

Supõe **uma mensagem por checagem**. A página de provedores de IA não menciona cota grátis.
Para comparar, a análise com modelo barato foi estimada em USD 0,037 por checagem em
[`arquitetura.md`](arquitetura.md). Como provedor de IA, entregar custaria mais que checar.

Consequência para o [contrato](contrato-de-resposta.md): resposta curta numa única mensagem,
e detalhes por link para uma página, não em mensagens seguidas.

## 5. Privacidade

- As mensagens [chegam abertas à Meta](https://developers.facebook.com/documentation/business-messaging/whatsapp/data-privacy-and-security),
  que as processa em nome da empresa e guarda por até 30 dias. A política de privacidade do
  Sentinela precisa dizer isso.
- Os [termos](https://www.whatsapp.com/legal/business-solution-terms), seção 4.1, proíbem
  montar perfil de pessoas e repassar dados a terceiros, salvo a um fornecedor autorizado. A
  seção 4.7 permite que esse fornecedor seja de IA, desde que os dados não treinem modelos.
  Mandar o texto a um modelo externo depende disso e precisa constar no contrato (#20).
- O usuário pode ter nome de usuário e [não mostrar o telefone](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-scoped-user-ids).
  O sistema deve usar o identificador próprio que a Meta fornece, o que também reduz dado
  pessoal guardado.

## 6. Canais de reserva

| Canal | A favor | Contra |
|---|---|---|
| Telegram | [Gratuito para quem desenvolve](https://core.telegram.org/bots); os [termos](https://telegram.org/tos/bot-developers) exigem política de privacidade, proíbem juntar dados para treinar modelos e não trazem regra contra serviços de IA | Alcance menor. O WhatsApp está em [98,3% dos celulares no Brasil](https://www.mobiletime.com.br/noticias/01/07/2026/whatsapp-cobra-respostas) |
| Página própria | Sem intermediário, serve também para os detalhes e as correções | A pessoa precisa sair da conversa; exige hospedagem |

A Fátima usa os três. Automação não oficial do WhatsApp continua fora de questão.

## 7. O que a pesquisa diz sobre esse canal

[Kazemi et al., 2022](https://misinforeview.hks.harvard.edu/article/research-note-tiplines-to-uncover-misinformation-on-encrypted-platforms-a-case-study-of-the-2019-indian-general-election-on-whatsapp/)
compararam o que as pessoas mandaram a um número de checagem no WhatsApp com o que circulou
em grupos públicos, na eleição indiana de 2019.

- **O canal recebe o que viraliza:** 67% das imagens e **23% dos textos** compartilhados mais
  de 100 vezes nos grupos apareceram no número de checagem.
- **Recebe cedo:** 38,9% dos compartilhamentos de imagens e 32% dos de textos nos grupos
  ocorreram depois do envio ao número. É o máximo que uma resposta imediata poderia alcançar,
  não um efeito medido.
- Os autores recomendam filtrar spam e limitar pedidos por pessoa.

**Para o Sentinela:** começar só com texto e links deixa de fora a parte que o canal mais
recebe, que é imagem. Não muda o recorte aprovado, mas pesa na ordem da #27. Um experimento com a frase
escrita na imagem está em [`avaliacao.md`, seção 16](avaliacao.md#16-a-frase-escrita-numa-imagem).

**Limites:** um país, uma eleição, sem medir efeito da resposta sobre quem perguntou. Lidos
resumo, implicações e boa parte dos resultados; métodos e apêndices não.

## 8. Recomendação

1. **Manter o WhatsApp como canal principal**, com Telegram e página própria de reserva.
2. **Construir o núcleo sem depender de canal.** Se a Meta ou o Cade mudarem o quadro, troca-se
   só a entrega.
3. **Testar com o número gratuito** quando o núcleo existir (#21), já com limite de pedidos
   por pessoa.
4. **Perguntar à Meta por escrito, antes do piloto,** se o Sentinela é provedor de IA. A
   [página dela](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers)
   dá um e-mail para isso e pede o número da conta e um site. Só faz sentido depois da
   associação e da página existirem, e só com autorização do operador.

**O que faria rever a decisão:** decisão final do Cade contra o acesso, recusa da Meta ou
classificação como provedor de IA com volume alto.

## 9. O que falta para fechar a #23

- Resposta da Meta sobre a classificação e sobre a regra de uso político.
- Demonstração em teste: receber, responder e confirmar entrega, com rastreabilidade. Depende
  de #20, #21 e #22.
- Reler termos e preços ao retomar: a Meta alterou a página de provedores de IA pela última
  vez em 15/12/2026.
