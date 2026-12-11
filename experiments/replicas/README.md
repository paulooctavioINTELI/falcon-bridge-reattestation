# Variação do custo de reatestação com assinaturas independentes

Os contratos, as árvores e os dados do piloto estão em `../../experiments/pilot/`, relativos a esta pasta. O módulo `caminhos.py` também aceita um caminho alternativo em `BASE_EXPERIMENTO`.

## Amostra e execução

Foi gerado um comitê de três chaves públicas Falcon-512 padded com PQClean, via pqcrypto 0.3.4. Os membros 0 e 1 assinaram todas as mensagens de atestação. Para cada uma das três raízes fixas, produziram 30 pares de assinaturas. Cada assinatura empregou o gerador aleatório da biblioteca. As 180 assinaturas têm sais distintos e foram conferidas por PQClean e pela equação do Falcon em aritmética inteira. O gerador escreve apenas vetores públicos. O piloto usa outras chaves e permanece identificado separadamente no ensaio-base.

Em cada cenário, uma EVM Cancun inicia com contratos novos e o mesmo modelo de bytecode do piloto. O destino registra antes do bloco 5 o compromisso antigo, quando existe. O programa entrega uma vez as mensagens com raiz anterior, mede a política de preservação e salva esse estado. Para cada par de assinaturas, restaura esse estado, publica a raiz e envia uma transação por entrega recuperada. Cada recibo deve indicar sucesso. O contrato deve aceitar a raiz e terminar com os oito identificadores consumidos. Esse compartilhamento do prefixo entre as ramificações evita repetir as mesmas entregas de preservação 30 vezes e mantém idêntico o estado anterior à publicação para um dado k. Valores de gas consideram tanto execução como o custo intrínseco da transação.

O arquivo `vetores.json` contém chaves públicas, raízes, resumos assinados e assinaturas no formato público compacto. A pasta `resultados/` reúne as transações, estados iniciais, ambiente, campos de cada observação em CSV e conferência da repetição. Os hashes de bloco podem variar entre execuções por causa do relógio local; `conferir_replicas.py` compara as medições e o conteúdo dos eventos. A unidade da amostra é uma publicação de raiz com duas assinaturas. As parcelas da entrega e da preservação são determinísticas para as mensagens e as provas fixadas. O mesmo número de réplica entre raízes não denota emparelhamento estatístico dos sais.

## Reprodução

Na raiz do repositório, execute `python reproduzir.py evm` conforme as instruções gerais do suplemento. Para rodar somente as réplicas, instale o ambiente e o compilador indicados em `../../experiments/pilot/README.md` e a dependência de assinatura `pqcrypto==0.3.4`. Com `SOLC` apontando para o compilador, execute a partir desta pasta:

```sh
python -B medir_replicas.py --vetores vetores.json --saida nova_execucao
python -B conferir_replicas.py resultados nova_execucao
```

A reprodução utiliza os vetores publicados e deve retornar os mesmos campos de gas, contagens de entrega, calldata, candidatos e blocos SHAKE256. Para conduzir uma amostra adicional com outras chaves e novos sais, use uma pasta vazia para os resultados e um novo caminho para os vetores:

```sh
python -B gerar.py --n 30 --saida outros_vetores.json
python -B medir_replicas.py --vetores outros_vetores.json --saida outra_amostra
python -B conferir_replicas.py --vetores outros_vetores.json outra_amostra
```
