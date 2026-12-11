# Controle clássico nas mesmas raízes

O controle reproduz a operação de registro de uma raiz antes da retirada da ECDSA. Para cada tamanho de lote (1, 4 e 8), o ensaio inicializa uma EVM Cancun e implanta as mesmas versões do verificador Falcon e do contrato de destino usadas no experimento principal. Os membros 0 e 1 do mesmo comitê de três assinam a raiz pela via ECDSA do contrato. O registro ocorre no bloco 3, antes do corte no bloco 5. Depois do corte, cada mensagem é entregue em transação própria, com a mesma prova que foi usada no lote correspondente da recuperação Falcon. Os signatários usam as chaves ECDSA determinísticas de teste do backend local.

Para cada tamanho, o programa compara a raiz com o vetor Falcon e confirma a aceitação do registro, o evento de autorização clássica e a entrega única de cada identificador. O hash dos dados e o consumo de gas de cada transação de entrega são comparados com os recibos que acompanham a primeira execução da via Falcon. O registro clássico e o registro Falcon usam domínios distintos no resumo assinado e os mesmos identificadores, árvore e raiz.

## Executar

Na raiz do suplemento, o comando `python reproduzir.py evm` inclui a execução deste controle. Para executá-lo isoladamente com as dependências do experimento principal instaladas, use:

```sh
SOLC="$PWD/experiments/pilot/ambiente/solc" python -B experiments/ecdsa/medir_classico.py --base experiments/pilot --saida saida_classico
cmp experiments/ecdsa/resultados/resumo.csv saida_classico/resumo.csv
```

O caminho em `SOLC` deve apontar para o binário Solidity 0.8.25 da compilação `b61c2a91`. O programa compara os hashes dos dois modelos de bytecode em tempo de execução aos valores do experimento original antes de coletar os recibos.

## Ler os resultados

`resultados/resumo.csv` apresenta o consumo de gas do registro ECDSA, das entregas e do lote completo, bem como a divisão desse total pelo número de mensagens. Cada linha corresponde a uma raiz com duas assinaturas ECDSA determinísticas. Os dados completos, incluindo os dados enviados ao registro, os logs e os endereços públicos, estão em `resultados/recibos.json`. Uma segunda execução reproduziu os dados enviados, os eventos, a altura dos blocos e o consumo de gas das três publicações e das treze entregas. O timestamp e os hashes dos blocos locais podem variar entre execuções.

As transações de implantação ficam fora das somas. A via clássica trata uma raiz admitida antes do corte. Seu custo oferece uma referência para a mesma operação de publicação e entrega e fica fora da diferença de gas entre preservar e recuperar depois da mudança.
