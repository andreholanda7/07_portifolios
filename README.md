# 07_portifolios — Portfólio de Dados

Este repositório reúne cases de arquitetura, engenharia e análise de dados. Cada projeto parte de um problema de negócio e apresenta as decisões técnicas, a implementação e as evidências de validação. O objetivo é demonstrar como uma solução de dados pode ser construída, operada e auditada, da origem ao consumo analítico.

## Catálogo de projetos

| Projeto | Problema de negócio | Principais competências | Situação |
|---|---|---|---|
| [Electro Retail Data Management](./01_electro_retail_data_management/README.md) | Consolidar vendas de loja física e e-commerce no nível do item, com rastreabilidade até a origem. | Arquitetura medalhão, Python, Delta Lake, SQL, modelagem dimensional e qualidade de dados. | Em desenvolvimento. Fluxo Bronze → Silver exercitado e carga Gold validada para um recorte mensal em modo de teste. |

## Electro Retail Data Management

O case simula uma varejista de eletroeletrônicos. A operação registra as vendas no sistema de origem e o pipeline analítico processa os lotes separadamente. O desenho prevê uma atualização após o fechamento diário para atender ao acompanhamento gerencial. O **Delta Lake** preserva o histórico e sustenta as transformações na Bronze e na Silver. O **PostgreSQL no Supabase** serve o modelo relacional da Gold e concentra as regras de integridade do modelo analítico.

| Etapa | Implementação |
|---|---|
| Recebimento | Entrada de lotes em `03_input_files/`, com uma base sintética de vendas por item. |
| Bronze | Ingestão em Delta Lake com versão, hash SHA-256, identificação da execução e métricas de linhas, colunas e tamanho do arquivo. |
| Silver | Padronização de tipos e campos, validação, deduplicação pela chave do item e particionamento por mês de referência. |
| Gold | Dimensões de produto, canal, cliente e funcionário e fato no nível do item de venda. A carga valida as referências e publica as alterações em uma transação. |

**Evidência de validação.** O teste de outubro de 2025 leu **1.372 itens da Silver** e encontrou **zero referências dimensionais ausentes** após a carga dos cadastros de demonstração. A execução ocorreu em modo de validação, sem gravar na fato.

## Competências e ganhos corporativos

| Competência | Conceitos e ferramentas | Ganho operacional esperado |
|---|---|---|
| Arquitetura de dados | Arquitetura medalhão, processamento em lote e separação entre operação e análise. | Desacoplar o fechamento analítico do registro de cada venda e delimitar a responsabilidade de cada camada. |
| Engenharia de dados | Python, Delta Lake, PyArrow, partições mensais, tabela temporária de carga e *upsert* no PostgreSQL. | Reprocessar períodos específicos e evitar duplicação de itens ao repetir uma carga. |
| Modelagem dimensional | SQL, grão por item, fatos, dimensões, chaves naturais e substitutas. | Dar consistência às análises por produto, canal, cliente e funcionário. |
| Qualidade e governança | Validação de esquema, deduplicação, integridade referencial e rastreabilidade até o arquivo de origem. | Localizar divergências e bloquear a publicação de itens com referências inválidas. |
| Operação e manutenção | Git, migrations, PowerShell, configuração local por `.env` e logs por etapa. | Reproduzir alterações de schema, manter credenciais fora do versionamento e diagnosticar falhas de carga. |
| Análise de dados | Pandas e SQL para exploração e comparação de contagens, chaves e valores. | Investigar diferenças entre camadas antes de distribuir indicadores ao negócio. |

## Como explorar o repositório

1. Abra o [README do Electro Retail](./01_electro_retail_data_management/README.md) para consultar a arquitetura, as decisões técnicas e as instruções de execução.
2. Na pasta do case, consulte `00_codes/` para revisar o pipeline e `02_database/supabase/migrations/` para inspecionar o modelo relacional versionado.
3. Acompanhe os logs de uma execução e compare as contagens esperadas em cada etapa, do arquivo recebido até a validação da Gold.

## Evolução do case

O próximo marco é publicar e reconciliar um recorte da Gold com a Silver, comparando itens, vendas distintas e valores com o mesmo período e critério de status. O consumo no **Power BI**, as análises de **estoque** e a **previsão de demanda** estão planejados.

## Autor

[André Holanda — GitHub](https://github.com/andreholanda7)
