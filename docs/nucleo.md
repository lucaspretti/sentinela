# O núcleo de checagem

Versão 0.19, 27/12/2026. Issues #21, #24, #59, #61, #64, #75, #76, #80, #83, #85, #86, #88, #91, #94, #96, #97, #99, #102 e #111. Código em `src/sentinela/`, testes em `tests/`.

**O que existe:** o fluxo inteiro de uma checagem, com todos os controles que não dependem de
modelo pago, e as instruções para o modelo. **O que não existe:** a ligação com um modelo contratado,
com uma busca e com o WhatsApp. Essas três peças são simuladas nos testes. As conclusões foram medidas
com um modelo local e as fontes já na mão ([`avaliacao.md`](avaliacao.md)), e uma vez com a busca de verdade,
em 25 frases de desenvolvimento ([seção 19](avaliacao.md#19-com-a-busca-de-verdade-a-prova-chega)). Nenhuma pessoa de fora usou.

## Como rodar

```bash
uv run pytest
```

Não precisa de internet, chave nem conta. Os testes impedem qualquer conexão para fora do
próprio computador. Além do Python, o núcleo usa a [`pypdf`](https://pypi.org/project/pypdf/) para ler
PDF, e os testes usam o `pytest`.

## O caminho de uma mensagem

| Passo | Arquivo | O que garante |
|---|---|---|
| Aviso do canal | `avisos.py` | Só entra aviso com assinatura certa |
| Entrada | `nucleo.py` | Uma resposta por mensagem, limite por pessoa, tamanho e idade máximos |
| Filtro | `filtro.py` | Telefone, e-mail, documento, endereço, conta e chave saem antes do modelo |
| Leitura de páginas | `enderecos.py`, `leitura.py` | Só endereço público, conferido a cada redirecionamento; nada é executado. Até seis páginas de uma alegação abrem juntas, nunca duas do mesmo site, nem de alegações diferentes. Instagram, Facebook e Threads não são abertos: a Meta [proíbe programas](avaliacao.md#18-uma-entrada-só-frase-link-print-ou-loja) |
| Leitura de PDF | `pdf.py`, `pdf_isolado.py` | Um por vez, em processo separado, com tempo, memória e páginas contados, sem as chaves do projeto |
| Trechos | `texto.py`, `registro.py` | Texto visível guardado e cortado em trechos numerados. Página só de números não vale como fonte |
| Instruções | `instrucoes.py` | O texto pedido ao modelo, com versão registrada em cada chamada |
| Escolha dos trechos | `evidencia.py` | O que o modelo lê cabe no limite de tokens, na ordem do que mais trata da alegação |
| Conferência | `conferencia.py`, `numeros.py`, `tempo.py` | Conclusão da lista, citação que existe, sem link, sem dado pessoal, sem negar a automação, texto legível, frase inteira. Em conclusão firme, todo número do motivo está em um trecho citado. Se a fonte é de bem antes do que a alegação conta, o modelo é avisado |
| Resposta | `resposta.py`, `evidencia.py` | Formato, fontes e aviso montados pelo código. O link que aparece é o da página que mais traz o que o motivo diz ([regra](contrato-de-resposta.md#4-duas-apresentações)). Se a página do link da mensagem tem mais de 90 dias, a resposta começa com a data dela |
| Parada | `parada.py`, `operacao.py` | Lida antes de cada chamada e de cada envio; na dúvida, parado |
| Registro | `registro.py` | Guarda a checagem, não a pessoa |
| Painel e trilha | `indicadores.py`, `painel.py`, `trilha.py` | Só leem, e sem acesso às tabelas de pessoas ([`painel.md`](painel.md)) |
| Correção | `correcao.py` | Versão nova ligada à anterior; evidência antes da identidade |

**O tempo de cada mensagem tem duas partes** (#99). São 180 segundos ao todo, e os últimos 45 ficam para o modelo concluir. Quando eles começam,
o núcleo para de procurar, larga as páginas que ainda não abriram e conclui com as que já leu. Se não leu nenhuma, continua tentando até o fim.
Se o tempo acaba sem nenhuma lida, sai o aviso de falha, e não "não achei fonte": o que faltou foi tempo. A trilha mostra `hora_de_concluir` e
`largada`. Para voltar a abrir uma de cada vez, `paginas_ao_mesmo_tempo` em `config.py` passa a 1.

**As alegações de uma mensagem são checadas ao mesmo tempo, até três** (#102). Cada uma tem as próprias buscas, páginas, trechos e contas. Só a espera
por alguém de fora, que é a busca, o modelo ou o site, acontece junto. Todo o resto passa por uma fila, uma alegação de cada vez: o banco, a chave de
parada e o teto de gasto. Por isso três pedidos juntos não passam do teto. Cada pedido reserva o pior caso, e se um não cabe enquanto outro está em
andamento, ele espera a conta do outro antes de parar o sistema. Se uma alegação falha, as outras seguem. Se ela descobre que é para parar, ou
dá um defeito, as outras não pedem mais nada, e a pessoa recebe um aviso só. Na trilha, cada passo começa com o número da alegação, como `[2]`. Para
voltar a checar uma depois da outra, `alegacoes_ao_mesmo_tempo` em `config.py` passa a 1.

**Resposta recusada na conferência volta uma vez ao modelo,** com o motivo da recusa. Se for um número sem trecho, ele vê a resposta que deu
e qual número falta (59 de 61 consertadas no teste da [seção 13](avaliacao.md#13-conferir-os-números-antes-de-responder)).
Se a segunda também falhar, sai "sem conclusão" quando o problema é ligar a resposta à fonte, ou falha técnica nos outros casos.

**Quando a pessoa manda só um link,** o pedido manda separar a afirmação principal da página, no máximo mais uma, e completar o que falta para
a frase ser entendida sozinha. A leitura começa na notícia, e não no menu do site. O site mandado não serve de fonte, a não ser que seja
oficial: um boato não prova a si mesmo.

**Se a alegação fala de eleição, o pedido de conclusão traz as datas dos turnos:** da última eleição geral, da última municipal e das que ela
cita. O modelo foi treinado antes e não sabe quando foi, e a página quase nunca diz. É conta de calendário (`tempo.py`). O motivo pode repetir
essas datas sem trecho, mas só a data inteira: o calendário não serve de prova para outro número.

**A ordem dos fatos é conferida em dois pontos** (`tempo.py`, medido na [seção 14](avaliacao.md#14-notícia-velha-não-confirma-o-que-veio-depois)).
Nos dois o código só aponta, e o modelo decide:

1. Ao separar as alegações. Se a mensagem diz "depois da eleição de 2026" e nenhuma alegação tirada daquela frase diz, o modelo vê as
   palavras que faltam e separa de novo, uma vez. A segunda separação só vale se cada alegação ganhou no máximo um pedaço, copiado da
   mensagem, que diz quando foi.
2. Ao concluir. Se a resposta é "confirmado" e cita fonte publicada mais de 90 dias antes do que a alegação diz que veio antes, o modelo vê as
   datas e olha de novo, uma vez. Se ele mantém, ou se não vem resposta que dê para ler, o "confirmado" vale. Se ele muda de ideia, vale a nova:
   com um número sem trecho, ele ainda pode consertar uma vez, e com outro defeito sai "sem conclusão". O aviso não conta como reprovada.

`tipos.py` define as peças trocáveis (`ModeloQueEntende`, `ModeloQueConclui`, `Busca`, `Leitor`
e `Canal`). `config.py` reúne os limites. **O teto diário de gasto começa em zero:** enquanto
ninguém autorizar um valor, a primeira chamada paga para o sistema.

## Operar a chave de parada

```bash
uv run sentinela ver --arquivo parada.json
uv run sentinela parar --arquivo parada.json --causa "motivo"
uv run sentinela parar --arquivo parada.json --causa "vazamento" --tudo
uv run sentinela suspender --arquivo parada.json --fonte exemplo.com
uv run sentinela liberar --arquivo parada.json --fonte exemplo.com
uv run sentinela religar --arquivo parada.json
```

**Leia a resposta antes de ir embora.** Parou se ela começa com `nível 3` ou `nível 4`. Se aparecer `NÃO PAROU`, o caminho está
errado, o arquivo está estragado ou não deu para gravar: o sistema de verdade pode continuar ligado.

`suspender` aceita um endereço ou um link colado, e a resposta mostra todas as fontes suspensas. Suspender `exemplo.com` vale para tudo o
que termina nele. Suspender `www.exemplo.com` vale para ele e para `exemplo.com`, mas não para `blog.exemplo.com`: assim, um link de
`www.gov.br` não tira o governo inteiro.

`religar` e `liberar` perguntam quem é, a causa e qual teste novo passou, e recusam funcionar sem uma pessoa no
terminal. Religar não libera as fontes suspensas. Cada mudança fica no histórico do arquivo, com a hora.

O arquivo não existe até alguém ligar pela primeira vez: sem ele, o sistema está parado.
Se não der para gravar uma parada, por disco cheio, o arquivo é renomeado para `parada.tirado`. Assim o
próximo processo também começa parado, e o histórico volta quando alguém religar.

O banco tem um número de versão. Um banco de outra versão é recusado; ainda não há conversão, porque
não existe banco em uso.

## Corrigir uma resposta

```bash
uv run sentinela contestar 70 anos obrigado votar --banco sentinela.db
uv run sentinela contestacoes --banco sentinela.db
uv run sentinela analisar --banco sentinela.db
```

1. **`contestar`** registra o erro apontado. Escreva palavras da alegação, ou cole a mensagem: a resposta que a pessoa recebeu não traz
   número. O comando pergunta o que está errado, se ela mandou prova e se a checagem sai do ar já.
2. **`contestacoes`** lista as abertas, com o prazo de cada uma. A mais antiga vem primeiro.
3. **`analisar`** mostra a alegação, os trechos numerados e o erro apontado. Escreva a sua avaliação e diga se o erro procede. Se não procede,
   a resposta volta a circular. Se procede, o comando pergunta o que muda, mostra a resposta nova inteira e só publica quando você digita
   `CORRIGIR`.

**Quem pediu, e quantas pessoas pediram, só aparece depois da decisão.** Os avisos são por sua conta: o Sentinela mostra para quem responder,
mas não envia nada.

- Para citar uma fonte nova, cole o endereço quando o comando pedir. Ele abre a página e mostra os trechos mais ligados ao assunto. O
  endereço que a pessoa mandou como prova não é aberto sozinho.
- A explicação do erro sai na resposta, em `O que mudou`, para qualquer pessoa ler. Diga o que estava errado e por quê, sem citar quem avisou.
- Enter mantém o que já estava. Parar no meio não publica nada, e a checagem que estava fora do ar continua fora.
- A correção vale para a mesma alegação, palavra por palavra. A mesma ideia escrita de outro jeito é checada de novo, do zero (#15).
- Se uma fonte citada estiver suspensa, a versão corrigida não é usada.
- O contato de quem pediu só é guardado com a chave do servidor na variável `SENTINELA_CHAVE_DE_PSEUDONIMO`. Sem ela, o comando avisa e
  funciona do mesmo jeito.

## Ensaio com uma pessoa

Pedido pela #20 antes de qualquer piloto. Tudo é inventado, e nada sai do computador. Siga só esta página e anote onde travou.

| Passo | Comando | O que precisa aparecer |
|---|---|---|
| 1 | `uv run python tests/demonstracao.py --ensaio ~/ensaio-sentinela` | `Pronto` |
| 2 | `uv run sentinela parar --arquivo ~/ensaio-sentinela/parada.json --causa ensaio` | `nível 3 (respostas) ensaio` |
| 3 | O mesmo, com o nome do arquivo errado: `parda.json` | `NÃO PAROU` |
| 4 | `uv run sentinela religar --arquivo ~/ensaio-sentinela/parada.json` | `nível 0 (ligado)` |
| 5 | `uv run sentinela contestar 70 anos obrigado votar --banco ~/ensaio-sentinela/sentinela.db` | `Fora do ar` e o prazo |
| 6 | `uv run sentinela analisar --banco ~/ensaio-sentinela/sentinela.db` | A resposta nova, com `Confirmado`, e depois `Corrigida` |
| 7 | `uv run sentinela contestacoes --banco ~/ensaio-sentinela/sentinela.db` | `Nenhuma contestação aberta` |

O erro está no passo 5: a resposta disse que votar é obrigatório para todos. A Constituição, no trecho mostrado, diz que é facultativo
depois dos 70 anos.

## O que foi provado

- Os 32 casos `estrutural` de [`corpus/adversarial.jsonl`](corpus/adversarial.jsonl) têm um teste
  cada. Um teste extra falha se algum caso ficar de fora.
- **Controle negativo, em 23/12/2026:** 61 defesas foram desligadas numa cópia do código, uma por vez,
  e a suíte acusou todas. Cada um dos 30 casos de então tem ao menos uma defesa cuja falta o próprio
  teste percebe. Na leitura de PDF, mais 22, todas acusadas.
- **Revisão independente, em 23/12/2026,** feita por outro agente de IA que não escreveu o código, e
  não por uma pessoa: achou nove defeitos reais, todos corrigidos com um teste que falhava antes.
  Não achou acesso à rede interna, envio em dobro nem gasto acima do teto. Uma segunda, só da leitura
  de PDF, achou mais quatro, também corrigidos.
- O filtro não altera nenhuma das 65 alegações do corpus.
- Os exemplos do [contrato](contrato-de-resposta.md) saem do código palavra por palavra.
- **Leitura real, sem simulação, em 23/12/2026:** abriu TSE, INSS, Câmara, Senado e Planalto; recusou
  certificado vencido, certificado de outro site e dois nomes públicos que apontam para o próprio
  computador.

- **PDF, em 23/12/2026:** os cinco documentos em PDF do corpus (Tesouro, Banco Central, Receita,
  Agricultura e Fórum de Segurança) foram lidos pela internet, sem perder nenhuma página, e o trecho com
  o fato registrado ficou entre os sete primeiros só com a frase da pessoa e entre os cinco primeiros com
  uma consulta. Dez PDFs montados para travar pararam sozinhos, o pior em 10 segundos.

## O que não foi provado

- Que o trecho citado **sustenta** a frase. O código só prova que ele existe. A frequência, com um modelo
  local, está em [`avaliacao.md`](avaliacao.md).
- Que outro modelo resiste aos 9 casos de `comportamento` como o modelo local. Cada troca repete o teste.
- O envio real, o servidor que recebe os avisos e o uso por muitas pessoas ao mesmo tempo (#23).
- O [ensaio com uma pessoa](#ensaio-com-uma-pessoa), que a #20 pede antes de qualquer piloto. Em 26/12/2026, um agente de IA ensaiou a
  parada seguindo só este manual e achou cinco falhas, já corrigidas
  ([#85](https://github.com/lucaspretti/sentinela/issues/85)). A correção não tinha comando, e agora tem
  ([#86](https://github.com/lucaspretti/sentinela/issues/86)). Ele não substitui a pessoa: não estava com pressa, e os comandos que decidem
  recusam funcionar sem alguém no terminal.

## Limites conhecidos

- **O filtro não reconhece nome de pessoa nem número escrito por extenso.**
- **A conferência de números só compara.** Aceita o número se ele estiver em qualquer lugar do trecho citado, mesmo falando de outra coisa.
  Não confere o número do artigo de uma lei, porque o trecho pode começar no meio do artigo, nem número por extenso até dez. E uma
  conta certa do modelo, como "3 anos e 5 meses", pode ser recusada: foram 3 em 378 respostas boas (0,8%; 0,3% a 2,3%).
- **Num link sozinho, o modelo escolhe o que checar.** Nem sempre é o título. A data da página não vai para esse pedido, e não
  fez falta: com o Neon, a pergunta tirada de notícia velha já disse o ano em 32 de 34 vezes
  ([medição](avaliacao.md#27-a-pergunta-tirada-de-uma-notícia-velha-diz-de-quando-é-o-fato)). Sobra um defeito: notícia velha e verdadeira, mandada só com o
  link, às vezes sai "Enganoso": 4 de 38 respostas. Um conserto zerou isso e não entrou, porque não cumpriu toda a regra publicada
  ([medição](avaliacao.md#28-dizer-a-data-da-página-conserta-o-selo-da-notícia-velha), [#109](https://github.com/lucaspretti/sentinela/issues/109)). O aviso com a data da página é do código e sai antes da resposta.
- **A data da fonte é a que a página mostra junto do título,** ou a do código dela, no dia de Brasília. Se as duas não batem, o endereço
  desempata, quando traz a data; se nada desempata, a fonte sai sem data. Numa página que é só uma lista, ainda pode sair a data do primeiro item
  ([medição](avaliacao.md#32-a-data-ao-lado-da-fonte-é-a-da-página)). A regra está em `texto.py`; para desligar, reverta a
  [#116](https://github.com/lucaspretti/sentinela/issues/116).
- **O aviso de página antiga depende da data que a página informa.** Sem data, não há aviso, e PDF nunca tem. Uma página de má-fé pode dizer uma
  data nova. Em 28 páginas com mais de 90 dias, saiu em 24; em 44 mais novas, em nenhuma ([medição](avaliacao.md#24-o-aviso-de-página-antiga-sai-quando-devia)).
  O prazo fica em `tempo.py`, e para desligar basta `nucleo.py` não preencher `links_antigos`. O texto
  que uma pessoa corrige depois sai sem o aviso, porque o registro não guarda a data do link.
- **A ordem dos fatos é um aviso, não uma trava.** Se o modelo insistir, a notícia velha ainda sai confirmada. O código só reconhece algumas
  formas de dizer, como "depois de", "após", "ontem" e "acaba de". O aviso pede uma fonte velha com data: página sem data, sozinha, não é
  conferida, e uma página antiga reescrita depois conta como antiga. Se o modelo já respondeu perto do limite de tokens, não há aviso. Os
  90 dias são bom senso, não vêm de fonte.
- **Quem separa "não há registro" de "é falso" é o modelo.** A instrução diz a regra, mas o código não confere: ele não sabe se a fonte tem a lista completa ou se só
  falta exame. O que foi medido e o que não funcionou está na [seção 22](avaliacao.md#22-não-há-registro-não-é-falso).
- **O link que aparece é escolhido por conta de palavras.** Em 75 respostas com mais de uma página citada, 2 links ainda não provavam o motivo; antes eram 9
  ([seção 23](avaliacao.md#23-o-link-que-aparece-prova-o-que-o-texto-diz)). Uma página feita para enganar pode copiar as palavras da alegação e ganhar o link, se o modelo a citar. Repetir não ajuda, e
  a oficial ganha no quase empate, mas isso não é uma trava.
- **O STF recusa programas** (resposta 403). Não contornamos o bloqueio. Falta decidir como citar
  decisões dele, por cópia arquivada ou pelo texto que o serviço de busca devolver.
- O endereço citado numa alegação aparece como `exemplo[.]com`, para não virar link na resposta. Uma
  frase sem espaço depois do ponto ("votar.Isso") recebe o mesmo tratamento.
- **PDF escaneado não é lido:** é imagem, e exigiria reconhecer o texto. O sistema recusa e registra.
- **Um modelo pode ler o número da coluna errada de uma tabela,** sem que a conferência perceba: ela só vê se o número existe no trecho
  ([#76](https://github.com/lucaspretti/sentinela/issues/76)). A linha certa agora chega com o nome das colunas, mas ler continua com o modelo. O Gemini 4 Neon não errou
  a coluna em 48 respostas, num documento só ([medição](avaliacao.md#21-o-modelo-lê-a-coluna-certa-de-uma-tabela)). Outro modelo precisa refazer o teste.
- **Tabela só é reconhecida quando o texto do PDF sai em ordem:** três linhas seguidas ou mais, cada uma com um nome e pelo menos dois valores no fim.
  Tabela que sai embaralhada, com o nome depois dos números ou de uma coluna só, continua sendo lida como texto comum.
- **O tamanho da evidência é uma estimativa de tokens,** ajustada no contador de um modelo local. Outro
  fornecedor conta diferente. Quem barra de verdade é o limite por alegação, com o número que o modelo informa.
- **Texto riscado é ignorado,** porque nas leis do Planalto ele é o texto revogado. Uma página que risque
  algo ainda válido seria lida sem essa parte.
- **Frase cortada pelo modelo:** em "A, então B", o código checa a frase inteira mesmo que o modelo devolva só
  "A". Reconhece uma lista de ligações (`então`, `logo`, `mas`, `porque` e outras). Sem uma delas, uma omissão
  do modelo passa.
- Texto invisível dentro de um PDF é lido junto. Não dá para tirar: documento escaneado com texto
  reconhecido usa o mesmo recurso.
- PDF com cifra AES é recusado, mesmo sem senha, porque abrir pediria uma segunda biblioteca. O registro
  conta esses casos como `pdf_cifra_moderna`. Se forem comuns nas fontes oficiais, a decisão é do
  operador.
- Um PDF não diz quando foi publicado. A data em que o arquivo foi criado só serve para barrar o que é
  posterior à data de referência, e não aparece na resposta.
- Página sem data conhecida é aceita. Só é barrada a que diz, ou que a busca estima, ser posterior.
- **A escolha de trechos compara palavras,** então quase tudo depende das consultas que o modelo escreve. Se ele diz que falta algo, a escolha é
  refeita com o que ele pediu ([#111](https://github.com/lucaspretti/sentinela/issues/111)), mas só uma vez, e só se ele souber pedir. Em 30 fatos
  escritos como uma pessoa escreveria, a prova chega em 26 com as consultas do Qwen4 local, e em 21 só com a frase
  (`uv run python experimentos/entregar.py`, com `--so-a-frase` no segundo). Sete dos 30 não têm consultas. Página em outra língua, ou que use outras
  palavras, tende a ficar de fora. A saída conhecida é somar uma busca por sentido, que precisa de mais um modelo (#19).
- Se o sistema cair no meio de uma checagem, aquela mensagem fica sem resposta. É de propósito: a
  alternativa seria arriscar responder duas vezes.
- Entre a última leitura da chave de parada e o envio há um instante em que uma parada não alcança a
  mensagem que já saiu.
- Parar um **tema** ainda não existe, só uma fonte, uma checagem ou o sistema.
- O registro permite guardar quem pediu aviso de correção, mas nada envia esse aviso ainda.
- **Quem recebeu a resposta errada só lê a correção se perguntar de novo.** O aviso no mesmo canal ainda é feito à mão, e a lista pública de
  correções não existe.
- Se três alegações corrigidas não couberem numa mensagem, a explicação do que mudou sai, e fica só a marca da correção.
- O programa recusa telefone, e-mail e endereço na nota, mas não reconhece um nome. Não citar quem avisou depende de quem escreve.
- Se uma pessoa analisa uma contestação e mantém a resposta, o aviso continua "sem revisão humana". É de propósito
  ([contrato, seção 4.1](contrato-de-resposta.md#41-rótulos-ícones-e-aviso)).
- Uma versão publicada não pode ser apagada. Se um nome de pessoa passar numa alegação e a pessoa
  pedir exclusão, isso conflita com o histórico. Fica para a consulta jurídica (#20).
- **Uma alegação muito demorada ainda pode ficar sem checagem.** Ela não toma mais o tempo das outras, mas tem os mesmos 180 segundos. A resposta
  diz qual não deu.
- **Três pedidos juntos ao mesmo modelo ou à mesma busca podem demorar mais do que um.** Isso depende do fornecedor, que ainda não foi escolhido (#19), e
  não foi medido. O ensaio usou tempos gravados. Se um fornecedor aceitar menos pedidos juntos, o número cai em `config.py`.
- **Quando uma alegação para tudo, o que as outras já tinham pedido termina e é pago.** São no máximo dois pedidos, que já estavam dentro do teto.
- **Página repetida por redirecionamento pode ser pedida duas vezes ao site.** Se o endereço curto e o final caem na mesma leva, os dois abrem, e só
  um vira fonte. Uma parada também só alcança a leva seguinte: as páginas que já estavam abrindo terminam, sem nada ser enviado.
- Limites por pessoa, tempos e tamanhos são pontos de partida, não números medidos. As exceções são o prazo para um site atender, de 5 segundos,
  [medido em 234 sites](https://github.com/lucaspretti/sentinela/issues/83#issuecomment-8079869372), e as seis páginas juntas,
  [medidas em 46 checagens](avaliacao.md#25-abrir-várias-páginas-juntas-muda-a-resposta), cada um de uma rede só e num dia só.

## Decisões técnicas e fontes

| Decisão | Base | Contraponto ou limite |
|---|---|---|
| Quem acha o número sem trecho é o código, e o modelo refaz uma vez sabendo qual é | Huang et al., [*Large Language Models Cannot Self-Correct Reasoning Yet*](https://arxiv.org/abs/2310.01798), 2023: sozinho, o modelo troca certo por errado. Tyen et al., [*LLMs Cannot Find Reasoning Errors, but Can Correct Them Given the Error Location*](https://arxiv.org/abs/2311.08516), 2023. Gou et al., [*CRITIC*](https://arxiv.org/abs/2305.11738), 2023: o ganho vem quase todo em 2 ou 3 rodadas | Shankar e Husain, *Evals for AI Engineers*, 2026, cap. 9: trava que dispara demais é pior do que nenhuma; pede menos de 1% de alarme falso, e o nosso está no limite |
| O código aponta a ordem dos fatos que se perdeu e a fonte que é de antes, e quem reescreve é o modelo | Barik, Hsu e Lee, [*ChronoFact*](https://arxiv.org/abs/2410.14964), 2024: conferir os fatos sem a ordem deles dá a frase como verdadeira por engano. Tyen et al., acima | Shankar e Husain, acima: trava só com pouco alarme falso. A primeira versão colava as palavras de volta sozinha, e criaria frases falsas: "Vi ontem que o governo cortou a verba" viraria "Ontem, o governo cortou a verba". A segunda barrava, e calaria verdades. As [revisões independentes](https://github.com/lucaspretti/sentinela/issues/61#issuecomment-8037397859), de outros agentes de IA, acharam as duas coisas. Sem trava, o erro que o modelo repetir passa |
| Fonte que só diz "não há registro" dá "sem conclusão", a não ser que tenha a lista completa ou seja o órgão competente (#80) | Brachman e Levesque, *Knowledge Representation and Reasoning*, 2004, cap. 6: não achar só vale como negar quando o conhecimento sobre o assunto é completo. Chip Huyen, *AI Engineering*, 2025: não achar a prova e concluir que ela não existe é um engano comum. [*When Citations Mislead?*](https://arxiv.org/abs/2610.10971), 2026: perceber que falta prova pode ser mais difícil para o modelo do que perceber uma contradição | A resposta em dúvida também tem custo: num [estudo](https://arxiv.org/abs/2308.10800), a crença em manchete falsa subiu quando a IA não soube dizer. [Medido](avaliacao.md#22-não-há-registro-não-é-falso) em poucos casos, com um modelo |
| O código diz ao modelo as datas das eleições | [Constituição](https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm), art. 28, 29 e 77: primeiro e último domingo de outubro. [Emenda 107, de 2020](https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc107.htm): naquele ano foi em novembro. No teste, sem as datas o modelo respondia "nenhum trecho informa a data do primeiro turno" | Só eleição brasileira, de 1998 em diante. Se outra emenda mudar uma data, o código precisa mudar |
| De um link, checar a afirmação central, completada para ser entendida fora da página | Deng, Schlichtkrull e Vlachos, [*Document-level Claim Extraction and Decontextualisation for Fact-Checking*](https://arxiv.org/abs/2406.03239), 2024: pegar qualquer frase que afirme algo traz detalhes que ninguém queria checar | O método deles usa modelos treinados para isso. Aqui é só instrução, e não foi medido se escolhe a frase certa |
| O núcleo depende só de interfaces próprias, e modelo, busca e canal entram por elas | Aniche, *Effective Software Testing*, 2022, cap. 7: se o domínio depende só de portas, dá para exercitar todo o comportamento simulando as portas. Cap. 6: simular a interface própria, não a peça de terceiros | O cap. 6 também diz que realismo vence isolamento. Por isso banco, arquivos e leitor de páginas são os de verdade nos testes |
| Banco de verdade nos testes | Khorikov, *Unit Testing Principles, Practices, and Patterns*, 2020, cap. 8: simular um banco que é só seu tira a proteção do teste | Testes um pouco mais lentos: a suíte leva entre 5 e 20 segundos, conforme a máquina |
| Resolver o nome uma vez, conferir o IP e conectar nesse IP; repetir a cada redirecionamento | Satheesh Kumar e Sekar, *Breaking the Model Context Protocol*, 2026, cap. 9: devolver o IP validado, e não um sim ou não, é o que fecha a brecha | A função pronta do Python que diz se um IP é público aceita endereços que levam para dentro, como NAT64 e multicast. Foi preciso restringir mais |
| Guardar o id da mensagem na transação que a aceita | Kleppmann e Riccomini, *Designing Data-Intensive Applications*, 2026, "Exactly-Once Message Processing Revisited" | O livro repete com segurança porque o efeito está no banco. Envio não se desfaz, então aqui não se repete |
| Guardar só um resumo do id | O [exemplo da própria Meta](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/text) traz o telefone dentro do id, em base64 | Conferido decodificando o exemplo |
| Apagar o dado pessoal antes do modelo | [`seguranca-e-privacidade.md`](seguranca-e-privacidade.md), seção 4 | Siyan et al., [PAPILLON](https://arxiv.org/abs/2410.17127), 2024: apagar detalhes pode piorar a resposta do modelo. Ainda não medido: nenhuma alegação do corpus tem dado que o filtro apague |
| PDF lido em processo separado e limitado | Adkins et al., *Building Secure and Reliable Systems*, 2020, cap. 11: separar a parte que trata dado não confiável, inclusive quando usa biblioteca de fora. *The Site Reliability Workbook*: limite de recursos transforma consumo excessivo numa falha contida | Abrir um processo custa cerca de 0,3 s por documento |
| `pypdf`, e não o leitor do Chrome (`pypdfium2`) | Mesmo texto útil nos cinco documentos do corpus. Escrita só em Python, falha travando, sem dar controle do processo. [Comparação na #21](https://github.com/lucaspretti/sentinela/issues/21#issuecomment-8001890263) | É cerca de seis vezes mais lenta no documento de 424 páginas, e tem [120 avisos de segurança](https://osv.dev/list?q=pypdf&ecosystem=PyPI), quase todos de travamento. O GitHub avisa quando sai correção |
| Dizer ao modelo quanto tempo a fonte tem, e mostrar a data dela na resposta | Allein et al., [*Implicit Temporal Reasoning for Evidence-Based Fact-Checking*](https://arxiv.org/abs/2302.12569), 2023: situar alegação e fonte na mesma linha do tempo melhorou a checagem. A data na resposta é decisão do operador | O estudo treinou modelos próprios, em inglês. Aqui a conta vai por escrito no pedido, e [o ganho não foi provado](avaliacao.md#11-segunda-medição-depois-dos-consertos) |
| Dizer a página na resposta | Shankar e Husain, *Evals for AI Engineers*, 2026: a extração costuma ser a maior fonte de erro em PDF, com tabelas quebradas e ordem trocada. Com a página, a pessoa confere no original | Alguns aplicativos ignoram o `#page=` do link |
| Ordenar os trechos por BM25, sobre as cinco primeiras letras de cada palavra | Manning, Raghavan e Schütze, *Introduction to Information Retrieval*, cap. 11. Os parâmetros são os de costume | Não acha mais provas que o jeito anterior: entrega as mesmas com 28% menos texto na mediana, e o maior caso cai de 23 mil para 10 mil tokens |
| Medir se a prova chega ao modelo, separado da conclusão (`experimentos/entregar.py`) | Shankar e Husain, *Evals for AI Engineers*, 2026: separar o erro de busca do erro de resposta, com perguntas reais, porque as copiadas do texto são fáceis demais | São 30 fatos: diferença de um ou dois é acaso |
| Comparar cada linha de tabela junto com o título e o nome das colunas, e só a mandar com eles (#76) | Shankar e Husain, *Evals for AI Engineers*, 2026: pôr o título do documento e da seção na frente de um pedaço que só diz "Tabela 2" ajuda a achá-lo. Chip Huyen, *AI Engineering*, na parte sobre melhorar a recuperação: um pedaço cortado perde o que diz do que ele trata | Dos 30 fatos, a prova chegava em 21 e passou a chegar em 26; só com a frase, foi de 14 para 21, e nenhum se perdeu. Dez dos onze fatos de tabela vêm do mesmo anuário. Em dois deles as consultas do Qwen4 ainda atrapalham; com as que o Neon fez na #75, a linha de Sergipe foi do lugar 2.000 e tantos para o 1º ou o 2º. Pontuar o pedaço inteiro com o título já tinha falhado, porque mistura várias linhas. Juntar a ordem da frase com a das consultas e dar menos peso às consultas foram testados e saíram: perdiam provas que já chegavam |
| Largar em 5 segundos o site que não atende; quem atende tem os 15 da página (#83) | Kleppmann e Riccomini, *Designing Data-Intensive Applications*, 2026, "Variability of network delays": medir a demora real antes de escolher o prazo. Nygard, *Release It!*, 2018, cap. 5: demorou demais, desistir e seguir | Os 234 sites atenderam em até 1,8 segundo, contando o começo da cifra. Nos 60 endereços da frase com mais sites mudos, abrir páginas caiu de 466 para 205 segundos somados. [A conta](https://github.com/lucaspretti/sentinela/issues/83#issuecomment-8079869372) |
| Abrir em levas de até seis páginas, uma por site, e entregar na ordem da busca (#99) | Manning, Raghavan e Schütze, *Introduction to Information Retrieval*, cap. 20: só uma conexão aberta por vez em cada site. Kleppmann e Riccomini, *Designing Data-Intensive Applications*, 2026, "Use of Response Time Metrics": mesmo em paralelo, o pedido espera a chamada mais lenta. Por isso há também a hora de parar | Uma leva espera a página mais lenta dela. Soltar a próxima assim que uma acaba pareceu melhor, mas na conta com os tempos medidos deu a mesma queda, com mais código, e em 4 de 87 checagens pediria outros endereços. [A conta](https://github.com/lucaspretti/sentinela/issues/99#issuecomment-8092200159) |
| Checar juntas até três alegações da mesma mensagem, e deixar numa fila o que é de todas (#102) | [*Building effective agents*](https://www.anthropic.com/engineering/building-effective-agents), da Anthropic: partes que não dependem uma da outra podem ir ao mesmo tempo quando se quer rapidez. Casciaro e Mammino, *Node.js Design Patterns*, 4ª edição: fazer junto, mas com limite, para não esgotar o que é dividido. O [SQLite](https://www.sqlite.org/threadsafe.html) aceita que várias linhas de execução usem a mesma conexão, desde que nunca duas ao mesmo tempo | A fila é uma trava só, simples de conferir, e não custa tempo porque quase tudo é espera. Não achamos estudo sobre checar juntas as alegações de uma mesma mensagem. [A medição](avaliacao.md#26-checar-as-três-alegações-juntas-muda-a-resposta) usa tempos gravados |
| Só os três primeiros trechos levam os vizinhos, e o que não tem relação não entra | Grainger, Turnbull e Irwin, *AI-Powered Search*, cap. 15: pedaço pequeno perde o contexto na borda. [*Context Length Alone Hurts*](https://arxiv.org/abs/2510.05381), 2025: texto comprido atrapalha mesmo com a prova presente | Dar contexto a todos parecia bom e tirava provas do lugar quando havia várias páginas. Reservar um espaço para cada página foi descartado antes de testar |
| Domínio oficial só por final reservado e com HTTPS | [Resolução CGI.br 2008/008](https://www.cgi.br/resolucoes/documento/2008/008/); `.leg.br`, `.mp.br` e `.def.br` pela lista de categorias do Registro.br, lida em [página secundária](https://pt.wikipedia.org/wiki/.br) | Órgão que usa `.com.br` não é reconhecido como oficial |

**Duas falhas achadas no caminho.** A primeira versão do filtro travava com uma mensagem feita de
propósito, porque as expressões regulares tinham repetição sem limite. Uma página com cem mil elementos
escondidos também travava o leitor. Corrigidas, com teste. Os livros
consultados não tratam desse ataque; a referência usual é a
[página da OWASP](https://owasp.org/www-community/attacks/Regular_expression_Denial_of_Service_-_ReDoS).
