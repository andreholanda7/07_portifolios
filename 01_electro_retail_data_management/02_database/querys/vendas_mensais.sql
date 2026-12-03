-- Uma linha por mês comercial. Preserve os nomes das três colunas para o HTML.
select
    to_char(data_comercial, 'YYYY-MM') as mes,
    count(distinct (sistema_origem, escopo_origem, codigo_venda)) as quantidade_vendas,
    sum(valor_liquido) as valor_liquido
from gold.fato_vendas
where status = 'concluida'
group by 1
order by 1;
