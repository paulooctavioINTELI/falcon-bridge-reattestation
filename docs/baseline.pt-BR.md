# Dados e reprodução do ensaio de reatestação

**Custo e previsibilidade da reatestação com Falcon-512 em pontes entre blockchains**  
Paulo Octavio de Paula · Inteli

## Conferir os resultados

Na raiz do repositório, execute com Python 3.12.

```sh
python3.12 reproduzir.py conferir --saida tabelas_conferidas
```

Este comando usa a biblioteca padrão do Python e os dados fornecidos. A conferência verifica a integridade dos arquivos, o custo registrado em cada cenário do piloto e do controle ECDSA, os eventos de entrega nas réplicas e as contagens de SHAKE256. Depois, reconstrói as estatísticas e a figura. Os três arquivos recalculados devem coincidir com os publicados. A pasta de saída deve ser nova. Sem a opção `--saida`, o programa confere os resultados em uma pasta temporária.

A tabela `medianas.csv` traz os resultados por tamanho de lote, em unidades de gas. Cada raiz recebeu 30 pares de assinaturas. O intervalo da mediana usa 20 mil reamostragens com reposição por raiz e semente registrada em `estatisticas.json`. O mesmo JSON contém o diagnóstico por quantidade de blocos da função SHAKE256 e a aplicação, aos 480 recibos de publicação e de entrega recuperada, da fórmula do piso de dados da EIP-7623. A figura que exibe o custo das 90 publicações é gerada em LaTeX.

## Reexecutar as transações

```sh
python3.12 reproduzir.py evm --saida nova_execucao
```

O comando compila os contratos, reexecuta o piloto, as verificações isoladas, o controle ECDSA e as 90 publicações com os vetores públicos. Reconfere os campos de cada observação com os dados distribuídos e recria as tabelas e a figura. Na pasta de saída ficam a análise recalculada e os novos recibos. Os horários e hashes dos blocos locais podem variar.

A primeira execução pode precisar de internet para instalar os pacotes em um ambiente temporário e obter o compilador. Em Linux x86-64, o programa verifica o SHA-256 do binário oficial do Solidity. Quem já dispõe de Python com os pacotes fixados e do compilador pode apontar a variável `SOLC` para o executável local. Em outros sistemas, forneça o binário compatível por essa variável. A opção `--processos 1` mede os três tamanhos de lote em sequência. Ambos os modos usam verificações internas do Python e requerem a execução normal, sem a opção `-O`.

## Ambiente medido

A execução de referência utilizou Debian GNU/Linux 13, x86-64, processador AMD EPYC 9V74, Python 3.12.16 e o compilador Solidity 0.8.25 (`b61c2a91`), com otimizador em 10.000 execuções e `viaIR` desativado. A rede local aplica as regras Cancun, com teto de 30 milhões de gas por bloco. O backend é Py-EVM 0.12.1b1, acessado com eth-tester 0.13.0b1 e Web3.py 7.13.0. As assinaturas Falcon-512 com preenchimento fixo foram geradas com pqcrypto 0.3.4. O arquivo `experiments/pilot/ambiente/requirements.lock.txt` registra as versões do ambiente EVM. O programa da raiz fixa as dependências adicionais usadas com pqcrypto.

## Conteúdo do pacote

| Caminho | Conteúdo |
| --- | --- |
| `experiments/pilot/` | Contrato de destino, verificador Solidity, chaves públicas, assinaturas e recibos do piloto. O subdiretório `diagnostico/` reúne as verificações individuais. |
| `experiments/replicas/` | Três chaves públicas de teste, 180 assinaturas congeladas, código de geração e medição, recibos, conferência de repetição e 90 observações em CSV. |
| `experiments/ecdsa/` | Controle ECDSA com três publicações antes do corte e treze entregas das mesmas folhas testadas na via Falcon. |
| `experiments/analysis/` | Análise em Python e resultados usados no artigo. |
| `SHA256.json` | Hash de cada arquivo fornecido, calculado antes da compactação. |

Os dados representam uma rota sintética, com filas de oito mensagens e um contrato de destino em EVM local. A execução com os vetores congelados permite conferir as mesmas transações. O gerador em `experiments/replicas/gerar.py` documenta como obter outra amostra com chaves de teste novas e sais independentes.

O código do ETHFALCON corresponde à revisão `5d60fa17`. Os avisos de licença do projeto, de InterfaceVerifier e de SSTORE2 acompanham os respectivos fontes em `experiments/pilot/vendor/ethfalcon/`. O arquivo `sources.json` dessa pasta preserva a proveniência e o SHA-256 de cada arquivo de terceiros.
