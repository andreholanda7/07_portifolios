from deltalake import DeltaTable

tabela = DeltaTable("D:/07_portifolio/01_electro_retail_data_management/04_lakehouse/02_silver/vendas/delta_table")

df = tabela.to_pyarrow_table(
    engine="datafusion",
    filters=[("mes_referencia", "=", "2025-10")],
).to_pandas()

print(f"Outubro/2025 | {len(df)} registros | Delta v{tabela.version()}")
print(df)