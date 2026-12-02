create table gold.dim_clientes (
    cliente_id bigint generated always as identity primary key,
    codigo_cliente text not null unique,
    nome_completo text not null,
    documento_tipo text,
    documento_emissor text,
    documento_numero text,
    data_nascimento date,
    genero text,
    email text,
    telefone text,
    endereco_residencial text,
    cidade_residencial text,
    uf_residencial text,
    cep_residencial text,
    endereco_comercial text,
    cidade_comercial text,
    uf_comercial text,
    cep_comercial text,
    aceita_marketing boolean not null default false,

    constraint dim_clientes_identificacao_valida
        check (codigo_cliente <> '' and codigo_cliente = btrim(codigo_cliente)
            and btrim(nome_completo) <> ''),
    constraint dim_clientes_documento_completo
        check (
            num_nonnulls(documento_tipo, documento_emissor, documento_numero) = 0
            or (
                num_nonnulls(documento_tipo, documento_emissor, documento_numero) = 3
                and documento_tipo ~ '^[a-z][a-z0-9_]*$'
                and documento_emissor ~ '^[A-Z0-9_-]+$'
                and documento_numero ~ '^[A-Z0-9]+$'
            )
        ),
    constraint dim_clientes_documento_unico
        unique (documento_tipo, documento_emissor, documento_numero),
    constraint dim_clientes_ceps_validos
        check ((cep_residencial is null or cep_residencial ~ '^[0-9]{8}$')
            and (cep_comercial is null or cep_comercial ~ '^[0-9]{8}$')),
    constraint dim_clientes_ufs_validas
        check (uf_residencial ~ '^[A-Z]{2}$' and uf_comercial ~ '^[A-Z]{2}$')
);

alter table gold.dim_clientes enable row level security;
revoke all on table gold.dim_clientes from public, anon, authenticated;

comment on table gold.dim_clientes is
    'Cadastro consolidado com uma linha por cliente identificado, mantendo os atributos atuais (SCD tipo 1). Contém dados pessoais e tem acesso restrito.';
comment on column gold.dim_clientes.cliente_id is
    'Chave substituta para relacionamento com as tabelas fato.';
comment on column gold.dim_clientes.codigo_cliente is
    'Código canônico atribuído na consolidação da Silver. A identificação interna independe do documento oficial.';
comment on column gold.dim_clientes.documento_emissor is
    'Código canônico da autoridade ou jurisdição emissora, padronizado na Silver.';
comment on column gold.dim_clientes.documento_numero is
    'Identificador normalizado na Silver, sem pontuação e com zeros à esquerda preservados.';
comment on column gold.dim_clientes.aceita_marketing is
    'Preferência atual registrada na origem. O padrão false impede que a ausência de opção seja tratada como aceite.';
