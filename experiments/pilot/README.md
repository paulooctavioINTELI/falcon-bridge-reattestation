# Ensaio local de recuperação de mensagens no corte de uma bridge

Reproduz o custo incremental das entregas no contrato de destino. A parte executada consiste em quatro estados sintéticos de uma fila com oito mensagens. Domínio de rota, chaves e assinaturas servem exclusivamente ao ensaio local.

## Reprodução

A execução de referência usou Python 3.12.16 em Linux x86-64 e solc 0.8.25. A partir deste diretório, execute:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r ambiente/requirements.lock.txt
.venv/bin/python ambiente/solc_setup.py
SOLC="$PWD/ambiente/solc" .venv/bin/python -B medir.py --output execucao_a
SOLC="$PWD/ambiente/solc" .venv/bin/python -B medir.py --output execucao_b
.venv/bin/python -B conferir.py execucao_a execucao_b
cmp resultados/resumo.csv execucao_a/resumo.csv
SOLC="$PWD/ambiente/solc" .venv/bin/python -B diagnostico/verificar_gas.py
```

O instalador usa o catálogo oficial de compiladores e verifica o SHA-256 fixado de seu binário Linux x86-64. Em outra plataforma, instale o solc nativo da mesma compilação e ajuste `SOLC`. Os fontes de terceiros usados na compilação estão em `vendor/ethfalcon/`, com revisões e licenças. Os vetores congelados em `vetores/falcon.json` dispensam chave secreta e dependências Falcon nativas para rodar o ensaio. O arquivo `vetores/README.md` explica a conferência independente e como obter outras amostras.

## Como o cenário é construído

1. Para cada valor de *k* (0, 1, 4 e 8), o programa inicializa uma EVM Cancun, implanta o verificador SHAKE256 do ETHFALCON e o contrato `Destino`. Os índices 0, 1 e 2 identificam três membros com chaves ECDSA e Falcon distintas. O bloco de corte é B = 5, e o limite é 30 milhões de gas por bloco.
2. As primeiras *k* mensagens, com identificadores de 1 a *k*, aguardam autorização em B. Se houver mensagens restantes, os membros 0 e 1 assinam, com ECDSA, uma raiz referente a essas 8 − *k* mensagens e o contrato a aceita antes de B. Nenhuma mensagem foi entregue em B. O contrato marca identificadores consumidos e emite eventos de entrega. Uma folha contém um identificador sintético de 32 bytes, sem saldo, contrato receptor ou transferência de tokens.
3. O driver toma um snapshot no bloco B. No braço de base entrega as mensagens previamente autorizadas. Restaura **o mesmo snapshot** no braço de recuperação, repete as entregas anteriores e, para *k* positivo, publica uma raiz assinada pelos membros 0 e 1 com Falcon. Cada uma das *k* mensagens é entregue em transação própria mediante prova de Merkle. Há duas verificações de assinatura por raiz, sem agregação. O cadastro dos membros contém hashes das chaves Falcon. A chamada de publicação envia as duas chaves na representação que o verificador requer, além de enviar as duas assinaturas.
4. O driver lê o consumo de cada um dos oito IDs para conferir o estado final, combina isso com os eventos e soma o `gasUsed` dos recibos das transações de política. As implantações e as publicações legadas estão identificadas no conjunto de recibos como preparação. As sondagens de condições inválidas usam `eth_call` e não geram transações mineradas. Incluem a recusa de uma autorização antiga no bloco B, a recusa de uma raiz Falcon antes de B e verificações de quórum, prova e consumo único quando aplicáveis. As transações efetivamente publicadas pelos braços tiveram status 1.
5. A diferença de gas dos dois braços conta a publicação da nova raiz e cada entrega nova. A diferença de entregas corresponde a *k* neste desenho sem prazo ou limite de admissões. O quociente fica indefinido para *k* igual a zero.

O gas cobre a execução e o calldata das transações do destino no fork Cancun. As medições não incluem sincronização, observação de uma rede de origem, formação de quórum distribuído, finalização entre cadeias ou latência pública. Esta experiência de mecanismo fixa uma rota e chaves de laboratório. Ao variar *k*, a forma do lote, os digests e os bytes assinados também variam. Cada tamanho tem um par fixo de assinaturas. Repetir com esse mesmo arquivo testa reprodutibilidade, não variabilidade estatística de assinaturas independentes.

## Arquivos de evidência

- `resultados/recibos.json` contém os blocos, hashes de transações, status, gas, quantidade de bytes de calldata e de zeros, logs, estado final dos IDs e sondagens de rejeição por cenário. Cada par de políticas registra o mesmo hash inicial no corte. O backend pode variar timestamps e hashes de blocos entre inicializações em máquinas diferentes.
- `resultados/resumo.csv` e `resumo.json` apresentam, por cenário, contagens e custos. `gas_provas_rec` é a soma das transações de entrega das mensagens recuperadas, incluindo verificação de inclusão, consumo do identificador e emissão do evento.
- `resultados/ambiente.json` identifica o compilador, o fork, os pacotes, o hash dos vetores e os hashes dos modelos de bytecode. `resultados/repeticao.json` registra a comparação de 54 recibos de política entre as duas execuções.

- `diagnostico/verificacoes.json` traz os seis recibos de verificação isolada e a decomposição do custo da publicação. A pasta inclui o script para recalculá-los e as contagens de candidatos SHAKE256.
