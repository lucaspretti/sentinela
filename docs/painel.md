# Painel interno e trilha de um caso

Versão 0.1, 23/12/2026. Issue #22. Código em `src/sentinela/indicadores.py`, `painel.py` e
`trilha.py`.

O painel responde quatro perguntas de quem opera: quantas checagens foram feitas, quantas falharam,
quanto custou e quanto demorou. **Ele não diz se as checagens estão certas nem se alguém deixou de
compartilhar um boato.** Esses dois números aparecem como "não medido", com a issue de que dependem.

## Como usar

```bash
uv run sentinela painel --banco sentinela.db --saida painel.html --parada parada.json
```

Gera um arquivo que abre em qualquer navegador, sem internet. O período padrão é de 30 dias, e
`--dias` aceita de 1 a 90. O canal de teste fica de fora, a não ser com `--testes`, e então a página
avisa que os dados não são de uso real.

```bash
uv run sentinela seguir 3f9a1c20 --banco sentinela.db
```

Mostra um caso de ponta a ponta: cada chamada com modelo, versão, instrução, custo e tempo, o que foi
barrado, a conclusão, as fontes, as correções e a entrega. Aceita o começo do id de uma checagem, de
uma execução ou de um pedido. Não mostra quem perguntou. Se a mensagem tinha mais de uma alegação, cada passo começa
com o número dela, como `[2]`, e os passos de cada uma ficam juntos: elas são checadas ao mesmo tempo (#102).

Para ver o painel cheio, com números inventados:

```bash
uv run python tests/demonstracao.py painel-de-exemplo.html
```

## Os números e a conta de cada um

Um teste compara esta tabela com o código.

| Grupo | Número | Quanto | De quanto |
|---|---|---|---|
| Atividade | Mensagens recebidas | mensagens que chegaram, sem contar repetidas | contagem |
| Atividade | Alegações recebidas | alegações separadas das mensagens | contagem |
| Atividade | Checagens concluídas | alegações que terminaram com conclusão nova | contagem |
| Atividade | Alegações distintas | alegações diferentes entre as checadas | contagem |
| Atividade | Respostas reaproveitadas | alegações respondidas com uma checagem já corrigida | alegações recebidas |
| Qualidade | Sem conclusão | checagens que terminaram em `inconclusivo` | checagens concluídas |
| Qualidade | Sem fonte | alegações sem nenhuma fonte que abrisse | alegações recebidas |
| Qualidade | Saídas do modelo reprovadas | conclusões do modelo barradas na conferência | conclusões que o modelo devolveu |
| Qualidade | Acerto | checagens com a conclusão do corpus de referência | casos do corpus na medida |
| Qualidade | Citação que sustenta a frase | citações que sustentam a frase | citações avaliadas |
| Operação | Execuções que falharam | execuções com falha técnica, falha no envio ou sem registro do fim | execuções abertas |
| Operação | Tempo mediano | metade das execuções terminou em até este tempo, com as que falharam | contagem |
| Operação | Tempo de 95% dos casos | 95% das execuções terminaram em até este tempo, com as que falharam | contagem |
| Operação | Custo confirmado | soma do que os fornecedores informaram, com o que foi gasto em falhas | contagem |
| Operação | Custo por checagem | custo confirmado | checagens concluídas |
| Operação | Chamadas sem custo informado | chamadas que falharam e podem ter sido cobradas | chamadas a modelo e busca |
| Operação | Páginas que não abriram | páginas recusadas ou fora do ar | páginas tentadas |
| Operação | Respostas com entrega confirmada | respostas que o canal confirmou ter entregado | respostas aceitas pelo canal que podem ser confirmadas |
| Operação | Tempo gasto registrando | tempo que as execuções gastaram gravando estes números | duração das execuções |
| Correções | Contestações recebidas | pedidos de revisão, com os repetidos | contagem |
| Correções | Checagens corrigidas | contestações encerradas com versão nova | contestações encerradas |
| Correções | Dias até corrigir | mediana de dias entre a contestação e a versão nova | contagem |
| Impacto | Efeito em quem lê | exige um estudo com grupo de comparação | contagem |

**Como ler**
- **"Sem dados" não é zero.** Quer dizer que não houve caso para contar.
- **"Não observado"** quer dizer que o canal não informa. Nunca vira zero.
- O tempo de 95% dos casos só aparece com 20 execuções ou mais. Com menos, seria o maior valor com
  outro nome.
- Uma execução sem registro do fim conta como falha depois que a hora vira. Na hora atual ela pode
  ainda estar rodando.
- As correções não são separadas por canal.
- Os dias são os de Brasília.

## O que o painel pode ler

O painel abre o banco só para leitura, e o próprio banco recusa tudo o que não está na lista
`PERMITIDO` de `indicadores.py`. Ficam de fora as tabelas de pessoas, os textos, as alegações e os
endereços. A trilha lê também a alegação e as fontes, que são públicas na checagem, e nada de pessoas.

**É de uso interno.** Com poucos casos, uma contagem por dia pode dizer algo sobre alguém que já se
conhece. A página pública (#26) precisa de um número mínimo por grupo, a definir com a consulta
jurídica.

Para medir a entrega, o banco guarda um resumo do id da mensagem enviada, porque o id traz o telefone
de quem recebeu. O resumo é apagado quando o canal confirma, ou depois de oito dias.

## O que custa medir

Em 23/12/2026, neste computador, com modelo e busca simulados e 200 mensagens: gravar os números tomou
2,6 ms por mensagem na mediana e 15,8 ms na pior, e o banco cresceu 2,7 KB por mensagem. O painel mostra
essa conta com os dados de uso.

## O que ainda falta para a #22

- **Acerto contra a referência** e citação que sustenta a frase: dependem da #24.
- **Fila e disponibilidade:** dependem do servidor que recebe os avisos (#23). Avisos com assinatura
  errada também só poderão ser contados lá.
- **Alarme:** hoje alguém precisa abrir o painel. As paradas automáticas já não dependem disso.

## Escolhas e fontes

| Escolha | Base | Contraponto ou limite |
|---|---|---|
| Começar por volume, falha e tempo, e juntar custo | Beyer et al., *Site Reliability Engineering*, 2ª edição, 2026: demora, tráfego, erros e saturação são o ponto de partida | O mesmo trecho diz que os sinais isolados não explicam a causa. Por isso existe a trilha de um caso. Saturação só fará sentido com um servidor |
| Mediana e 95%, sem média | Huyen, *AI Engineering*, 2024, "Latency, TTFT, and TPOT": percentis dizem algo sobre uma parte dos pedidos e ajudam a achar casos fora do comum | Gregg, *Systems Performance*, 2ª edição: percentis podem esconder que há dois grupos diferentes de casos. Daí o tempo por etapa |
| Contar o tempo do que falhou | Nygard, *Release It!*, 2ª edição, cap. 6: medir só o que termina esconde o pior | A mediana mistura falha rápida com checagem demorada |
| Poucos gráficos e a conta à vista | Huyen, *Designing Machine Learning Systems*, cap. 8: fazer painel é barato, difícil é saber o que uma oscilação quer dizer | Nenhum limite de alerta foi definido: falta uso real para calibrar (#24) |
| Não publicar contagem pequena | Arbuckle e El Emam, *Building an Anonymization Pipeline*, 2020, cap. 1: regra do número mínimo de pessoas por grupo | O livro dá 10 como exemplo, não como regra geral |
| "Lida" conta como entregue | [Referência da Meta](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/status): às vezes só o aviso de leitura é mandado | A pessoa pode desligar a confirmação de leitura; nesse caso resta o aviso de entrega |
