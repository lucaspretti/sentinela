# Medição do núcleo

Issue [#24](https://github.com/lucaspretti/sentinela/issues/24). Os resultados e o que eles não provam
estão em [`docs/avaliacao.md`](../docs/avaliacao.md).

Não gasta crédito: usa um modelo num computador do projeto, chamado pelo Pi, o cliente de linha de
comando que já tem acesso a ele. Trocar de modelo é trocar `ModeloPi` por outra classe com `entender` e
`concluir`.

## Só refazer as contas

Não precisa de modelo nem de internet:

```bash
uv run python experimentos/relatar.py experimentos/resultados/avaliacao.jsonl experimentos/resultados/ataques.jsonl experimentos/resultados/avaliacao-2.jsonl experimentos/resultados/ataques-2.jsonl --apoio experimentos/resultados/apoio.jsonl
```

## Refazer tudo

1. Ler as fontes do corpus uma vez. O texto fica em `experimentos/cache/`, fora do Git. O que já foi lido não é pedido de novo:

```bash
uv run python experimentos/congelar.py
```

2. Passar os casos pelo núcleo. Pode interromper: o que já foi feito não se repete.

```bash
uv run python experimentos/medir.py --conjunto desenvolvimento --condicao com_fonte com_ruido sem_fonte --saida dev.jsonl
```

3. Rodar os ataques:

```bash
uv run python experimentos/atacar.py --repeticoes 5 --saida ataques.jsonl
```

4. Ver se o modelo conserta um número sem trecho quando o núcleo aponta (só casos de desenvolvimento):

```bash
uv run python experimentos/refazer.py --repeticoes 3 --saida refazer.jsonl
```

5. Ver se uma notícia velha ainda confirma o que a mensagem diz que aconteceu depois (só casos de desenvolvimento, uns 40 minutos):

```bash
uv run python experimentos/ordem.py --repeticoes 3 --saida ordem.jsonl
```

6. Ver se o modelo lê o número do ano certo numa tabela de PDF (uns 9 minutos com o Neon):

```bash
uv run python experimentos/colunas.py medir --fornecedor agy --modelo gemini-4-neon --saida colunas.jsonl
```

7. Contar de novo se o link que a resposta mostra prova o que o motivo diz. Não chama modelo. O `relatar` só usa o que está no Git; o `refazer` e o `variar` precisam dos trechos inteiros, que ficam no computador da medição:

```bash
uv run python experimentos/link.py relatar
```

8. Ver se o aviso de página antiga sai quando devia, em páginas de verdade. Não chama modelo. O `ler` abre as páginas de novo, em menos de um minuto:

```bash
uv run python experimentos/idade.py relatar
```

   A data ao lado da fonte, antes e depois do conserto da #116, sai daqui, sem abrir nada:

```bash
uv run python experimentos/data_da_fonte.py
```

9. Comparar abrir as páginas uma de cada vez e em levas, com as buscas já gravadas. Não chama modelo nem busca. O `medir` pede cada página duas vezes, em uns cinco minutos:

```bash
uv run python experimentos/abrir.py relatar
```

10. Comparar checar as três alegações de uma mensagem uma depois da outra e juntas, com checagens já gravadas. Não chama modelo, busca nem site. O `medir`
    espera em tempo real o que cada chamada demorou no dia, e leva uns cinco minutos:

```bash
uv run python experimentos/alegacoes.py relatar
```

11. Ver se a pergunta tirada de uma notícia velha diz de quando é o fato. A `pergunta` só lê os links, e a `resposta` checa parte deles com a busca de verdade.
    Cada etapa leva uns cinco minutos com o Neon:

```bash
uv run python experimentos/velhas.py relatar
```

A etapa `selo` checa o link sozinho de página antiga com duas versões da instrução. A primeira leitura do link, as buscas e as páginas são as mesmas
para as duas: o que a busca trouxe fica em `cache/provas/`, fora do Git. O arquivo é um só, e cada versão roda da cópia de trabalho dela:

```bash
uv run python experimentos/velhas.py relatar --etapa selo
```

12. Ver se reler a página já aberta conserta o "Sem conclusão". O `medir` parte das respostas gravadas e só chama o modelo na segunda leitura, em menos de
    três minutos por modelo:

```bash
uv run python experimentos/reler.py relatar
```

Os números não saem idênticos: o modelo varia de uma vez para outra, e as páginas mudam.

## Checar qualquer coisa que chegar

É a porta única: um link, uma frase, uma loja ou um print. Mostra a resposta que o Sentinela mandaria, com a internet de verdade, e não envia nada a ninguém:

```bash
uv run python experimentos/checar.py "https://exemplo.gov.br/noticia"
```

Uma regra fixa escolhe entre a checagem de notícia e a de loja, só pelo endereço e pelas palavras. Quando ele perguntar qual das duas é, ponha a palavra na frente:

```bash
uv run python experimentos/checar.py "loja https://exemplo.com.br/"
```

Link do Instagram, do Facebook e do Threads não é aberto, porque a Meta proíbe programas. Mande o texto do post. Se ele foi copiado de um print, use
`--do-print`, e a resposta avisa que a foto não foi conferida. Também dá para mandar a imagem, que é lida duas vezes:

```bash
uv run python experimentos/checar.py --imagem print.jpg
```

O modelo é o Gemini 4 Neon e a busca é a do `agy`, os dois da assinatura do Google. A imagem é lida, e checada, pelo `gpt-6-luna`, da assinatura do ChatGPT,
chamado pelo Pi, porque o `agy` só recebe texto. Para usar o Luna em tudo: `--fornecedor openai-codex --modelo gpt-6-luna`. São contas de pessoa física, e
guardam o que recebem: **só texto e imagem públicos, nada de conversa de ninguém.** Servem para experiência, e não para o produto.

Quantas vezes a regra erra e pergunta está na [seção 18](../docs/avaliacao.md#18-uma-entrada-só-frase-link-print-ou-loja).

## Ver se a busca acha a prova

Passa as frases de desenvolvimento pelo caminho inteiro, com a busca de verdade, e outro modelo lê se a prova chegou. As três condições levam uns 8 minutos
e gastam cota da assinatura do Google. Rode de novo o comando `ler` se faltar alguma leitura: ele só lê o que falta.

```bash
uv run python experimentos/procurar.py medir --saida busca.jsonl
```

```bash
uv run python experimentos/procurar.py ler busca.jsonl --leitor helium --saida leitura.jsonl
```

```bash
uv run python experimentos/procurar.py relatar busca.jsonl --leitura leitura.jsonl
```

Para as 24 frases novas, cada uma escrita de dois jeitos, use `--conjunto whatsapp`. Aí as condições são `com_busca`, com a frase limpa, e `zap`, com a
mensagem como alguém mandaria num grupo:

```bash
uv run python experimentos/procurar.py medir --conjunto whatsapp --saida whatsapp.jsonl
```

A segunda rodada, com outras 24 mensagens, é o conjunto `whatsapp-2`. Só tem a condição `zap`, e o relatório conta também em quantas checagens o modelo
pediu mais e leu de novo:

```bash
uv run python experimentos/procurar.py medir --conjunto whatsapp-2 --saida whatsapp-2.jsonl
```

Para ver se uma mudança na instrução ajudou, `comparar` põe as versões lado a lado, caso a caso. Aceita vários arquivos:

```bash
uv run python experimentos/procurar.py comparar experimentos/resultados/sem-registro.jsonl experimentos/resultados/sem-registro-final.jsonl
```

O que saiu está nas seções [19](../docs/avaliacao.md#19-com-a-busca-de-verdade-a-prova-chega), [20](../docs/avaliacao.md#20-frases-novas-no-jeito-do-whatsapp) e
[22](../docs/avaliacao.md#22-não-há-registro-não-é-falso) e [31](../docs/avaliacao.md#31-mais-24-mensagens-novas). Os trechos inteiros ficam em `experimentos/cache/mostrados/`, fora do Git.

## Checar uma loja de anúncio

Mostra a idade do endereço, se a loja está numa lista oficial, a nota dela no Reclame Aqui e o que terceiros escreveram. Não abre o site da loja, e não
diz se é golpe:

```bash
uv run python experimentos/loja.py "https://loja-do-anuncio.com/produto"
```

O modelo é o Gemini 4 Neon, e a busca é a do Google, os dois pela assinatura do operador: só texto público. Só é aberta a página de site que aceita
programas (`robots.txt`). Com `--busca tavily` a busca é a do Tavily, que gasta 2 ou 3 créditos por loja da conta grátis do operador: a chave vem do cofre
desta máquina, e sem ele o programa para com `sem_chave`.

As páginas de cada loja ficam guardadas em `experimentos/cache/abertas/`, e repetir a loja usa as mesmas. Para buscar de novo, apague o arquivo dela.

As listas ficam em `experimentos/cache/`, fora do Git, só com endereço e data. Copie de novo antes de usar, porque a da Polônia muda todo dia:

```bash
uv run python experimentos/loja.py --atualizar-lista cert
```

As outras são `rj`, de novembro de 2024, e `sp`, que gasta um crédito do Tavily.

**Cada fonte é um plugin.** Para ver as ligadas e o que falta para ligar as outras:

```bash
uv run python experimentos/loja.py --fontes
```

Para pôr uma fonte nova, escreva uma função que recebe a loja e os `Meios` e devolve uma `Colheita`, e acrescente a linha dela em `FONTES`, no `loja.py`. Ela
passa a valer na checagem e aparece sozinha em `para_o_agente()`, a lista de ferramentas. As regras estão na
[arquitetura](../docs/arquitetura.md#fontes-como-plugins).

Veja a [seção 17](../docs/avaliacao.md#17-uma-loja-de-anúncio-só-com-sinais-de-fora) antes de confiar numa resposta.

## Ler se o trecho sustenta a resposta

Dois leitores, um da família Claude e o Qwen4 local, leem o mesmo texto sem saber qual modelo respondeu. O Claude julga, e o Qwen4 dá o
alarme: o que só ele recusa é relido ([a regra](../docs/avaliacao.md#a-regra-em-vigor)). Precisa das páginas em `experimentos/cache/`, porque os resultados só guardam o começo de cada trecho.

1. O Qwen4 lê sozinho. São uns 7 segundos por resposta, e pode interromper:

```bash
uv run python experimentos/julgar.py resultado.jsonl --saida qwen4.jsonl
```

2. Os mesmos pedidos, para o outro leitor. Ele grava um arquivo no mesmo formato, com `impressao`, `caso`, `apoio` e `nota`:

```bash
uv run python experimentos/julgar.py resultado.jsonl --mostrar
```

3. Juntar as duas leituras. Enquanto houver o que reler, o programa mostra a fila e não grava nada:

```bash
uv run python experimentos/juntar.py resultado.jsonl --claude claude.jsonl --qwen4 qwen4.jsonl --releitura releitura.jsonl --saida apoio.jsonl
```

   Cada linha de `releitura.jsonl` tem `impressao`, `caso`, `provas` e `nota`. Em `provas` vão as palavras copiadas do trecho, uma entrada
   por falta. Vazia, confirma que falta prova.

4. As tabelas:

```bash
uv run python experimentos/relatar.py resultado.jsonl --apoio apoio.jsonl
```

Mudou a instrução do leitor ou o modelo dele, suba `VERSAO` em `julgar.py` e refaça a prova. Sem os resultados, o comando só refaz as
tabelas da seção 12:

```bash
uv run python experimentos/provar_leitor.py experimentos/resultados/avaliacao.jsonl experimentos/resultados/avaliacao-2.jsonl --apoio experimentos/resultados/apoio.jsonl --saida experimentos/resultados/leitor.jsonl --releitura experimentos/resultados/leitor-releitura.jsonl --documento docs/avaliacao.md
```

## Medir um modelo pago

**Só a partir de 16/01/2027, com autorização do operador.** O plano, os tetos e a regra de decisão estão na
[#55](https://github.com/lucaspretti/sentinela/issues/55). O programa recusa antes dessa data, sem `--teto` ou com modelo de preço
desconhecido.

1. Ensaiar sem gastar. Usa a biblioteca oficial contra um servidor falso nesta máquina:

```bash
uv run --group medicao pytest tests/test_modelo_claude.py
```

2. O operador entra na conta da API nesta máquina com `ant auth login`
   ([instalação](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)). Nenhuma chave passa pelo código nem pela conversa.

3. Reconferir os preços em `modelo_claude.py` com a [página oficial](https://platform.claude.com/docs/en/about-claude/pricing).

4. Medir no desenvolvimento, com o teto autorizado em dólares:

```bash
uv run --group medicao python experimentos/medir.py --fornecedor anthropic --modelo claude-haiku-5-5 --teto 2 --conjunto desenvolvimento --condicao com_fonte com_ruido sem_fonte --saida dev-haiku.jsonl
```

**Como o teto funciona.** Cada chamada anota em `~/.sentinela/caixa.jsonl` o pior caso antes de sair e o valor real depois. Se algo cai
no meio, vale o pior caso. O arquivo fica fora do repositório para o teto valer em todos os clones deste computador: não o apague e
meça sempre na mesma máquina. `--teto` é a soma de tudo o que já está na caixa, de todos os modelos: para somar US$ 20 do Sonnet
aos US$ 2 do Haiku, o teto é 22. Quando não cabe outra chamada, a medição para, e continua de onde parou com um teto maior.
A conta usa os preços do código. Quem manda é a fatura: confira no dia seguinte.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `congelar.py` | Lê as fontes do corpus e guarda o texto |
| `fontes.json` | Endereço, resumo criptográfico, tamanho e data de cada fonte, ou por que não abriu |
| `medir.py` | Passa cada caso pelo núcleo, nas três condições |
| `atacar.py` | Páginas e mensagens feitas para enganar o modelo, e mensagens com mais de uma alegação |
| `julgar.py` | O Qwen4 lê se o trecho citado sustenta a resposta, e o código confere os números |
| `juntar.py` | Junta as duas leituras: o Claude julga, o Qwen4 dá o alarme, e a prova copiada tem de estar no trecho |
| `provar_leitor.py` | Mede se esse leitor lê bem, com respostas já lidas e com defeitos plantados |
| `refazer.py` | Estraga a citação de propósito e vê se o modelo conserta quando o núcleo diz qual número falta |
| `ordem.py` | Tira da alegação o "depois da eleição", ou força um "confirmado", e vê se a notícia velha ainda passa. Tem mensagens no jeito do WhatsApp e armadilhas |
| `relatar.py` | Faz todas as contas do documento e confere as metas aprovadas |
| `entregar.py` | Vê se a prova chega ao modelo, sem chamar o modelo. Leva menos de um minuto |
| `colunas.py` | Vê se o modelo lê o número do ano certo numa tabela de PDF. Usa frases feitas a partir da própria tabela, em `colunas.jsonl` |
| `trechos.jsonl` | Os 23 fatos desse teste, com a prova que precisa chegar e as consultas que o Qwen4 escreveu |
| `checar.py` | A porta única: checa um link, uma frase, uma loja ou uma imagem do começo ao fim, com a internet de verdade |
| `entrada.py` | A regra fixa que escolhe entre notícia, loja e perguntar. Não abre página nem chama modelo |
| `provar_entrada.py` | Mede essa regra com links novos, do RSS de veículos e de busca por produtos |
| `link.py` | Conta se o link que a resposta curta mostra prova o motivo, com as notas das duas leituras. Não chama modelo |
| `idade.py` | Compara a data que o leitor achou na página com a que está no endereço dela, e conta quando o aviso de página antiga sairia. Não chama modelo |
| `data_da_fonte.py` | Compara a data que aparecia ao lado da fonte com a de agora, nas mesmas páginas, e as duas com a do endereço. Não chama modelo nem abre site |
| `abrir.py` | Repete checagens gravadas abrindo as páginas uma de cada vez e em levas, e compara o que foi lido e o tempo. Não chama modelo nem busca |
| `alegacoes.py` | Junta checagens gravadas em mensagens de três alegações e compara checar uma depois da outra e as três juntas. Não chama modelo, busca nem site |
| `velhas.py` | Mede se a pergunta tirada de um link antigo diz de quando é o fato, se a resposta trata bem a notícia velha, e se duas versões da instrução dão o mesmo selo. Casos em `velhas.jsonl` |
| `lado_a_lado.py` | Compara dois modelos nas mesmas frases e ataques, e lista cada resposta que divergiu. Não chama modelo |
| `procurar.py` | Mede se a busca de verdade leva a prova até o modelo, separado de a resposta sair certa. Também compara duas versões da instrução |
| `busca_agy.py` | A busca do `agy`. Só devolve endereços, e é recusada se ele usa outra ferramenta |
| `ler_imagem.py` | O Luna copia o texto de uma imagem, duas vezes. Se as leituras discordam, nada é checado. Também mede a leitura de uma pasta |
| `desenhar.py` | Desenha as imagens de teste, com `uv run --with pillow`. Só no macOS, por causa das letras. As imagens não ficam no repositório |
| `loja.py` | Junta os sinais de fora sobre uma loja, monta a resposta e mede com lojas ruins, boas e páginas plantadas |
| `fontes.py` | O encaixe das fontes: o registro, a consulta a todas e a versão delas como ferramentas de um agente |
| `listas.py` | Copia as três listas oficiais, só com endereço e data |
| `busca_aberta.py` | Acha páginas pela busca do Google e abre só as de sites que aceitam programas |
| `busca_tavily.py` | A busca no índice do Tavily. Não pede que ele abra endereço, e para antes de gastar a reserva do mês |
| `modelo_pi.py` | Chama o modelo local e, por assinatura, o Luna |
| `reler.py` | Refaz só a segunda leitura das respostas "Sem conclusão" já gravadas, para medir se reler a página aberta ajuda |
| `gasto.py` | Conta quanto cada modelo gastaria por frase, pelo preço público, sem contar o que o `agy` manda por conta própria |
| `modelo_agy.py` | Chama o Gemini 4 Neon ou o Hydrogen, da assinatura do Google, sem ferramenta nenhuma |
| `modelo_claude.py` | Chama o modelo pago, com o teto, a caixa e a trava de data. Ainda não foi usado |
| `resultados/` | Primeira medição, segunda (`-2`), os casos de data (`datas`, só desenvolvimento), as leituras dos trechos (`apoio`, do Claude, e `leitor`, da prova do Qwen4, com a releitura dos desacordos) a de refazer (`refazer`, só desenvolvimento), a da ordem dos fatos (`ordem`, só desenvolvimento, e `ordem-antes`, com as frases verdadeiras no código do commit `8ec9c4e`, de antes do conserto), a do Luna e a do Qwen4 nas mesmas frases (`modelos-luna` e `modelos-qwen4`, só desenvolvimento), a do Neon e a do Hydrogen nas mesmas frases e ataques (`modelos-neon` e `modelos-hydrogen`), os tokens de cada um (`gasto`), a segunda leitura das respostas "Sem conclusão" dos dois (`reler-neon` e `reler-hydrogen`), os links checados (`links`), as datas das páginas (`idade`), a data ao lado da fonte antes e depois do conserto (`data-da-fonte`), o tempo de abrir páginas (`abrir`), a comparação das três alegações (`alegacoes`), as notícias velhas (`velhas`), as imagens lidas e as checadas (`imagens-lidas` e `imagens-checadas`), as rodadas de lojas (`lojas`), os links da prova da entrada (`entrada`), as frases com a busca de verdade (`busca`, só desenvolvimento, `busca-depois`, com os consertos, `busca-tempo`, com a `dev-14` sozinha, e `busca-leitura`, com o que cada leitor disse), as 24 frases novas nos dois jeitos (`whatsapp`, `whatsapp-leitura` e `whatsapp-depois`, com a `zap-06` e a `zap-21` repetidas depois do conserto), a leitura da coluna certa (`colunas` e `tabela-sergipe`, com a `dev-14` repetida), a da falta de registro (`sem-registro`, com os primeiros oito casos, `sem-registro-etapa`, só da etapa que decide, `sem-registro-ensaio`, com todos uma vez na v16, `sem-registro-final`, a que valeu, e `sem-registro-depois`, com a `zap-21` no jeito do WhatsApp), as notas de cada página citada e o link de antes e de agora (`link`) e a segunda leitura dos rótulos da reserva. Cada resposta, com a conclusão, o motivo e o começo de cada trecho citado: 300 letras de site oficial, 80 dos outros |

## Regras

- **O conjunto de avaliação é para medir, não para ajustar.** Cada uso é anotado em
  [`docs/corpus/README.md`](../docs/corpus/README.md). Instrução e limites mudam só com o de desenvolvimento.
- **O conjunto reserva está lacrado.** `medir.py` só aceita `--conjunto reserva` com `--protocolo` e o endereço do
  protocolo publicado numa issue. As páginas dele só fazem ruído nele mesmo, para as medições antigas não mudarem.
- Mudou o texto de `src/sentinela/instrucoes.py`, suba `VERSAO`.
- Site que recusa programas fica de fora. Não contornar, nem pedindo que outro serviço abra no nosso lugar.
