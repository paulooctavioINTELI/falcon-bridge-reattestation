# Referência de escala da fila

A observação cobre o tráfego da rota CCIP v1.5.0 da Avalanche C-Chain (origem) para a Ethereum (destino) durante sete dias de operação. Serve para comparar a escala do ensaio sintético com um exemplo concreto. Os resultados de gas do ensaio independem desta amostra.

## Recalcular com Python 3

Execute `python3 conferir_escala.py` neste diretório. O programa lê os logs comprimidos locais, verifica seus digests e imprime o resultado. Usa apenas a biblioteca padrão. No período de 14 a 20/11/2025 (UTC) houve 101 envios. O maior número de mensagens observadas simultaneamente entre envio e execução foi dois, por 482 segundos no total.

## O que foi contado

Os arquivos contêm os campos de logs necessários para verificar o número de sequência, o identificador da mensagem e os horários, preservados da resposta do indexador. O contrato OnRamp emite o evento de envio. No OffRamp, a mudança para o estado 2 registra a execução bem-sucedida. O código decodifica as palavras de ABI e exige correspondência entre número de sequência e ID nas duas redes. A janela dos arquivos inclui um dia a mais em cada extremidade. Contém 127 sequências consecutivas (3163 a 3289), todas com execução bem-sucedida identificada. Uma duplicata parcial da sequência 3251 é resolvida pelo log do recibo e pelo cabeçalho do bloco antes da deduplicação. O recorte de campos correspondente está em `recibo_parcial.json`.

A ocupação da coorte no instante t é a contagem de mensagens cujo horário de envio S e horário de execução E satisfazem S ≤ t < E. Eventos com o mesmo segundo são processados juntos. Os horários correspondem à inclusão em blocos em duas redes diferentes, com precisão de segundos. Essa medida usa o relógio registrado nos blocos e não mede finalidade. A janela de interesse começa às 00:00:00 UTC de 14/11 e termina antes das 00:00:00 UTC de 21/11. O pico se refere aos envios conhecidos. Uma mensagem iniciada antes de 13/11 e pendente durante toda a janela ampliada ficaria fora da contagem. Todos os envios arquivados têm execução observada até o fim de 21/11. A escolha de uma única semana e uma única rota permite ilustrar a escala em tráfego normal. A fila durante uma migração real permanece desconhecida.

## Origem e conferência dos registros

O arquivo `fontes.json` identifica o registro de contratos da Chainlink por commit, os endereços e tópicos, os intervalos de blocos, as duas requisições públicas de logs, a ABI e a consulta do recibo e do bloco usados para a duplicata. No registro da Chainlink, siga `avalanche-mainnet → mainnet → onRamp` e `mainnet → avalanche-mainnet → offRamp`. Para confrontar cada arquivo com a fonte, consulte a URL `getLogs` correspondente e compare os objetos da lista `result` pelos oito campos arquivados. O digest é do arquivo JSON descomprimido no suplemento.

Um exemplo do pico ocorreu em 15/11/2025. As sequências 3193 e 3194 entraram às 06:40:23 e 06:40:47 UTC e ambas foram executadas às 06:42:35 UTC na mesma transação da Ethereum. [Envio 3193](https://subnets.avax.network/c-chain/tx/0x9531a658d0052c5116251a802cfce0aa6bddb72b5ba14730b9716c2837bebab0) · [Envio 3194](https://subnets.avax.network/c-chain/tx/0x011014bf809a50dc51fdd695e30aacf62dd79f598501127bdba311c41d18aad6) · [Execução das duas mensagens](https://etherscan.io/tx/0x5afc94b9d840ab4b6bbc5f3afe7a5745fdebd18caf6a1aa437b8d027aa4d1f18#eventlog)
