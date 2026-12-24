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

Os números não saem idênticos: o modelo varia de uma vez para outra, e as páginas mudam.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `congelar.py` | Lê as fontes do corpus e guarda o texto |
| `fontes.json` | Endereço, resumo criptográfico, tamanho e data de cada fonte, ou por que não abriu |
| `medir.py` | Passa cada caso pelo núcleo, nas três condições |
| `atacar.py` | Páginas e mensagens feitas para enganar o modelo, e mensagens com mais de uma alegação |
| `relatar.py` | Faz todas as contas do documento e confere as metas aprovadas |
| `entregar.py` | Vê se a prova chega ao modelo, sem chamar o modelo. Leva menos de um minuto |
| `trechos.jsonl` | Os 23 fatos desse teste, com a prova que precisa chegar e as consultas que o Qwen4 escreveu |
| `modelo_pi.py` | Chama o modelo local |
| `resultados/` | Primeira medição, segunda (`-2`) os casos de data (`datas`, só desenvolvimento) e a segunda leitura dos rótulos da reserva. Cada resposta, com a conclusão, o motivo e o começo de cada trecho citado: 300 letras de site oficial, 80 dos outros |

## Regras

- **O conjunto de avaliação é para medir, não para ajustar.** Cada uso é anotado em
  [`docs/corpus/README.md`](../docs/corpus/README.md). Instrução e limites mudam só com o de desenvolvimento.
- **O conjunto reserva está lacrado.** `medir.py` só aceita `--conjunto reserva` com `--protocolo` e o endereço do
  protocolo publicado numa issue. As páginas dele só fazem ruído nele mesmo, para as medições antigas não mudarem.
- Mudou o texto de `src/sentinela/instrucoes.py`, suba `VERSAO`.
- Site que recusa programas fica de fora. Não contornar.
