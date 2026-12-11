# Sensibilidade ao ML-DSA-44 da Fireblocks

Neste ensaio, a política de recuperação publica as mesmas três raízes do ensaio Falcon e entrega as mensagens com as mesmas provas de Merkle. O comitê tem três membros e exige duas assinaturas sobre o mesmo resumo de 32 bytes. Para cada raiz de 1, 4 ou 8 mensagens, os mesmos dois membros assinaram 30 vezes com ML-DSA-44. Foram geradas 180 assinaturas distintas. Os vetores guardam as chaves públicas, os resumos e as assinaturas utilizados.

O contrato adaptado passa ao verificador o endereço de uma chave pré-processada em nome do signatário. O verificador Fireblocks foi compilado com Solidity 0.8.30 e viaIR, e a bridge com Solidity 0.8.25 sem viaIR. Os dois usaram Cancun e otimização em 10.000 execuções. A revisão de origem configura Osaka. Adotamos Cancun para manter as regras de gas do ensaio principal. O limite de bloco local foi de 30 milhões de gas. O corte ocorreu no bloco 9 devido às implantações adicionais. A ordem de publicação e entrega em relação ao corte foi mantida. O ambiente restaura o estado para cada par de assinaturas.

| Mensagens recuperadas | Pares de assinaturas | Gas mediano da publicação | Gas das entregas somadas | Gas mediano adicional por entrega |
|---:|---:|---:|---:|---:|
| 1 | 30 | 2.580.505 | 49.155 | 2.629.660 |
| 4 | 30 | 2.580.675,5 | 206.604 | 696.819,875 |
| 8 | 30 | 2.580.086 | 423.180 | 375.408,25 |

As transações de publicação contêm 5.188 bytes de calldata cada. As duas assinaturas ocupam 4.840 desses bytes. As frações na tabela decorrem do cálculo da mediana de 30 observações e da divisão por lote. O custo da publicação inclui o cadastro da raiz na bridge e as duas chamadas ao verificador. O resultado por entrega soma a publicação e as provas de entrega e divide o total pelo número de mensagens recuperadas.

O cadastro de cada chave consumiu 4.434.453, 4.434.513 e 4.434.609 gas em três transações de criação de contrato. Cada uma depositou 20.545 bytes de chave pública pré-processada. As implantações do auxiliar Keccak e do verificador consumiram 4.716.322 e 5.175.028 gas, respectivamente. Esses custos antecedem o corte e podem ser compartilhados por várias recuperações. Uma comparação do custo de adoção precisa considerar o número de raízes efetivamente publicadas e a frequência de rotação das chaves.

## Conferência

A partir da raiz do pacote completo, o comando abaixo confere os recibos e o resumo em CSV com a biblioteca padrão do Python. Cada entrega é confrontada com o ensaio Falcon pelos bytes de calldata e pelo gas consumido. Também são verificados os hashes das fontes de terceiros.

```sh
python -B evaluation/mldsa/conferir.py
```

Para executar a EVM, use o ambiente Python do ensaio principal com `pqcrypto==0.3.4` e os dois compiladores. Informe o caminho de cada executável e um diretório de saída vazio. O primeiro comando executa os vetores já arquivados. O segundo recalcula os resultados.

```sh
SOLC=/caminho/solc-0.8.25 SOLC_30=/caminho/solc-0.8.30 python -B evaluation/mldsa/medir.py --saida /tmp/mldsa-reexecucao
python -B evaluation/mldsa/conferir.py --resultados /tmp/mldsa-reexecucao
```

O arquivo `vetores.json` torna os custos da amostra reproduzíveis. Na repetição registrada em `resultados/repeticao.json`, as 90 publicações e 390 entregas tiveram os mesmos valores de gas, resumos de calldata, status e eventos. A repetição usou os mesmos vetores e preserva o tamanho amostral de 30 pares por raiz. Para coletar uma nova amostra com chaves e assinaturas diferentes, execute `medir.py --gerar /tmp/novos-vetores.json` e informe esse arquivo com `--vetores` na medição e na conferência. Na conferência da nova amostra, use ainda `--saida /tmp/novo-resumo.csv`. A preparação descarta as chaves privadas.

A interpretação se limita à implementação e ao perfil medidos. ML-DSA-44 e Falcon-512 têm categorias de segurança distintas. As fontes utilizadas estão em `vendor/fireblocks` e os hashes constam em `proveniencia.json`. [Implementação Fireblocks na revisão medida](https://github.com/fireblocks-labs/evm-ml-dsa-verifier/tree/cca262b537a5ac2ee55efb427e5c61de0308e566).
