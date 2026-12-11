# Sensibilidade ao verificador da autorização de recuperação

A unidade de decisão é uma mensagem entregue a mais. Para um orçamento de *v* gas por mensagem recuperada, recuperar o lote é admissível se o acréscimo total de gas dividido por *k* for menor ou igual a *v*. A preservação exclusiva entrega as 8 − *k* mensagens que já tinham compromisso. As políticas coincidem em cobertura quando *k* é zero. O ensaio usa três tamanhos de lote e uma raiz por tamanho. Os 30 pares por raiz variam a realização da assinatura sob as mesmas duas chaves.

## Dados e reprodução

Execute, na raiz do suplemento, `python evaluation/sensitivity/resumir.py`. O programa lê os recibos de quatro implementações, confere os logs e as entregas, recalcula a tabela e a confronta com `resumo.csv`. As linhas de ML-DSA-44 provêm de `evaluation/mldsa` e as do Falcon de referência de `experiments/replicas`. Os seis arquivos em `recibos/` guardam 180 publicações e 780 entregas recuperadas dos outros dois cenários. Transações preparatórias e entregas já cobertas pelo compromisso antigo aparecem separadamente. O identificador de transação e os hashes de calldata e bloco permitem conferir o encadeamento de cada repetição. Os timestamps locais e os hashes de bloco podem mudar ao executar novamente.

Para executar as duas variantes em EVM, instale as dependências Python do ensaio, incluindo pqcrypto 0.3.4, e disponibilize os compiladores oficiais Solidity 0.8.25 e 0.8.30. O comando abaixo recompila e roda 30 pares por raiz. Um segundo comando confronta os resultados novos com o CSV arquivado.

```sh
SOLC=/caminho/solc-0.8.25 SOLC30=/caminho/solc-0.8.30 python evaluation/sensitivity/medir.py --saida /tmp/sensibilidade --jobs 3
python evaluation/sensitivity/resumir.py --recibos /tmp/sensibilidade
```

## Contratos em Solidity

O cenário falcon8 reutiliza as mesmas 180 assinaturas Falcon do ensaio principal. O adaptador original da ponte recebe os dois sais de 40 bytes, os coeficientes das assinaturas e as chaves públicas pré-processadas fora da cadeia na representação de subanel exigida pelo falcon8. O hash de cada uma das três chaves integra o construtor. Em cada publicação, o contrato confere os dois membros e os hashes das chaves, chama o verificador duas vezes, registra a raiz e emite o evento. As duas implantações adicionais custaram 4.959.763 gas para o auxiliar Keccak-f e 3.906.007 para o verificador. O experimento exclui estas operações únicas do custo marginal de corte.

A revisão do falcon8 consta em `proveniencia.json`, com os hashes dos arquivos da distribuição original. O verificador usa solc 0.8.30, via IR e um milhão de execuções do otimizador, como no perfil da revisão experimental. O contrato da ponte usa solc 0.8.25, sem via IR, e dez mil execuções. A comparação inclui diferenças de implementação, compilador e ambiente de chave. O cenário Fireblocks guarda as chaves expandidas on-chain e usa assinaturas com outro tamanho. O cadastro das três chaves Fireblocks custou 13.303.575 gas, fora da janela de recuperação. As medições desses contratos e suas referências estão em `evaluation/mldsa`.

## Contrafactual com operações nativas

O cenário “EIP-8052” roda a ponte `Destino8052.sol` sobre a EVM Cancun, acrescida de duas rotinas locais de custo parametrizado. Esta é uma projeção do custo sob as tarifas em discussão. O contrato usa duas chamadas por assinatura. A primeira recebe o resumo de 32 bytes seguido da assinatura, calcula o desafio por SHAKE256 e retorna 896 bytes. A segunda recebe assinatura, chave no domínio NTT e desafio, e verifica a relação polinomial e a norma. A ponte cobra a transação, calldata, chamadas, cópias de memória, validação do cadastro, escrita e evento conforme a EVM. O modelo atribui exatamente 1.000 e 2.000 gas às duas operações. Os endereços locais 0x0100 e 0x0102 têm o tratamento de contas quentes das operações nativas. As assinaturas foram verificadas também com PQClean antes da publicação.

A interface do rascunho pede a concatenação de 40 bytes de sal e 626 bytes para o vetor comprimido. Para a codificação de 666 bytes de PQClean usada neste estudo, a conversão remove a etiqueta inicial 0x39 e acrescenta um byte zero ao final da área de padding. A chave externa, 896 bytes, leva a NTT em 512 coeficientes de 14 bits. No emulador a norma é calculada em aritmética inteira após reverter a NTT da chave. As entradas válidas do ensaio cobrem o fluxo de recuperação. O emulador tem finalidade experimental e a tarifa fixa independe do tempo de execução do código Python.

O gas das entregas com prova também foi medido no adaptador desta variante. A mudança na interface de publicação e no bytecode do contrato produz uma pequena diferença no custo de entrega em relação à ponte inicial. Os cálculos incluem os valores próprios de cada implantação.

O CSV também aplica o piso de dados da EIP-7623 separadamente a cada transação de publicação e entrega, mantidas as demais regras de Cancun. Para *z* bytes zero e *u* bytes não zero, o valor utilizado é o maior entre o gas total do recibo e 21.000 + 10(*z* + 4*u*). Essa regra de piso entrou em vigor em Pectra. O cálculo isola seu efeito nos recibos locais.

[ETHFALCON, revisão medida](https://github.com/ZKNoxHQ/ETHFALCON/tree/e531f679ac7da5c91001e76048b56896925d3cbf) · [EIP-8052](https://eips.ethereum.org/EIPS/eip-8052) · [EIP-7623](https://eips.ethereum.org/EIPS/eip-7623)

## Piso alternativo e validade da projeção

A revisão [5ef38012 da EIP-7976](https://github.com/ethereum/EIPs/blob/5ef380124bd68d09c02fa90d0de0f2455f37d5ee/EIPS/eip-7976.md) usa 64 unidades por byte, seja ele zero ou não. O cenário troca apenas o piso e aplica max(gas total do recibo, 21.000 + 64 × bytes) a cada publicação e a cada entrega. As demais condições são as do ensaio. Os dados sem piso servem de controle, e o cenário com piso da EIP-7623 é a referência para a hipótese de operações nativas. A [EIP-7773](https://eips.ethereum.org/EIPS/eip-7773) descreve outras alterações em discussão para Glamsterdam que esse cálculo não incorpora.

Para o lote unitário na projeção alternativa, a publicação consome 250.632 unidades, sendo 21.000 de base e 229.632 pelos 3.588 bytes. A entrega custa 49.202. A participação de 83,6% corresponde à publicação inteira dividida pelo total incremental de 299.834. Na tabela de sensibilidade, o percentual de publicação usa o total incremental do lote como denominador.
