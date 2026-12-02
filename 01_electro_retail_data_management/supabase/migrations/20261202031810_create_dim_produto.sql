create schema if not exists gold;

revoke all on schema gold from public, anon, authenticated;

create table gold.dim_produto (
    produto_id bigint generated always as identity primary key,
    sku text not null unique,
    nome text not null,
    marca text,
    categoria text,
    ativo boolean not null default true,

    constraint dim_produto_sku_valido
        check (sku <> '' and sku = btrim(sku)),
    constraint dim_produto_nome_valido
        check (btrim(nome) <> '')
);

alter table gold.dim_produto enable row level security;
revoke all on table gold.dim_produto from public, anon, authenticated;

comment on table gold.dim_produto is
    'Dimensão de produtos da camada Gold. Uma linha por SKU canônico, com atributos atuais do catálogo (SCD tipo 1).';
comment on column gold.dim_produto.produto_id is
    'Chave substituta para as futuras tabelas fato de vendas e estoque.';
comment on column gold.dim_produto.sku is
    'Código canônico de negócio. A Silver deve resolver a correspondência entre códigos de origem.';
comment on column gold.dim_produto.ativo is
    'Indica se o produto está ativo no catálogo. Produtos inativos podem continuar referenciados pelo histórico.';
