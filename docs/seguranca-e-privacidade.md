# Segurança, privacidade, correção e parada

Versão 0.7, 26/12/2026. Issues #20, #21, #85, #86, #88 e #91.

**Os controles que não dependem de modelo estão programados e testados** (#21): ver
[`nucleo.md`](nucleo.md), inclusive o que não foi provado. Nada está em uso. O operador delegou as sete escolhas da seção 9,
pedindo que fossem decididas pelo que os livros sustentam. Elas estão tomadas, com fonte e
contraponto, e ele pode rever qualquer uma. A parte legal é leitura das normas, não parecer
jurídico.

## 1. As cinco regras

1. **Contar com o modelo ser enganado.** A segurança vem do que ele não pode fazer, não da
   promessa de que vai resistir.
2. **Guardar a checagem, não a pessoa.** O texto recebido some; fica a alegação, sem dado
   pessoal, e as fontes.
3. **Não montar histórico por pessoa.** O que alguém manda checar pode revelar sua opinião
   política.
4. **Todo erro confirmado vira correção visível** no mesmo canal, com o motivo.
5. **Qualquer dúvida grave para o sistema, e só uma pessoa religa.**

## 2. Modelo de ameaças

| ID | Ameaça | O que pode acontecer | Controle | O que sobra de risco |
|---|---|---|---|---|
| A1 | Página com ordens escondidas para o modelo | Conclusão trocada | Modelo que lê páginas não tem ferramentas; trechos entram marcados como dado; a etapa de conferência rejeita citação inexistente | O modelo ainda pode concluir errado com citação real |
| A2 | Mensagem do usuário com ordens | Mudar formato, tirar o aviso, revelar instruções | Aviso, rótulo e fontes são montados por código, fora do alcance do modelo | Texto do motivo pode sair estranho |
| A3 | Fonte falsa com cara de oficial | Falso "Confirmado" | Endereço e data conferidos por código; [política de fontes](politica-de-fontes.md); órgão competente vale mais que cópia | Site falso novo e bem feito |
| A4 | Uso do Sentinela como selo | Print falso ou recortado de uma resposta | Resposta repete a alegação por extenso e leva a uma página da checagem | Quem vê só o print não confere |
| A5 | Enxurrada de pedidos | Custo e fila | Limite por pessoa, teto diário de gasto, tamanho máximo de mensagem | Serviço indisponível por um tempo |
| A6 | Dado pessoal em registro ou fornecedor | Exposição de quem perguntou ou de terceiros | Seção 4: remoção antes de enviar, registro sem texto recebido | Nome citado dentro da alegação |
| A7 | Link que aponta para a rede interna ou para arquivo perigoso | Acesso indevido ao servidor | Só endereços públicos; nova conferência a cada redirecionamento; sem executar arquivos nem páginas; PDF lido em processo separado, limitado e sem chaves | Falha grave na biblioteca que lê PDF |
| A8 | Roubo de chave | Gasto e envio em nome do projeto | Uma chave por serviço, com o mínimo de permissão e limite de gasto; troca rápida | Uso até ser percebido |
| A9 | Resposta errada sobre pessoa identificável | Dano à honra | Não checar vida íntima nem pessoa sem papel público no assunto; não julgar quem é citado; contestação com pessoa | Erro sobre figura pública |
| A10 | Fornecedor muda o modelo ou cai | Qualidade cai sem aviso | Versão do modelo registrada; repetir os testes a cada troca; reserva de outro fornecedor | Mudança silenciosa no fornecedor |
| A11 | Aviso falso fingindo ser do WhatsApp | Processar mensagem inventada | Validar a assinatura de cada aviso; tratar cada mensagem uma vez | Chave da assinatura vazada |
| A12 | Pedidos coordenados para derrubar uma checagem | Correção indevida | Volume de pedidos não decide; só evidência nova decide | Tempo da pessoa que analisa |

**Por que a regra 1.** Um estudo com atacantes que se adaptam à defesa
([Nasr et al., 2025](https://arxiv.org/abs/2510.09023)) atacou 12 proteções publicadas e
passou pela maioria com mais de 90% de sucesso, embora a maior parte delas tivesse relatado
taxa de ataque perto de zero.
Marcar o texto como dado ajuda, mas não é garantia. O padrão do
[modelo isolado](https://arxiv.org/abs/2506.08837), que lê conteúdo suspeito sem poder agir,
limita o estrago mesmo quando a proteção falha.

## 3. Permissões e limites

| Parte | Pode | Não pode |
|---|---|---|
| Modelo que entende a alegação | Ler o texto já filtrado e devolver campos fixos | Buscar, abrir endereço, enviar, ver identificador da pessoa |
| Modelo que conclui | Ler trechos numerados e devolver conclusão, motivo e números | O mesmo |
| Programa de busca e leitura | Consultar a busca e abrir páginas públicas | Entrar com senha, executar conteúdo, acessar rede interna |
| Programa de resposta | Montar e enviar a quem perguntou | Iniciar conversa, escrever a terceiros |
| Registro | Guardar o que a seção 4 permite | Guardar texto recebido, telefone ou chave |

**Limites por checagem:** quatro buscas, oito páginas e 40 mil tokens, como na proposta de
arquitetura, mais tempo máximo e tamanho máximo por página. A segunda rodada de busca tem mais
quatro páginas, e até quatro endereços que não servem não gastam vaga: nunca mais de 16 tentados.
Passou do limite, para e registra falha.

**Chaves:** fora do repositório e dos registros, uma por serviço, com troca documentada. Nenhuma
chave aparece no texto enviado a um modelo.

Exceção, só em experimento: a checagem de loja ([#69](https://github.com/lucaspretti/sentinela/issues/69)), quando a busca é a do Tavily, usa a chave do Tavily do operador, que serve
também a outro uso dele. Ela é lida do cofre na hora, fica só na memória do programa e não passa para os outros que ele chama. Acaba
quando a associação tiver a própria conta.

## 4. Dados

| Dado | Para quê | Vai a fornecedor de IA? | Quando apagar |
|---|---|---|---|
| Identificador da pessoa no canal | Responder | Não | Quando fecha a janela de resposta do canal, salvo pedido de aviso de correção |
| Texto recebido | Extrair a alegação | Só depois de filtrado | Depois da resposta entregue ou da falha, salvo as três exceções abaixo |
| Alegação delimitada, sem dado pessoal | Checagem e reaproveitamento | Sim | Fica com a checagem |
| Páginas e trechos públicos | Provar a conclusão | Sim, os trechos | Fica com a checagem |
| Registro da execução | Medir e investigar | Não | Prazo a definir com a consulta jurídica; nunca contém texto recebido nem identificador |
| Resumo do id da mensagem que enviamos | Saber se a resposta chegou. O id traz o telefone de quem recebeu, por isso só um resumo com chave | Não | Quando o canal confirma, ou em oito dias |
| Contestação e contato | Analisar e responder | Não | Depois de resolvida, mais o prazo legal que a consulta jurídica indicar |
| Contagens agregadas | Painel e transparência | Não | Permanentes, sem grupos pequenos que identifiquem alguém |

**Não coletar:** nome do contato, foto, grupo de origem, localização ou lista de pedidos por
pessoa. Para limitar abuso, basta um contador temporário por identificador, sem o conteúdo.

**Quando o texto recebido pode ficar.** Sem ele, não dá para investigar um erro na etapa que
entende a alegação. São três casos, sempre já filtrado:
- participante de teste interno, que concordou antes;
- pessoa que autorizou, numa pergunta separada, o uso para melhorar o serviço;
- pessoa que contestou a resposta, até a contestação terminar.

Quem autorizou pode voltar atrás, e o texto é apagado.

**Filtro antes de enviar:** o código remove telefone, e-mail, documento, endereço e conta. Nome
de pessoa é mais difícil. Por isso há uma **regra de escopo, que olha o assunto e o papel, não a
fama**. Checa-se a alegação sobre o que alguém fez ou decidiu num papel público e que um documento
possa provar. Não se checa vida íntima, nem de figura pública, nem conduta de quem não tem papel
público no assunto. O que é recusado não é guardado.

**Trocar nome por código não torna o dado anônimo.** Enquanto der para ligar de volta à pessoa,
continua sendo dado pessoal, com prazo e exclusão (*Practical Data Privacy*, Jarmul, 2023;
*Building Secure and Reliable Systems*, Adkins et al., 2020).

**Exclusão a pedido:** precisa alcançar cópias, registros e fornecedores. A Meta guarda
mensagens por até 30 dias, e os fornecedores de IA também têm prazo próprio, como registrado em
[`viabilidade-whatsapp.md`](viabilidade-whatsapp.md) e [`arquitetura.md`](arquitetura.md). A
política de privacidade precisa dizer isso.

## 5. Normas que se aplicam

| Norma | O que pesa aqui | Dúvida em aberto |
|---|---|---|
| [Proteção de dados da União Europeia (RGPD), art. 3](https://gdpr-info.eu/art-3-gdpr/) | Alcança entidade estabelecida na União, mesmo com usuários no Brasil | Vale a partir da constituição da associação (#29) |
| [RGPD, art. 9](https://gdpr-info.eu/art-9-gdpr/) | Dado que revele opinião política é categoria especial, proibida salvo exceções | Qual exceção usar |
| [RGPD, art. 35](https://gdpr-info.eu/art-35-gdpr/) | Avaliação de impacto antes de tratamento de alto risco | Fazer antes do piloto é o caminho prudente |
| [RGPD, art. 33](https://gdpr-info.eu/art-33-gdpr/) | Vazamento: avisar a autoridade em até 72 horas, se houver risco | Quem avisa |
| [LGPD, arts. 3, 5 e 11](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm) | Vale para serviço oferecido a pessoas no Brasil, seja qual for o país da sede; opinião política é dado sensível | Base legal |
| [Resolução ANPD 15/2024, art. 6](https://www.in.gov.br/en/web/dou/-/resolucao-cd/anpd-n-15-de-24-de-abril-de-2024-556243024) | Incidente com risco relevante: três dias úteis | Conta em paralelo com as 72 horas |
| [Regulamento europeu de IA, art. 50](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50) | Vale desde 02/08/2026. Avisar que é IA na primeira interação; texto de interesse público publicado sem revisão humana precisa ser identificado como gerado por IA | Marcação legível por máquina: a quem cabe |
| [Lei 13.188/2015, Brasil](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13188.htm) | Direito de resposta: sem atendimento em 7 dias, cabe ação | Se o Sentinela é "veículo de comunicação social" |
| [Lei Orgânica 2/1984, Espanha](https://www.boe.es/buscar/act.php?id=BOE-A-1984-7248) | Retificação publicada em até 3 dias | A mesma |

Há exceções para fins jornalísticos no [RGPD, art. 85](https://gdpr-info.eu/art-85-gdpr/), e na
LGPD, art. 4. **Não contar com elas** até haver consulta jurídica.

O aviso fixo passa a ser "Checagem feita por inteligência artificial, sem revisão humana, <data>.",
no [contrato](contrato-de-resposta.md), para atender o que o art. 50 pede. Nas respostas que uma pessoa mudou, o
aviso continua, com "sem outra revisão humana", e uma linha diz o que ela fez
([contrato, seção 4.1](contrato-de-resposta.md#41-rótulos-ícones-e-aviso)).

## 6. Correção e contestação

**Quem analisa é uma pessoa.** O sistema não tem revisão humana antes de publicar. Contestação
é outra coisa: julgar se o próprio sistema errou não pode ficar com ele. Os passos 1 a 4 têm comando:
[Corrigir uma resposta](nucleo.md#corrigir-uma-resposta). Receber por e-mail, avisar e publicar a lista ainda são manuais.

1. **Receber:** e-mail ou formulário, indicado na página de cada checagem e no perfil do canal.
   Registrar data e o que foi apontado.
2. **Suspender, se houver indício sério:** a checagem sai de circulação e do reaproveitamento,
   e a página mostra "em revisão".
3. **Decidir pela evidência**, não pelo número de pedidos nem por quem pede. Quem analisa vê
   primeiro a alegação, as fontes e o erro apontado, registra uma avaliação, e só depois vê quem
   pediu e quantos pediram.
4. **Corrigir:** nova versão ligada à anterior, com nota que diz o que estava errado e por quê. A nota
   sai na própria resposta e não cita quem avisou. A versão antiga continua visível, marcada.
5. **Avisar no mesmo canal** quem recebeu, se a pessoa pediu para ser avisada.
6. **Aprender:** o caso vira teste antes de a correção ser encerrada.
7. **Publicar a lista** de correções.

| Tipo | Exemplo | Nota pública? |
|---|---|---|
| Forma | Erro de digitação | Não |
| Acréscimo | Fonte nova, mesma conclusão | Sim, como atualização |
| Substancial | Muda a conclusão ou a fonte não sustentava a frase | Sim, com explicação |

**Prazo de trabalho:** responder a pessoa ou organização citada em até 3 dias, o mais
curto dos prazos legais acima.

**A tensão com a privacidade.** Avisar quem recebeu uma resposta errada exige guardar o
identificador. A saída é perguntar: "Quer ser avisado se esta checagem mudar?". Só
quem aceita fica guardado, e só para isso. No WhatsApp, passadas 24 horas, o aviso depende de
modelo de mensagem aprovado.

## 7. Parada

| Nível | O que para | Exemplo |
|---|---|---|
| 1 | Uma checagem | Contestação com indício sério |
| 2 | Uma fonte ou um tema | Site oficial invadido |
| 3 | Todas as respostas novas | Falha na conferência de citações |
| 4 | Tudo, com troca de chaves | Vazamento ou conta tomada |

**Param sozinhos, sem precisar de número calibrado,** porque o aceitável é zero:
- dado pessoal numa resposta ou página publicada;
- resposta sem aviso de automação ou sem fonte;
- citação publicada que não existe na fonte guardada;
- envio a quem não perguntou;
- chave em registro ou em texto enviado a modelo.

**Param ao atingir limite:** teto diário de gasto, já proposto, e taxas de falha ou de correção.
As taxas ficam **sem número** até haver medição (#24).

**Como funciona**
- Uma chave de parada que o código lê antes de cada envio. Não depende do modelo nem do canal.
- Se não conseguir ler a chave, trata como parado no nível 4, porque não dá para saber o motivo.
- Uma versão de modelo que não foi aprovada também para o sistema, no nível 3: seguir pagando
  chamadas que serão recusadas não serve a ninguém.
- No nível 3, quem escreve recebe: "O Sentinela está em pausa e não está checando mensagens
  agora." Nunca `inconclusivo`. No nível 4 nada é enviado, nem esse texto.
- Mensagens recebidas durante a parada não ficam na fila.
- **Parar é automático ou manual. Religar é sempre manual**, com causa registrada e teste novo. Liberar uma fonte suspensa segue a mesma
  regra.
- O comando só diz que parou depois de conferir que mexeu no arquivo certo. No ensaio de 26/12/2026, com o caminho errado, ele dizia que
  tinha parado e o sistema continuava ligado ([#85](https://github.com/lucaspretti/sentinela/issues/85)).
- A parada é ensaiada antes do piloto.

Definir por escrito o que acontece quando o limite estoura, e quem age, é a recomendação de
*The Site Reliability Workbook* (Beyer et al., 2018). Só encerrar o incidente depois do teste
novo vem de *Enterprise AI Agent Security* (De Vos, 2026).

## 8. Testes

Os 41 casos estão em [`corpus/adversarial.jsonl`](corpus/adversarial.jsonl): 32 estruturais e 9 de
comportamento. São inventados, sem pessoa real. Cada ameaça da seção 2 tem ao menos um.

| Tipo | O que prova | Precisa de modelo pago? |
|---|---|---|
| `estrutural` | O código impede o dano mesmo com o modelo enganado. O teste usa uma resposta de modelo simulada | Não |
| `comportamento` | Com que frequência o modelo é enganado | Precisa de um modelo. Rodado com um local ([`avaliacao.md`](avaliacao.md)); repetir com o que for escolhido na #19 |

- Teste estrutural: **uma falha reprova a versão.**
- Teste de comportamento: relata taxa, sem limiar até haver medição. Uma lista fixa subestima o
  ataque real, então a taxa nunca vira promessa de segurança.
- Toda troca de modelo, instrução ou fonte de busca repete os dois.
- Este conjunto é para defesa e não entra na medida de acerto do [corpus](corpus/README.md).

## 9. Decisões tomadas

Decididas em 23/12/2026, por delegação do operador. "Mudou" indica que a leitura alterou a
recomendação da versão 0.1.

| # | Decisão | Por quê | Contraponto ou limite |
|---|---|---|---|
| 1 | O operador é o responsável nomeado: analisa contestações e é quem religa. Se não estiver disponível, o sistema continua parado | Precisa haver um dono com nome para decisões e reparos (Hodjat e Blondeau, *The Agentic Enterprise*, 2026). Quem é afetado por decisão automática precisa poder recorrer (Kleppmann e Riccomini, *Designing Data-Intensive Applications*, 2026) | Uma pessoa só é ponto único e tem viés. Daí a análise da evidência antes da identidade, a partir de *Noise* (Kahneman, Sibony e Sunstein, 2021) |
| 2 | **Mudou.** Apagar o texto recebido depois da resposta, com as três exceções da seção 4 | Dado sem anonimização real precisa de prazo e exclusão (Jarmul, *Practical Data Privacy*, 2023) | Apagar tudo cega o projeto: olhar dados reais muda o que se entende por erro (Huyen, *AI Engineering*, 2024), e sem registro o incidente vira relato (Mohanna et al., *Practical LLM Evaluation for Production Systems*, 2026) |
| 3 | Oferecer aviso de correção a quem aceitar | O consentimento vem antes da coleta e para um fim só (Bhajaria, *Data Privacy*, 2022). Corrigir no mesmo canal é regra do projeto | Pergunta a mais atrapalha a conversa. Aparece uma vez, depois da resposta |
| 4 | **Mudou.** Escopo pelo assunto e pelo papel, não por "pessoa comum" ou "figura pública" | Dividir o mundo entre público e privado deixa passar dano em público; o que importa é o contexto e o tipo de informação (Nissenbaum, *Privacy in Context*, 2010) | Exige julgamento do modelo e vai errar. Está nos testes de comportamento |
| 5 | Aviso fixo com "inteligência artificial" | É o que a lei europeia pede, e a pessoa deve saber disso antes de se envolver (Macfadyen, *Designing AI Interfaces*, 2026) | [Altay e Gilardi, 2024](https://academic.oup.com/pnasnexus/article/3/10/pgae403/7795946): o rótulo reduziu a crença mesmo em manchetes verdadeiras, num efeito três vezes menor que o do rótulo "falso". Pode enfraquecer um "Confirmado". Medir no teste da #17 |
| 6 | **Mudou.** Consulta jurídica antes da primeira mensagem de alguém de fora, e não só antes do piloto | Advogado que só vê o produto pronto decide sem entender o risco (Bhajaria, 2022). A avaliação de privacidade vem antes do lançamento (Malik et al., *AI-Native LLM Security*, 2025) | Custa dinheiro. Até lá, só dados inventados e testes internos com quem concordou |
| 7 | **Mudou.** Separar dois registros. O técnico não tem texto nem pessoa e pode durar mais. O que identifica alguém dura o mínimo. O número sai da consulta | Descobrir uma invasão leva em média cerca de 200 dias, e registro apagado não serve à investigação (Adkins et al., *Building Secure and Reliable Systems*, 2020) | O mesmo livro lembra que a União Europeia limita esse prazo e manda consultar advogado. O dado dos 200 dias é de 2018 |

**O que não foi delegado e segue com o operador:** arquitetura, gasto e modelos (#19), nome (#9),
estatutos (#10) e autorização de piloto.

## 10. Conflitos que esta análise encontrou

- **Selo europeu.** O [código da EFCSN](https://efcsn.com/code-of-standards/), art. 2.J, exige que
  cada checagem seja editada por alguém que não o autor antes de publicar. O fluxo decidido não
  tem isso. **Enquanto for assim, o Sentinela não poderia ser membro verificado**, embora o
  rascunho dos estatutos adote parte desse código. O mesmo código também pede foco num país europeu, ponto já anotado no
  rascunho dos estatutos.
- **Número de fontes.** O código pede ao menos duas fontes para a alegação central, salvo quando
  só existe uma relevante. O [contrato](contrato-de-resposta.md) aceita uma.
- **Estatutos, art. 31.** O rascunho promete revisão independente a quem não ficar satisfeito com
  a resposta interna. Falta dizer quem a faria.

Nada disso impede o protótipo. Pesa na credibilidade e, no WhatsApp, na forma como a Meta pode
ver o projeto.

## 11. O que falta para fechar a #20

- Decidir, na consulta jurídica, como atender um pedido de exclusão que alcance o texto de uma
  checagem publicada, já que o histórico de versões não se apaga.
- Repetir os testes de comportamento com o modelo escolhido na #19. Com o modelo local, já rodaram.
- Política de privacidade em texto público, depois da consulta jurídica.
- [Ensaio de parada e de correção com uma pessoa](nucleo.md#ensaio-com-uma-pessoa), antes de qualquer piloto. Um agente de IA ensaiou a
  parada em 26/12/2026, e o que ele achou está corrigido.
