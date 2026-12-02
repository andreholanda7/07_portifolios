# Electro Retail Data Management

**Status: em desenvolvimento.** Este projeto de portfólio apresenta uma arquitetura analítica para uma varejista fictícia de eletroeletrônicos com loja física e comércio eletrônico. O objetivo é consolidar as vendas por item e canal, rastrear divergências até a origem e criar a base para análise de estoque e previsão de demanda.

O case faz parte do repositório de portfólio `07_portifolios`. Seu escopo está na pasta `01_electro_retail_data_management`.

| Entrega | Situação atual |
|---|---|
| Repositório e estrutura do case | Organizados no portfólio |
| Supabase e modelo Gold | Projeto vinculado e tabelas dimensionais e fato criadas conforme o andamento registrado |
| Ingestão e auditoria Bronze | Validadas em laboratório |
| Export por item, Silver e carga incremental Gold | Em desenvolvimento |
| Power BI, estoque e previsão | Planejados |

## 1. Estrutura do projeto

| Caminho relativo ao case | Finalidade |
|---|---|
| `00_codes/` | Scripts Python de ingestão, auditoria e, conforme a implementação avança, transformação e carga. |
| `02_database/supabase/migrations/` | Alterações versionadas do schema PostgreSQL. |
| `03_input_files/` | Recebimento de arquivos e lotes brutos da origem. É o nome atual da pasta anteriormente chamada `01_landing`. |
| `04_lakehouse/` | Área destinada às camadas Bronze e Silver. |
| `05_warehouse/` | Área reservada aos artefatos de publicação analítica. As tabelas Gold ficam no PostgreSQL do Supabase. |

Os scripts Bronze de referência foram testados com a estrutura anterior. A adaptação dos caminhos e do contrato de entrada para esta estrutura faz parte do próximo incremento.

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

A rotina definida salva o lote bruto e seu manifesto em `03_input_files/` antes de avançar o marcador de extração. A captura incremental considera pedidos criados ou alterados. Uma janela de sobreposição ajuda a recuperar registros atrasados e exige deduplicação na Silver.

A ingestão Bronze `v0103` foi validada em laboratório. Ela lê o arquivo, confere o layout, calcula SHA-256 e escreve em Delta com identificadores de execução, ingestão, arquivo e linha de origem. O hash ajuda a reconhecer arquivos idênticos. A chave de negócio na Silver trata o mesmo item recebido em arquivos diferentes.

Cada commit da versão `v0103` registra **linhas importadas, colunas de origem e tamanho em bytes**. O auditor recupera essas métricas do histórico Delta, mesmo sem consultar a cópia arquivada do CSV. Em teste com dois arquivos, as três métricas continuaram disponíveis após retirar o archive do ambiente de teste.

O manifesto acompanha estados de escrita e arquivamento, e a execução usa um bloqueio local por conjunto de dados. Se uma gravação for interrompida com estado pendente, o operador deve confrontar o manifesto com o histórico Delta antes de tentar um novo append. A recuperação por versão foi explorada no laboratório. Um restore da Bronze altera a tabela Delta inteira e precisa ser coordenado com o manifesto e as cargas que já consumiram aquele lote.

A validação anterior da Bronze `v0102` encontrou **14.000 registros**, um hash, uma execução e zero referências de linha repetidas. Isso comprova a rastreabilidade dessa carga de laboratório. A carga da Gold exige validar o grão comercial.

### Etapa 3 — Contrato da origem e Silver

**Próxima etapa.** O layout usado no laboratório tem `cod_cli`, `cod_venda`, `data_venda` e `valor_venda`. Para alimentar a fato, precisamos de um export ou API que traga o detalhe dos itens, incluindo ID estável, SKU, quantidade, preço unitário, desconto quando houver, status e marca de atualização. O contrato também deve identificar a loja ou conta quando a numeração de vendas for local e esclarecer como alterações, cancelamentos e devoluções chegam na origem.

A Silver deverá padronizar tipos, códigos, status e datas, resolver as chaves das dimensões e registrar rejeições com referência ao lote. O horário da venda será representado como `timestamptz`, com integração em UTC, e a data comercial será calculada a partir das regras de horário e fechamento da operação.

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

A carga será feita depois da preparação das dimensões. Os itens entrarão em uma tabela temporária e serão publicados por **upsert em lote** no PostgreSQL. A chave única impede duplicação e a última atualização na origem orienta a aceitação de versões mais recentes. O marcador de publicação só avança após o commit. Em caso de falha, o lote salvo poderá ser reprocessado.

Critérios de aceite da primeira carga ponta a ponta:

1. Um pedido de dois itens gera duas linhas com o mesmo código de venda e chaves de item distintas.
2. Reexecutar o mesmo lote mantém a contagem e os valores.
3. Uma alteração mais recente atualiza o item existente, e uma versão anterior recebida depois preserva o estado mais novo.
4. Registros inválidos ficam rastreáveis pelo lote, e os totais são reconciliados por data comercial, canal e status.
5. O relatório mostra o horário da última carga concluída.

### Etapa 6 — Consumo e evolução

O Power BI vai consumir as tabelas Gold necessárias para analisar vendas por canal, período e produto. As migrations restringem os papéis `anon` e `authenticated` e habilitam RLS. O desenho mantém dados cadastrais em tabelas de acesso restrito. Um papel de leitura dedicado pode receber `USAGE` no schema, `SELECT` nas tabelas autorizadas e as políticas de leitura cabíveis. As permissões do BI ainda precisam ser configuradas e testadas. Dados de demonstração publicados no portfólio devem ser sintéticos.

A fato de estoque, a publicação do dashboard e a previsão de unidades vendidas por SKU permanecem planejadas. Para a previsão, o desenho prevê um horizonte inicial de sete dias, um baseline sazonal e validação temporal. Estoque insuficiente pode limitar as vendas observadas, por isso a interpretação como demanda dependerá do histórico disponível.

## Próximo marco

Validar um lote de origem com um pedido de dois itens e uma alteração posterior. Com esse exemplo, fechar o mapeamento da Silver, adaptar a Bronze para `03_input_files/` e executar a primeira carga de teste até `gold.fato_vendas`.
