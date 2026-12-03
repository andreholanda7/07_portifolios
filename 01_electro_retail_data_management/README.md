# Electro Retail Data Management

**Status: primeira carga publicada na Gold.** Este projeto de portfólio apresenta uma arquitetura analítica para uma varejista fictícia de eletroeletrônicos com loja física e comércio eletrônico. O objetivo é consolidar as vendas por item e canal, rastrear divergências até a origem e criar a base para análise de estoque e previsão de demanda.

O case faz parte do repositório de portfólio `07_portifolios`. Seu escopo está na pasta `01_electro_retail_data_management`.

| Entrega | Situação atual |
|---|---|
| Repositório e estrutura do case | Organizados no portfólio |
| Supabase e modelo Gold | Dimensões carregadas com cadastros de demonstração e primeira carga publicada em `gold.fato_vendas` |
| Ingestão e auditoria Bronze | Validadas em laboratório |
| Base por item e transformação Silver | Base sintética processada e recorte mensal validado antes da carga Gold |
| Reconciliação pós-publicação e agendamento diário | Próximos passos |
| Power BI, estoque e previsão | Planejados |

## 1. Estrutura do projeto

| Caminho relativo ao case | Finalidade |
|---|---|
| `00_codes/` | Scripts de ingestão, auditoria, transformação Silver e publicação Gold. |
| `02_database/supabase/migrations/` | Alterações versionadas do schema PostgreSQL. |
| `03_input_files/` | Recebimento de arquivos e lotes brutos da origem. É o nome atual da pasta anteriormente chamada `01_landing`. |
| `04_lakehouse/` | Área destinada às camadas Bronze e Silver. |
| `05_warehouse/` | Área reservada aos artefatos de publicação analítica. As tabelas Gold ficam no PostgreSQL do Supabase. |

O pipeline usa `03_input_files/` como entrada, `04_lakehouse/` para as tabelas Delta e o PostgreSQL no Supabase como destino da Gold.

## 2. Arquitetura e frequência de atualização

O sistema de vendas registra pedidos e itens no momento da transação. Uma rotina analítica separada foi desenhada para rodar **diariamente após o fechamento**, no fuso `America/Fortaleza`. O Power BI acompanhará o último fechamento processado. O horário exato de execução e o agendamento ainda serão definidos.

```mermaid
flowchart TD
    A["Sistema de vendas"] --> B["Entrada de lotes"]
    B --> C["Bronze Delta"]
    C --> D["Silver Delta"]
    D --> E["Gold PostgreSQL"]
    E --> F["Power BI"]
```

| Cenário | Ganho | Custo e aplicação |
|---|---|---|
| Escrita na Gold a cada venda | Menor latência para análise | Acopla a operação à disponibilidade e às regras do ambiente analítico. Só se justifica com uma necessidade intradiária explícita e um desenho de entrega adequado. |
| **Carga incremental diária** | Isola a operação, agrupa gravações e facilita reconciliação por fechamento | Há defasagem até a próxima carga. Cada execução pode inserir e atualizar milhares de itens em uma transação. É a escolha do MVP. |
| Cargas incrementais intradiárias | Reduz a defasagem reaproveitando o fluxo | Exige monitoramento mais frequente e capacidade para processar correções em janelas menores. É uma evolução possível. |
| Recarga completa | Simplifica o primeiro protótipo com pouco volume | Relê todo o histórico a cada execução. Útil para reconstruções controladas, com custo crescente conforme o volume aumenta. |

**Delta Lake na Bronze e Silver** preserva lotes e versões para auditoria e reprocessamento. **Supabase/PostgreSQL na Gold** concentra o modelo relacional consumido pelo BI, com chaves, validações e acesso controlado. O MVP usa o PostgreSQL como camada de serviço analítica, sem provisionar um motor de warehouse separado. Essa decisão pode ser revista se o volume ou a concorrência de consultas justificar outro motor.

## 3. Desenvolvimento etapa por etapa

