create table gold.dim_canal (
    canal_id bigint generated always as identity primary key,
    codigo text not null unique,
    nome text not null,

    constraint dim_canal_codigo_valido
        check (codigo ~ '^[a-z][a-z0-9]*(_[a-z0-9]+)*$'),
    constraint dim_canal_nome_valido
        check (btrim(nome) <> '')
);

alter table gold.dim_canal enable row level security;
revoke all on table gold.dim_canal from public, anon, authenticated;

comment on table gold.dim_canal is
    'Dimensão da camada Gold com uma linha por canal comercial de venda.';
comment on column gold.dim_canal.canal_id is
    'Chave substituta para a futura fato de vendas.';
comment on column gold.dim_canal.codigo is
    'Código estável usado pelo pipeline para mapear o canal de venda, independentemente do sistema de origem.';

insert into gold.dim_canal (codigo, nome)
values
    ('loja_fisica', 'Loja física'),
    ('ecommerce_proprio', 'E-commerce próprio');
