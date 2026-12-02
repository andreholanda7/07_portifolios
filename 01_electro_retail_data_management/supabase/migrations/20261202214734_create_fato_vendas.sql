create table gold.fato_vendas (
    venda_item_id bigint generated always as identity primary key,
    sistema_origem text not null,
    escopo_origem text not null,
    codigo_venda text not null,
    id_item_origem text not null,
    produto_id bigint not null references gold.dim_produto (produto_id),
    canal_id bigint not null references gold.dim_canal (canal_id),
    cliente_id bigint references gold.dim_clientes (cliente_id),
    funcionario_id bigint references gold.dim_funcionarios (funcionario_id),
    vendido_em timestamptz not null,
    data_comercial date not null,
    quantidade integer not null,
    preco_unitario numeric(18, 4) not null,
    valor_bruto numeric(18, 2) not null,
    valor_desconto numeric(18, 2) not null,
    valor_liquido numeric(18, 2) generated always as (valor_bruto - valor_desconto) stored,
    status text not null,
    atualizado_em_origem timestamptz not null,

    constraint fato_vendas_item_origem_unico
        unique (sistema_origem, escopo_origem, codigo_venda, id_item_origem),
    constraint fato_vendas_chave_origem_valida
        check (btrim(sistema_origem) <> '' and btrim(escopo_origem) <> ''
            and btrim(codigo_venda) <> '' and btrim(id_item_origem) <> ''),
    constraint fato_vendas_quantidade_positiva check (quantidade > 0),
    constraint fato_vendas_valores_validos
        check (preco_unitario >= 0 and preco_unitario <> 'NaN'::numeric
            and valor_bruto >= 0 and valor_bruto <> 'NaN'::numeric
            and valor_desconto between 0 and valor_bruto),
    constraint fato_vendas_status_valido
        check (status ~ '^[a-z][a-z0-9]*(_[a-z0-9]+)*$')
);

create index fato_vendas_data_canal_idx on gold.fato_vendas (data_comercial, canal_id);

alter table gold.fato_vendas enable row level security;
revoke all on table gold.fato_vendas from public, anon, authenticated;

comment on table gold.fato_vendas is
    'Último estado de cada item de venda. A chave natural composta é o alvo do upsert incremental.';
comment on column gold.fato_vendas.escopo_origem is
    'Identificador estável da loja ou conta quando necessário para dar unicidade ao pedido. Use um valor fixo por sistema quando os códigos forem globais.';
comment on column gold.fato_vendas.data_comercial is
    'Data comercial definida pela Silver conforme o fuso e o fechamento da operação. Relaciona-se ao calendário do Power BI.';
comment on column gold.fato_vendas.valor_bruto is
    'Total bruto do item reconciliado com a origem, preservando o arredondamento praticado na venda.';
comment on column gold.fato_vendas.valor_liquido is
    'Total após desconto comercial, antes de estornos ou devoluções. O indicador de receita realizada deve aplicar as regras de status e estorno.';
comment on column gold.fato_vendas.atualizado_em_origem is
    'Marca de atualização da origem usada pela carga para impedir que versões antigas sobrescrevam itens mais recentes.';