### Etapa 1 — Fundação do portfólio e banco

O portfólio foi organizado como um único repositório, com README principal e documentação por case. O projeto `electro_retail` foi criado no Supabase, vinculado ao ambiente local e consultado pela CLI. As mudanças de schema são versionadas por migration para preservar a ordem, facilitar revisão e manter o histórico reproduzível.

Para verificar migrations a partir da pasta `02_database/`, que contém `supabase/`, com a CLI instalada e vinculada ao projeto:

```powershell
npx --no-install supabase migration list --remote
npx --no-install supabase db push --remote --dry-run
```

A prévia permite revisar o projeto de destino e as migrations pendentes. O Docker atende o cenário de banco local isolado, caso ele seja adotado para testes. O fluxo atual de migrations mira o Supabase hospedado.

### Etapa 2 — Recebimento e Bronze

A ingestão começa com os lotes recebidos em `03_input_files/`. Para uma futura integração com o sistema de vendas, o desenho prevê captura de pedidos criados ou alterados e uma janela de sobreposição para receber atualizações atrasadas.

A ingestão Bronze `v0103` foi validada em laboratório. Ela lê o arquivo, confere o layout, calcula SHA-256 e escreve em Delta com identificadores de execução, ingestão, arquivo e linha de origem. O hash ajuda a reconhecer arquivos idênticos. A chave de negócio na Silver trata o mesmo item recebido em arquivos diferentes.

Cada commit da versão `v0103` registra **linhas importadas, colunas de origem e tamanho em bytes**. O auditor recupera essas métricas do histórico Delta, mesmo sem consultar a cópia arquivada do CSV. Em teste com dois arquivos, as três métricas continuaram disponíveis após retirar o archive do ambiente de teste.

O manifesto acompanha estados de escrita e arquivamento, e a execução usa um bloqueio local por conjunto de dados. Se uma gravação for interrompida com estado pendente, o operador deve confrontar o manifesto com o histórico Delta antes de tentar um novo append. A recuperação por versão foi explorada no laboratório. Um restore da Bronze altera a tabela Delta inteira e precisa ser coordenado com o manifesto e as cargas que já consumiram aquele lote.

A validação anterior da Bronze `v0102` encontrou **14.000 registros**, um hash, uma execução e zero referências de linha repetidas. Isso comprova a rastreabilidade dessa carga de laboratório. A carga da Gold exige validar o grão comercial.

### Etapa 3 — Contrato da origem e Silver

O case usa o arquivo sintético `vendas_itens_20240101_20261031.csv`. O contrato por item inclui identificadores da origem, código de venda, ID do item, SKU, canal, data comercial, quantidade, preço, desconto, status e marca de atualização. O escopo de origem distingue vendas cujos códigos só são únicos por loja ou conta.

A transformação Silver padroniza tipos, códigos, status e datas, valida os itens e deduplica pela chave de negócio. O resultado é gravado em Delta Lake, particionado por `mes_referencia`. O horário da venda é tratado em UTC e a data comercial sustenta o recorte analítico. A resolução das chaves substitutas do PostgreSQL ocorre na carga Gold.

Shopify e Bling foram avaliados como fontes operacionais de pedidos, catálogo e estoque. Para uma demonstração gratuita, também foram avaliadas DummyJSON para catálogo sintético e PTAX para referência cambial. Os coletores e a escolha final das fontes auxiliares seguem pendentes.

### Etapa 4 — Publicação na Gold

O modelo Gold foi estruturado em migrations. O prefixo de versão aplicado pode ser conferido no histórico do projeto Supabase.

| Tabela | Grão e papel |
|---|---|
| `gold.dim_produto` | Um SKU canônico. Padroniza o catálogo e fornece a chave usada nos fatos. |
| `gold.dim_canal` | Um canal comercial. A migration inclui `loja_fisica` e `ecommerce_proprio`. |
| `gold.dim_funcionarios` | Um funcionário por matrícula. Guarda setor, cargo, datas de vínculo e gestor direto opcional. |
| `gold.dim_clientes` | Um cliente identificado por código canônico. Consolida documento opcional, perfil, contato, endereços e preferência de marketing. |
| `gold.fato_vendas` | Um item por venda e escopo de origem. Guarda o estado mais recente do item. |

