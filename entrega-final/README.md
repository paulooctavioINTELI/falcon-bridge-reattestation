# Custo e previsibilidade da reatestação com Falcon-512 em pontes entre blockchains

Paulo Octavio de Paula · Inteli · Tópicos Avançados em Criptografia · dezembro de 2026

## Leitura e conferência

O artigo tem dez páginas. A fonte LaTeX é autocontida e pode ser compilada com pdfLaTeX em três passagens.

Extraia todo o ZIP e, na pasta que contém este guia, execute com Python 3.12 sem otimização.

```sh
python3.12 conferir_tudo.py
```

O comando confere os hashes SHA-256 e recalcula as métricas dos dados preservados sem consultar a rede. A conferência estatística não executa bytecode. O manifesto protege contra alterações acidentais e não constitui assinatura de autoria.

## O que mudou nesta entrega

| Questão | Onde encontrar no artigo | Evidência |
|---|---|---|
| Quanto custa a publicação com outras raízes e chaves? | Seções 4.3 e 5.5, Tabela 6 | `extensao/vetores.json`, `previsoes.csv` e `resumo.json` |
| O limite do nó e o consumo simulado coincidem? | Seções 5.5 e 6.1 | `extensao/recibos.jsonl` e `extensao/simulacoes.jsonl` |
| Pode-se filtrar sais por custo? | Seção 6.2 | Especificação Falcon v1.2, algoritmo 10 e seção 2.2.2. O ensaio preservou os sais da biblioteca. |
| Quantas assinaturas cabem em uma publicação? | Seção 6.3 | 30 publicações adicionais nos últimos registros de `extensao/recibos.jsonl` |
| Como reproduzir o piloto, a Figura 2 e as Tabelas 1 a 5? | Seções 4 e 5 | `experimento/README.md` e `experimento/docs/reproduction.pt-BR.md` |

A pasta `experimento` conserva o ensaio [e654ce96](https://github.com/paulooctavioINTELI/falcon-bridge-reattestation) tal como documentado originalmente. A observação de seu README sobre a ausência de comparação com RPC diz respeito àquela versão. O estudo complementar está em `extensao`, neste pacote. A nova amostra não foi incorporada às tabelas originais.

## Como ler os dados do estudo complementar

A unidade de teste é uma publicação com suas entregas. Cada uma das 15 raízes foi usada pelas duas duplas. As 20 observações de uma mesma raiz compartilham o lote e não são 20 raízes independentes. Para cada tamanho k em 1, 4 e 8, a raiz de índice r em 1 a 5 usa identificadores de 1000k + 10r + 1 a 1000k + 10r + k. A numeração não se sobrepõe entre lotes. Os tamanhos não são uma amostra aleatória de tráfego.

O arquivo `modelo.py` ajusta as medianas da publicação e a reta de entrega exclusivamente com as 90 observações de `experimento/experiments/replicas/resultados/observacoes.csv`. A reta usa as três médias de entrega com pesos iguais. Um único conjunto de parâmetros é usado nas 300 previsões. O ajuste contém as faixas 16, 17 e 18. Um valor inédito de H exigiria um tratamento adicional.

Em `previsoes.csv`, grupo, k, r e j identificam a dupla, o tamanho, a raiz e a repetição. As colunas a e b contam blocos por assinatura e H soma os dois valores. F representa o consumo de publicação. A coluna rpc traz o limite indicado para publicar. As colunas observado, antes, com_H, rpc_entrega_modelada e simulado expressam gas por mensagem. Para rpc_entrega_modelada, o limite substitui somente a previsão de publicação. As entregas continuam modeladas. O erro dessa coluna indica o que acontece se o limite for usado como previsão de consumo. A simulação em sequência usa todas as chamadas. Em `resumo.json`, as trincas de custos registram mínimo, mediana e máximo. Os tempos locais em nanossegundos são diagnósticos brutos de chamadas distintas, sem controle de carga. Não servem como comparação de desempenho.

Em cada linha de `recibos.jsonl`, pub e entregas guardam recibos em hexadecimal. Os campos limite_consumo e rpc_menos_um registram os controles via eth_call no bloco anterior. O campo duplicata registra a nova consulta após a publicação na primeira repetição por raiz e dupla. Em `simulacoes.jsonl`, chamadas preserva a resposta de cada operação em um único bloco simulado com validation=false. O campo teste registra a consulta com limite igual à mediana de publicação da faixa H arredondada para cima. Os arquivos compartilham o SHA-256 da chamada de publicação. Os controles por consulta não geraram transações revertidas na cadeia. A extensão isola a publicação e as novas entregas a partir do estado pós-corte. O teste pareado das políticas completas pertence ao experimento original.

O ensaio de quórum conserva a primeira raiz unitária da dupla A e expande o conjunto progressivamente até cinco assinaturas. A função contratos em `medir_rpc.py` produz as variantes a partir do contrato original, amplia o cadastro e exige índices estritamente crescentes. A função legada não é acionada nessa extensão. As dez repetições por quórum reutilizam o prefixo de assinaturas correspondente. O teto da EIP-7825 foi aplicado aos custos observados em Cancun.

## Reexecução opcional em uma EVM local

O ambiente usado foi Linux x86-64, Python 3.12.16, Solidity 0.8.25+commit.b61c2a91 e Anvil 1.7.1, com limite de bloco de 30 milhões e regras de Cancun. Instale as dependências no ambiente virtual e coloque os dois executáveis no PATH, ou defina SOLC e ANVIL com caminhos absolutos. A instalação pode exigir internet. O ensaio usa somente a interface de loopback. Não configure carteira nem conta real.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r experimento/requirements.txt
cd extensao
python medir_rpc.py --saida repeticao.jsonl
python medir_rpc.py --simular --saida simulacao_nova.jsonl
python conferir.py repeticao.jsonl simulacao_nova.jsonl
```

Use nomes de saída que ainda não existam. O comando final confronta previsões, limites, eventos, controles e custos com os arquivos salvos. Tempos locais e hashes de blocos podem variar. Para a primeira amostra, consulte o guia da pasta experimento. Os vetores públicos bastam para reproduzir os resultados. A função gerar cria outra amostra aleatória em diretório de trabalho separado, sem gravar as chaves privadas. A amostra nova não reproduzirá os valores publicados.

| Binário de referência | SHA-256 |
|---|---|
| solc Linux | c42aada7a52057ddbed93ec011235e256c564c440b68dbaac5ae482babbb3d6d |
| anvil Linux | 10c1c727d6c1de973aeb160e59875b9a9a23464d6e74149ee8abb30b3500311b |

O projeto é um protótipo acadêmico. Os testes não autorizam transferências reais e não comprovam a segurança de uma ponte em produção. O Codex auxiliou na implementação, na execução local, na análise e na preparação dos materiais.
