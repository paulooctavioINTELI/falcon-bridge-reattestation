# Vetores de atestação Falcon-512

O arquivo `falcon.json` fixa três chaves públicas e seis assinaturas sobre três mensagens de 32 bytes. As duas primeiras chaves assinam cada raiz. A terceira é o membro ausente do quórum. O ensaio de gas usa sempre este arquivo, cujo SHA-256 é `b1d3cbe7acaac3d160a868664979303ae7ebbfd264ef68451a4fcca700936365`.

## Conferir ou gerar

Instale `pqcrypto==0.3.4` e execute `python vetores/falcon_vectors.py` a partir do diretório do experimento. A verificação confere os bytes canônicos com a implementação PQClean distribuída pelo pacote e confere independentemente a equação Falcon no anel, usando convolução de inteiros e o limite da norma quadrática. O script também verifica as seis assinaturas com um digest modificado e com uma chave de outro atestador, esperando rejeição. Para produzir outra amostra, execute `python vetores/falcon_vectors.py --generate novos-vetores.json`. A geração usa nova aleatoriedade para chaves e assinaturas. O ensaio publicado usa os vetores congelados para que seus recibos possam ser reproduzidos sem qualquer material secreto.

## Conteúdo assinado e representação na ABI

- Para cada cenário, os identificadores das mensagens vão de 1 a *k*, com *k* igual a 1, 4 ou 8. A folha é SHA-256 de um byte 0x00 seguido do ID em 32 bytes big-endian. Cada nó interno é SHA-256 de 0x01 seguido dos dois hashes-filhos ordenados lexicograficamente. Com apenas uma folha, a própria folha é a raiz.
- Cada signatário recebeu os 32 bytes brutos de SHA-256 de `IT3:AVAX-ETH:RECOVERY:v1` (ASCII) concatenado à raiz. O marcador identifica a rota e a versão do experimento. O SHAKE256 interno de Falcon permanece parte do esquema de assinatura.
- `public_keys_encoded` e `encoded` guardam as chaves públicas de 897 bytes e as assinaturas originais no formato padded de 666 bytes, respectivamente. A ABI do verificador ZKNOX recebe o sal de 40 bytes e 32 palavras de 256 bits para o polinômio da assinatura. Cada palavra reúne 16 resíduos módulo 12289 em campos de 16 bits, com o primeiro coeficiente nos bits menos significativos. As chaves em `keys` usam o mesmo empacotamento na ordem NTT esperada pelo verificador. Esta amostra foi conferida também contra a transformação iterativa de ZKNOX na revisão `3ac5f5dc0b204e91df4f68e347ade2bd4a82bb37`.
- Chaves privadas foram usadas apenas em memória durante a geração. A verificação offline e a reprodução do experimento utilizam somente material público.

[Implementação de assinatura utilizada](https://pypi.org/project/pqcrypto/0.3.4/) · [Verificador Solidity fixado](https://github.com/ZKNoxHQ/ETHFALCON/tree/5d60fa17f98fc1ca5f1791d9145c5d81a18b6152) · [Transformação NTT usada para conferência](https://github.com/ZKNoxHQ/NTT/tree/3ac5f5dc0b204e91df4f68e347ade2bd4a82bb37)
