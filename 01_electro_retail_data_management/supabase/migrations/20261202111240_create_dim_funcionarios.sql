create table gold.dim_funcionarios (
    funcionario_id bigint generated always as identity primary key,
    matricula text not null unique,
    nome_completo text not null,
    setor text not null,
    cargo text not null,
    email_corporativo text,
    gestor_id bigint references gold.dim_funcionarios (funcionario_id),
    data_admissao date not null,
    data_desligamento date,
    ativo boolean generated always as (data_desligamento is null) stored,

    constraint dim_funcionarios_matricula_valida
        check (matricula <> '' and matricula = btrim(matricula)),
    constraint dim_funcionarios_atributos_validos
        check (btrim(nome_completo) <> '' and btrim(setor) <> '' and btrim(cargo) <> ''),
    constraint dim_funcionarios_email_valido
        check (email_corporativo is null or btrim(email_corporativo) <> ''),
    constraint dim_funcionarios_datas_validas
        check (data_desligamento is null or data_desligamento >= data_admissao),
    constraint dim_funcionarios_gestor_distinto
        check (gestor_id is null or gestor_id <> funcionario_id)
);

create index dim_funcionarios_gestor_idx on gold.dim_funcionarios (gestor_id);

alter table gold.dim_funcionarios enable row level security;
revoke all on table gold.dim_funcionarios from public, anon, authenticated;

comment on table gold.dim_funcionarios is
    'Dimensão Gold com uma linha por matrícula e atributos atuais (SCD tipo 1). Funcionários desligados permanecem disponíveis para o histórico analítico.';
comment on column gold.dim_funcionarios.matricula is
    'Chave de negócio do cadastro consolidado. Texto para preservar zeros à esquerda.';
comment on column gold.dim_funcionarios.setor is
    'Setor padronizado pela Silver, por exemplo Operação, RH, Jurídico, Administrativo, Financeiro, TI ou Diretoria.';
comment on column gold.dim_funcionarios.gestor_id is
    'Gestor direto atual. Nulo quando não houver gestor ou o vínculo ainda estiver pendente. A Silver deve rejeitar ciclos na cadeia de gestores.';
comment on column gold.dim_funcionarios.data_desligamento is
    'Data de desligamento efetivado. Preencher somente após a efetivação.';
comment on column gold.dim_funcionarios.ativo is
    'Verdadeiro enquanto não houver desligamento efetivado registrado.';