A chave natural da fato combina `sistema_origem`, `escopo_origem`, `codigo_venda` e `id_item_origem`. O escopo representa a loja ou conta quando necessário. Uma venda com dois itens gera duas linhas. Produto e canal são obrigatórios. Cliente e funcionário admitem valores nulos quando a transação não os identifica.

O preço e o desconto correspondem ao que foi praticado na venda. O valor bruto preserva o total da origem para reconciliação, e o banco calcula `valor_liquido = valor_bruto - valor_desconto`. Esse valor é anterior a estornos e devoluções. A regra de receita realizada depende do contrato de status e dos eventos de devolução, especialmente os parciais.

O índice por data comercial e canal atende o recorte inicial do BI. O calendário será gerado no Power Query como `dCalendario`, relacionado pela data comercial. A migration exploratória de `gold.dim_data` não foi aplicada. Um calendário central no banco faria sentido se outros consumidores precisassem compartilhar regras fiscais ou operacionais.

### Etapa 5 — Carga incremental, controle e validação

A publicação foi executada após a carga das dimensões. O seed de demonstração usa os códigos da base sintética para popular produtos, clientes e funcionários. Os canais são cadastrados pela migration da dimensão. Na validação prévia de outubro de 2025, a rotina leu **1.372 itens** e encontrou **zero referências dimensionais ausentes**. A primeira carga em `gold.fato_vendas` foi concluída. A contagem de 1.372 refere-se ao teste de validação da partição.

O carregador lê um snapshot da Silver, copia os itens para uma tabela temporária e verifica as dimensões. Em modo incremental, o *upsert* insere itens novos e atualiza itens existentes quando a versão de origem é mais recente. O modo `reconstruir` lê a base Silver inteira e também reaplica correções com o mesmo timestamp de origem, quando o conteúdo mudou. Os itens ausentes do snapshot permanecem na fato.

A configuração de conexão usa `GOLD_DATABASE_URL` no `.env` da raiz do case, excluído do Git. A rotina aceita `--modo incremental --mes AAAA-MM` para restringir o recorte. A execução padrão valida o lote e a opção `--aplicar` publica os dados. O terminal mostra identificador da execução, versão da Silver, status por etapa, referências ausentes e contagem publicada.

Os testes de aceite pós-publicação incluem repetir o lote para conferir a idempotência, validar a precedência de versões recentes e reconciliar os indicadores por data comercial, canal e status.

### Etapa 6 — Consumo e evolução

O Power BI vai consumir as tabelas Gold necessárias para analisar vendas por canal, período e produto. As migrations restringem os papéis `anon` e `authenticated` e habilitam RLS. O desenho mantém dados cadastrais em tabelas de acesso restrito. Um papel de leitura dedicado pode receber `USAGE` no schema, `SELECT` nas tabelas autorizadas e as políticas de leitura cabíveis. As permissões do BI ainda precisam ser configuradas e testadas. Dados de demonstração publicados no portfólio devem ser sintéticos.

A fato de estoque, a publicação do dashboard e a previsão de unidades vendidas por SKU permanecem planejadas. Para a previsão, o desenho prevê um horizonte inicial de sete dias, um baseline sazonal e validação temporal. Estoque insuficiente pode limitar as vendas observadas, por isso a interpretação como demanda dependerá do histórico disponível.

## Próximo marco

Reconciliar a Silver com a Gold no mesmo recorte de data comercial e status. Comparar linhas de item, vendas distintas pela chave de transação e valores bruto, desconto e líquido. Depois da conferência, preparar a conexão do Power BI e definir o agendamento da carga diária.
