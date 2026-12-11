# Custos de reatestação em uma ponte por comitê

Na raiz do repositório, execute os comandos abaixo. Os caminhos são relativos à raiz. Consulte também o [guia em inglês](../README.md).

## Conferir as tabelas a partir dos recibos

Com Python 3.12:

~~~sh
python3.12 reproduzir.py conferir --saida tabelas_conferidas
~~~

A conferência usa somente a biblioteca padrão do Python e os arquivos distribuídos. O programa verifica o manifesto SHA-256, compara os recibos da EVM com as observações em CSV e recompõe, em uma pasta temporária, as estatísticas do ensaio e as análises descritas abaixo. A opção `--saida` guarda uma cópia dos resultados em uma pasta nova. Sem essa opção, o programa apenas informa se as verificações passaram.

| Pasta | Evidência |
| --- | --- |
| `experiments/pilot` | Contratos do piloto, verificador Falcon-512, dados de publicação e entrega, verificação isolada e controles do corte. |
| `experiments/replicas` | 30 pares de assinaturas públicas por raiz, recibos das 90 publicações e das 390 entregas recuperadas, controle de repetição. |
| `experiments/ecdsa` | Controle ECDSA no mesmo contrato, três publicações e 13 entregas. |
| `experiments/analysis` | Medianas, intervalos de confiança bootstrap e associação com os blocos de saída do SHAKE256. |
| `evaluation/model` | Validação por raiz excluída do ajuste, com 90 previsões por verificador Falcon. Inclui erros absolutos e relativos e as frequências observadas e esperadas por faixa de blocos SHAKE256. |
| `evaluation/sensitivity` | Recibos de `falcon8` e de uma EVM modificada que cobra o preço proposto na EIP-8052. A tabela compara os custos sob diferentes orçamentos. |
| `evaluation/mldsa` | Controle de sensibilidade com ML-DSA-44, três chaves públicas preparadas, verificador e licenças. |
| `evaluation/traffic` | Dados de contextualização do tamanho da fila e critérios de contagem. |

O manifesto `SHA256.json` identifica o conteúdo dos arquivos. Os parâmetros de compilação e as fontes de terceiros acompanham cada ensaio. O código do material original e sua documentação de ambiente permanecem em `reproduzir_base.py` e `docs/baseline.pt-BR.md`.

## Onde conferir cada resultado

| No artigo | No suplemento |
| --- | --- |
| Tabela 1, piloto | A pasta `experiments/pilot/diagnostico` separa a execução da verificação do custo intrínseco. A contagem dos candidatos explica a diferença entre as duas primeiras linhas. |
| Tabela 2, medianas e IC | `experiments/analysis/saidas` contém os resultados do bootstrap com 20.000 reamostragens por raiz e semente 251211 + k para cada tamanho de lote. Cada réplica inclui uma publicação e as entregas adicionais. |
| Figura 2 e Tabela 3, distribuição | Em `evaluation/model/saidas/validacao.csv`, agrupe por `k` e `blocos_shake`. Os extremos são os de `publicacao_observada`. O arquivo `resumo.json` da mesma pasta traz as contagens esperadas e observadas. |
| Tabela 4, previsões | Consulte `comparacao` em `evaluation/model/saidas/resumo.json`. EAM e EPAM são calculados sobre as 90 previsões de teste de cada cenário. |
| Tabela 5, orçamento | Em `evaluation/sensitivity/resumo.csv`, use `mediana_limiar` para os contratos Solidity e `mediana_limiar_piso7623` ou `mediana_limiar_piso7976` para as duas projeções nativas. O artigo arredonda à unidade, com metades para cima. |
| Seção 6, exemplo de decisão | Filtre `validacao.csv` para k = 1. Compare `c_fixo`, `c_shake` e `c_observado`. Os limites do exemplo são o maior custo observado com H = 17 e o menor com H = 18. |
| Seção 6, contraste entre sais | O campo `contraste_sais` em `resumo.json` contrapõe a média ponderada das faixas à média em H = 16. A conta é condicional e não envolve selecionar novas assinaturas. |

Os dois cenários com tarifa nativa são projeções. A EIP-7623 fornece a regra de referência para o piso. No segundo cenário, substitui-se somente essa regra pela da revisão 5ef38012 da EIP-7976. Os resultados sem piso permanecem nos arquivos para conferência. O ensaio não reproduz todas as regras de uma atualização da rede principal.

## Reexecutar os contratos

~~~sh
python3.12 reproduzir.py evm --saida nova_execucao
~~~

O programa reexecuta em EVM Cancun o piloto, o controle ECDSA, as réplicas Falcon e os verificadores alternativos com os vetores públicos distribuídos. Ele apura os mesmos resultados sobre os novos recibos. Horários e hashes de blocos locais podem mudar entre execuções. O cenário da EIP-8052 usa uma EVM modificada para cobrar a tarifa da proposta. Os recibos com esse preço simulam uma futura regra de execução.

A EVM foi executada em Debian 13 x86-64, Python 3.12.16, Py-EVM 0.12.1b1 e eth-tester 0.13.0b1. O compilador da ponte é Solidity 0.8.25 e parte dos verificadores alternativos requer Solidity 0.8.30. O programa reutiliza um ambiente com as versões esperadas ou cria um ambiente temporário. Em Linux x86-64, pode obter os binários oficiais do solc e verificar seus hashes. Para usar compiladores já instalados, inclusive em outra plataforma, aponte `SOLC` e `SOLC30` para os executáveis correspondentes. A primeira instalação requer acesso aos repositórios de dependências. Use o Python em modo normal, com as asserções habilitadas.
