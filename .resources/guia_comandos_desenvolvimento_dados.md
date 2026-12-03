# Guia de Comandos — Desenvolvimento, Engenharia de Dados e GitHub Codespaces

**Referência rápida | Bash · PowerShell · Python · pip · Git · Supabase · Docker · PostgreSQL · Delta Lake · Streamlit**

Este guia reúne os comandos discutidos nos projetos **03_multi_energisa** (Codespaces / Lakehouse) e **04_tickets_sales** (marketplace / Supabase). Os exemplos devem ser adaptados ao caminho e ao nome real de cada projeto.

> **Convenções:** `$` indica exemplos Bash (Linux/Codespaces); `PS>` indica PowerShell (Windows). **Não digite** o indicador de prompt. Os comandos de Git funcionam em ambos. Substitua `PID`, `NOME`, `PROJECT_REF` e caminhos ilustrativos. Execute comandos destrutivos somente após conferir o diretório e os arquivos envolvidos.

## 1. Bash — navegação, arquivos e pastas (Codespaces/Linux)

| Ação | Comando Bash |
|---|---|
| Caminho atual | `pwd` |
| Listar arquivos e pastas | `ls` |
| Listagem detalhada e ocultos | `ls -la` |
| Entrar em uma pasta | `cd data/01_landing` |
| Voltar um nível | `cd ..` |
| Voltar dois níveis | `cd ../..` |
| Voltar ao diretório anterior | `cd -` |
| Ir para a pasta pessoal | `cd ~` |
| Ir para a raiz do sistema | `cd /` |
| Ir para a raiz do projeto de dados | `cd /workspaces/03_multi_energisa` |
| Criar pasta | `mkdir data` |
| Criar várias pastas, inclusive pais | `mkdir -p data/02_lakehouse/01_bronze` |
| Criar arquivo vazio | `touch data/00_codes/main.py` |
| Copiar arquivo | `cp origem.csv destino.csv` |
| Copiar pasta e conteúdo | `cp -r origem/ destino/` |
| Mover arquivo | `mv arquivo.csv data/01_landing/` |
| Renomear arquivo | `mv antigo.py novo.py` |
| Renomear pasta | `mv pasta_antiga pasta_nova` |
| Apagar arquivo | `rm arquivo.tmp` |
| Apagar pasta vazia | `rmdir pasta_vazia` |
| Apagar pasta e conteúdo (**cuidado**) | `rm -r pasta/` |
| Ler arquivo no terminal | `cat README.md` |
| Ver início de arquivo | `head -n 10 arquivo.csv` |
| Ver fim de arquivo | `tail -n 10 arquivo.log` |
| Acompanhar log em tempo real | `tail -f arquivo.log` |
| Procurar arquivos por nome | `find . -name '*.csv'` |
| Procurar arquivos ignorando `.venv` | `find . -name 'requirements*.txt' -not -path './.venv/*'` |
| Pesquisar texto em arquivos | `grep -R -n 'palavra' data/00_codes` |
| Mostrar tamanho de um arquivo | `ls -lh arquivo.csv` |
| Mostrar tamanho de uma pasta | `du -sh data/02_lakehouse` |
| Ver espaço em disco | `df -h` |
| Abrir arquivo no VS Code | `code data/00_codes/main.py` |
| Limpar terminal | `clear` ou **Ctrl+L** |
| Histórico de comandos | `history` |
| Sair do shell | `exit` |

**Atenção:** `rm` exclui arquivos sem passar pela lixeira do VS Code. Antes de apagar uma pasta, confira o caminho com `pwd` e `ls -la`.

## 2. PowerShell — navegação, arquivos e pastas (Windows)

| Ação | Comando PowerShell |
|---|---|
| Caminho atual | `Get-Location` ou `pwd` |
| Listar arquivos e pastas | `Get-ChildItem` ou `ls` |
| Listar também arquivos ocultos | `Get-ChildItem -Force` |
| Entrar em uma pasta | `cd .\database` |
| Voltar um nível | `cd ..` |
| Voltar dois níveis | `cd ..\..` |
| Ir para a pasta pessoal | `cd ~` |
| Ir para a raiz da unidade | `cd \` |
| Ir para o projeto de marketplace | `cd 'D:\01_2a_digital_business\04_tickets_sales'` |
| Criar diretório | `New-Item -ItemType Directory -Path '.\data' -Force` |
| Criar arquivo | `New-Item -ItemType File -Path '.\main.py'` |
| Copiar arquivo | `Copy-Item '.\origem.csv' '.\destino.csv'` |
| Copiar diretório | `Copy-Item '.\origem' '.\destino' -Recurse` |
| Mover arquivo | `Move-Item '.\arquivo.csv' '.\data\'` |
| Renomear arquivo | `Rename-Item '.\antigo.py' 'novo.py'` |
| Renomear pasta | `Rename-Item '.\pasta_antiga' 'pasta_nova'` |
| Apagar arquivo | `Remove-Item '.\arquivo.tmp'` |
| Apagar pasta e conteúdo (**cuidado**) | `Remove-Item '.\pasta' -Recurse` |
| Ler arquivo | `Get-Content '.\README.md'` |
| Primeiras linhas | `Get-Content '.\arquivo.csv' -TotalCount 10` |
| Últimas linhas | `Get-Content '.\arquivo.log' -Tail 10` |
| Acompanhar log | `Get-Content '.\arquivo.log' -Wait -Tail 10` |
| Procurar arquivos | `Get-ChildItem -Recurse -Filter '*.csv'` |
| Procurar texto | `Select-String -Path '.\data\00_codes\*.py' -Pattern 'palavra'` |
| Abrir arquivo no VS Code | `code -r '.\backend\core\event_serializers.py'` |
| Limpar terminal | `cls` ou `Clear-Host` |
| Histórico da sessão | `Get-History` |
| Sair | `exit` |

### Equivalências rápidas

| Operação | Bash | PowerShell |
|---|---|---|
| Limpar tela | `clear` | `cls` |
| Mostrar caminho | `pwd` | `pwd` |
| Listar ocultos | `ls -la` | `Get-ChildItem -Force` |
| Criar pastas aninhadas | `mkdir -p a/b` | `New-Item -ItemType Directory -Force -Path 'a/b'` |
| Criar arquivo | `touch arquivo.txt` | `New-Item arquivo.txt -ItemType File` |
| Renomear | `mv a.txt b.txt` | `Rename-Item a.txt b.txt` |
| Apagar arquivo | `rm a.txt` | `Remove-Item a.txt` |
| Ler arquivo | `cat a.txt` | `Get-Content a.txt` |

**Nota:** PowerShell no Codespaces (se instalado) continua rodando em Linux; caminhos `D:\...` e executáveis exclusivos de Windows não passam a funcionar automaticamente.

## 3. Processos, programas e portas

| Ação | Bash (Linux/Codespaces) | PowerShell (Windows) |
|---|---|---|
| Listar processos | `ps aux` | `Get-Process` |
| Monitorar processos | `top` | `Get-Process` (snapshot) |
| Encontrar processo Python | `pgrep -af python` | `Get-Process python*` |
| Verificar PID | `ps -p 1234` | `Get-Process -Id 1234` |
| Executar programa | `python app.py` | `python app.py` |
| Executar em segundo plano | `python app.py &` | `Start-Process python -ArgumentList 'app.py'` |
| Listar jobs da sessão | `jobs -l` | `Get-Job` |
| Solicitar encerramento pelo PID | `kill 1234` | `Stop-Process -Id 1234` |
| Forçar encerramento (**último recurso**) | `kill -9 1234` | `Stop-Process -Id 1234 -Force` |
| Encerrar pelo nome (**cuidado**) | `pkill -x python` | `Stop-Process -Name python` |
| Listar portas em escuta | `ss -ltnp` | `Get-NetTCPConnection -State Listen` |
| Processo escutando porta 8000 | `lsof -iTCP:8000 -sTCP:LISTEN -n -P` | `Get-NetTCPConnection -LocalPort 8000 -State Listen` |
| Interromper processo no terminal | **Ctrl+C** | **Ctrl+C** |

**Sinais Linux:** `kill PID` envia **SIGTERM**; `kill -INT PID` envia **SIGINT**; `kill -STOP PID` pausa; `kill -CONT PID` retoma; `kill -9 PID` força encerramento. `jobs` lista jobs da sessão, não todos os processos da máquina.

**Cuidado:** não use `pkill` ou `Stop-Process -Name` indiscriminadamente: outros projetos podem utilizar o mesmo executável `python`.

## 4. Python — execução, ambientes virtuais e verificação

| Ação | Bash (Codespaces) | PowerShell (Windows) |
|---|---|---|
| Ver versão | `python3 --version` | `python --version` |
| Criar ambiente virtual | `python3 -m venv .venv` | `python -m venv .venv` |
| Ativar `.venv` | `source .venv/bin/activate` | `.\.venv\Scripts\Activate.ps1` |
| Desativar | `deactivate` | `deactivate` |
| Executar script | `python data/00_codes/bronze_ingestion.py` | `python .\data\00_codes\bronze_ingestion.py` |
| Executar instrução direta | `python -c "print('Hello')"` | `python -c "print('Hello')"` |
| Abrir shell Python | `python` | `python` |
| Sair do shell Python | `exit()` | `exit()` |
| Verificar sintaxe sem executar | `python -m py_compile data/00_codes/main.py` | `python -m py_compile .\data\00_codes\main.py` |
| Consultar bibliotecas disponíveis | `python -c "import pandas; print(pandas.__version__)"` | Igual |

**Projeto de dados:**

```bash
cd /workspaces/03_multi_energisa
source .venv/bin/activate
python -m py_compile data/00_codes/bronze_ingestion.py
python data/00_codes/bronze_ingestion.py
```

**Marketplace Django (PowerShell):**

```powershell
cd 'D:\01_2a_digital_business\04_tickets_sales'
python backend\manage.py check
python backend\manage.py runserver 127.0.0.1:8000
```

## 5. pip — instalação e gerenciamento de bibliotecas

| Ação | Comando |
|---|---|
| Ver versão do pip | `python -m pip --version` |
| Atualizar pip | `python -m pip install --upgrade pip` |
| Instalar biblioteca | `python -m pip install pandas` |
| Instalar bibliotecas do estudo | `python -m pip install pandas plotly streamlit` |
| Instalar dependências Bronze | `python -m pip install pandas pyarrow deltalake openpyxl` |
| Instalar bibliotecas de engenharia de dados | `python -m pip install numpy sqlalchemy 'psycopg[binary]' requests python-dotenv` |
| Instalar arquivo de dependências | `python -m pip install -r requirements.txt` |
| Registrar versões instaladas | `python -m pip freeze > requirements.txt` |
| Listar pacotes instalados | `python -m pip list` |
| Consultar pacote | `python -m pip show pandas` |
| Atualizar pacote | `python -m pip install --upgrade pandas` |
| Desinstalar pacote | `python -m pip uninstall pandas` |
| Verificar conflitos de dependências | `python -m pip check` |

**Importante:** o `requirements.txt` deve existir no caminho informado. `pip freeze` inclui todas as dependências instaladas no ambiente, inclusive transitivas; revise antes de versionar. Não versione `.venv/`.

## 6. Git — branch, status, commits e sincronização

| Ação | Comando Git (Bash e PowerShell) |
|---|---|
| Ver status | `git status` |
| Ver branch ativa | `git branch --show-current` |
| Listar branches locais | `git branch` |
| Listar branches locais/remotas | `git branch -a` |
| Atualizar referências remotas | `git fetch origin` |
| Mudar para branch existente | `git switch development` |
| Voltar para principal | `git switch main` |
| Criar branch e acessar | `git switch -c feature/dashboard-vendas` |
| Rastrear branch remota | `git switch --track origin/development` |
| Atualizar branch sem merge automático | `git pull --ff-only` |
| Ver mudanças não preparadas | `git diff` |
| Preparar arquivo para commit | `git add data/00_codes/bronze_ingestion.py` |
| Preparar todas as mudanças | `git add .` |
| Ver mudanças preparadas | `git diff --cached` |
| Validar espaços e conflitos em staged | `git diff --cached --check` |
| Criar commit | `git commit -m "Add bronze ingestion metrics"` |
| Publicar branch nova | `git push -u origin feature/dashboard-vendas` |
| Publicar mudanças | `git push` |
| Ver commits recentes | `git log --oneline -10` |
| Ver branches remotas | `git branch -r` |
| Guardar alterações temporariamente | `git stash` |
| Recuperar stash | `git stash pop` |

**Fluxo seguro no Codespaces:** `git status` → `git switch development` → editar/testar → `git add ...` → `git diff --cached --check` → `git commit ...` → `git push`.

**Atenção:** nunca inclua `.env`, credenciais, `.venv/`, arquivos corporativos sensíveis ou dados sintéticos que você não deseje publicar, mesmo em repositório privado. Use `.gitignore` e revise `git status` antes de commitar.

## 7. Supabase CLI — configuração e banco local/remoto

| Ação | Comando |
|---|---|
| Instalar CLI como dependência do projeto | `npm install supabase --save-dev` |
| Ver versão local da CLI | `npx --no-install supabase --version` |
| Criar configuração do projeto | `npx --no-install supabase init` |
| Iniciar stack local (precisa runtime compatível) | `npx --no-install supabase start` |
| Ver estado da stack local | `npx --no-install supabase status` |
| Encerrar stack local | `npx --no-install supabase stop` |
| Criar arquivo de migration | `npx --no-install supabase migration new {INCLUIR_NOME_MIGRATION}` |
| Aplicar migrations pendentes localmente | `npx --no-install supabase migration up` |
| Listar histórico local/remoto de migrations | `npx --no-install supabase migration list --local` |
| Autenticar na conta Supabase | `npx --no-install supabase login` |
| Vincular projeto remoto | `npx --no-install supabase link --project-ref PROJECT_REF` |
| Pré-visualizar migrations para remoto | `npx --no-install supabase db push --dry-run` |
| Aplicar migrations ao projeto vinculado (**cuidado**) | `npx --no-install supabase db push` |


**Caminho típico do marketplace:**

```powershell
cd 'D:\01_2a_digital_business\04_tickets_sales\database'
npx --no-install supabase status
npx --no-install supabase migration list --local
npx --no-install supabase migration up
```

**Notas:**
- `supabase init` gera a configuração do projeto (por exemplo `supabase/config.jsonc` nas versões observadas); não inicia o PostgreSQL.
- `supabase start` normalmente usa containers e depende de runtime disponível no ambiente.
- O CLI deve ser executado no diretório correto do projeto; confirme o banco de destino e o `project-ref` antes de publicar migrations.
- **Não execute `supabase db reset`** como rotina de testes: ele pode apagar dados locais. Os testes do marketplace usam transações com rollback.
- A sintaxe e as flags disponíveis podem variar entre versões da CLI: consulte `npx --no-install supabase <comando> --help`.

## 8. PostgreSQL — psql e consultas úteis

| Ação | Comando |
|---|---|
| Conectar ao Supabase local com psql instalado | `psql -h 127.0.0.1 -p 54322 -U postgres -d postgres` |
| Conectar via container do marketplace | `docker exec -it supabase_db_database psql -U postgres -d postgres` |
| Listar bancos no psql | `\l` |
| Listar tabelas do schema public | `\dt public.*` |
| Descrever tabela | `\d public.events` |
| Ver conexão atual | `\conninfo` |
| Consultar dados | `SELECT id, title, status FROM public.events LIMIT 10;` |
| Sair do psql | `\q` |

**Conexão:** não coloque senha diretamente no histórico de comandos. Para cloud, obtenha host, porta e usuário em **Connect** no Supabase; não reutilize automaticamente a porta local `54322`.

## 9. Docker — containers e diagnóstico

| Ação | Comando |
|---|---|
| Ver versão | `docker --version` |
| Verificar daemon | `docker info` |
| Listar containers ativos | `docker ps` |
| Listar todos os containers | `docker ps -a` |
| Listar nome, estado e portas | `docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'` |
| Acompanhar logs de container | `docker logs -f NOME_DO_CONTAINER` |
| Abrir shell no container | `docker exec -it NOME_DO_CONTAINER sh` |
| Consultar banco do marketplace | `docker exec -it supabase_db_database psql -U postgres -d postgres` |
| Encerrar container individual (**cuidado**) | `docker stop NOME_DO_CONTAINER` |
| Iniciar container individual | `docker start NOME_DO_CONTAINER` |

**Preferência:** para a stack Supabase, utilize `supabase start/status/stop`; evite manipular containers individuais sem necessidade.

## 10. Delta Lake — ingestão, histórico, inspeção e recuperação

Os exemplos usam a biblioteca Python **`deltalake` (delta-rs)** e a estrutura do projeto de dados.

### Comandos do pipeline

| Ação | Comando Bash |
|---|---|
| Rodar ingestão Bronze | `python data/00_codes/bronze_ingestion.py` |
| Validar sintaxe | `python -m py_compile data/00_codes/bronze_ingestion.py` |
| Inspecionar Delta (script do projeto) | `python data/00_codes/inspect_bronze_delta_table.py` |
| Listar histórico recente (se instalado o script de recuperação) | `python data/00_codes/delta_recovery.py history --limit 10` |
| Pré-visualizar restauração de snapshot | `python data/00_codes/delta_recovery.py restore --version 1` |
| Restaurar snapshot (**destrutivo em termos lógicos**) | `python data/00_codes/delta_recovery.py restore --version 1 --execute --confirm RESTORE:1` |
| Pré-visualizar reset do laboratório | `python data/00_codes/full_reset_lakehouse.py` |
| Reset completo (**destrutivo**) | `python data/00_codes/full_reset_lakehouse.py --execute --confirm RESET` |

**Os últimos cinco comandos de scripts pressupõem que os arquivos correspondentes foram salvos no projeto e implementam as opções indicadas.** Não são comandos nativos do Python ou do Delta Lake.

### Consultas diretas com Python

```python
from deltalake import DeltaTable

path = 'data/02_lakehouse/01_bronze/vendas_eletroeletronicos_2025/delta_table'
dt = DeltaTable(path)
print('Current Delta version:', dt.version())
print('History:', dt.history())
print('Rows:', len(dt.to_pandas()))

# Time Travel: depende da retenção dos arquivos dessa versão
snapshot = DeltaTable(path, version=0)
print(snapshot.to_pandas().head())
```

**Princípios de segurança:**
- Restaurar a **versão** de uma tabela não é o mesmo que desfazer uma **carga** específica.
- Para rollback seletivo, registre `_ingestion_id`, `_source_file`, `_source_sha256` e `_ingested_at_utc` nos registros.
- Restore cria nova transação Delta; não restaura automaticamente arquivos `archive`, manifesto JSON, Silver e Gold.
- Antes de qualquer reset ou rollback, pare os pipelines, confira versões e preserve uma cópia do que precisa reter.

## 11. Streamlit e dashboards web

| Ação | Comando Bash |
|---|---|
| Instalar stack do dashboard | `python -m pip install pandas plotly streamlit` |
| Executar dashboard | `streamlit run app.py --server.address 0.0.0.0` |
| Verificar processos Streamlit | `pgrep -af streamlit` |
| Conferir quem usa a porta 8501 | `lsof -iTCP:8501 -sTCP:LISTEN -n -P` |
| Parar execução no terminal | **Ctrl+C** |

No GitHub Codespaces, abra a aba **Ports/Portas** e acesse a URL encaminhada para a porta do Streamlit (normalmente `8501`). Para dados internos, mantenha a porta privada.

## 12. Node.js / npm — ferramentas instaladas com o projeto

| Ação | Comando Bash ou PowerShell |
|---|---|
| Ver versão Node.js | `node --version` |
| Ver versão npm | `npm --version` |
| Inicializar `package.json` | `npm init -y` |
| Instalar dependências registradas | `npm install` |
| Instalar CLI Supabase localmente | `npm install supabase --save-dev` |
| Executar CLI local sem baixar outra | `npx --no-install supabase --version` |

## 13. Logs, CSV e inspeções rápidas

| Ação | Comando |
|---|---|
| Listar JSONs de auditoria | `ls -lh data/99_logs/` |
| Mostrar início do CSV | `head -n 5 data/01_landing/vendas_eletroeletronicos_2025.csv` |
| Ver tamanho da pasta Landing | `du -sh data/01_landing` |
| Validar CSV com Pandas | Ver exemplo abaixo |
| Conferir estrutura do projeto | `find data -maxdepth 3 -type d` |

```bash
python - <<'PY'
import pandas as pd
path = 'data/01_landing/vendas_eletroeletronicos_2025.csv'
df = pd.read_csv(path, sep=';', encoding='utf-8-sig', decimal=',')
print(df.head())
print('Rows:', len(df))
print(df.dtypes)
PY
```

## 14. Segurança, configuração e arquivos versionados

| Arquivo/pasta | Recomendações |
|---|---|
| `.venv/` | Dependências locais; normalmente **não versionar** |
| `.env` | Credenciais e configurações privadas; **não versionar** |
| `.env.example` | Exemplo de variáveis sem segredos; versionar |
| `requirements.txt` | Dependências Python; versionar |
| `supabase/migrations/*.sql` | Histórico de alterações estruturais do banco; versionar |
| `data/99_logs/` | Logs e manifestos de execução; avaliar retenção e privacidade |
| `data/01_landing/` e dados Delta | Dados de entrada e derivados; versionar apenas quando apropriado ao projeto, nunca dados corporativos sensíveis sem autorização |

**Exemplo mínimo de `.gitignore`:**

```gitignore
.venv/
.venv-1/
.env
__pycache__/
*.pyc
```

## 15. Checklist operacional antes de executar um projeto

1. Confirmar diretório com `pwd` / `Get-Location`.
2. Confirmar branch com `git branch --show-current` e mudanças com `git status`.
3. Ativar o `.venv` correto.
4. Verificar dependências com `python -m pip check`.
5. Validar sintaxe com `python -m py_compile ...`.
6. Confirmar processos e portas antes de iniciar serviços.
7. Executar o script e conferir logs / métricas de execução.
8. Antes de apagar, restaurar ou publicar migrations, revisar o destino e as consequências.

---

**Escopo:** referência prática baseada nos comandos discutidos até dezembro de 2026. Alguns exemplos dependem de programas instalados (`lsof`, `docker`, `psql`, `supabase`) ou scripts próprios do projeto. Consulte `--help` para detalhes e opções disponíveis na versão instalada.


## Pandas — exploração e modelagem da Silver de vendas

Os exemplos partem de `df`, o DataFrame já carregado da tabela Delta. Execute cada trecho na mesma sessão Python ou no script que fez a leitura. A coluna `mes_referencia` é texto no formato `AAAA-MM`.

### Inspecionar a tabela

```python
linhas, colunas = df.shape
print(f"Linhas: {linhas:,} | Colunas: {colunas}")
print(df.columns.tolist())
print(df.head(5).to_string(index=False))
print(df.tail(5).to_string(index=False))

df.info()
print(df.isna().sum())
print(df["status"].value_counts(dropna=False))
```

`head` e `tail` usam a ordem atual do DataFrame. Para ver os registros mais recentes, ordene pela data antes de selecionar as primeiras linhas.

### Ordenar linhas

```python
por_data = df.sort_values("vendido_em", ascending=False)

por_data_e_venda = df.sort_values(
    ["data_comercial", "codigo_venda", "id_item_origem"],
    ascending=[False, True, True],
)
```

Na segunda ordenação, a data mais recente vem primeiro. Dentro da mesma data, o código da venda e o ID do item aparecem em ordem crescente.

### Mover ou selecionar colunas

```python
primeiras = ["data_comercial", "codigo_venda", "sku"]
restantes = [coluna for coluna in df.columns if coluna not in primeiras]
reordenado = df.loc[:, primeiras + restantes]

visao = df.loc[:, ["codigo_venda", "sku", "quantidade"]]
```

Em `loc[linhas, colunas]`, `:` antes da vírgula seleciona todas as linhas. A lista depois da vírgula controla quais colunas aparecem e em que ordem.

### Filtrar linhas

```python
outubro = df.loc[df["mes_referencia"].eq("2025-10")].copy()

outubro_multiplas_unidades = df.loc[
    df["mes_referencia"].eq("2025-10") & df["quantidade"].ge(2),
    ["data_comercial", "codigo_venda", "sku", "quantidade"],
]

dois_meses = df.loc[df["mes_referencia"].isin(["2025-09", "2025-10"])]

print(outubro.to_string(index=False, max_rows=None, max_cols=None))
```

Use `&` para E, `|` para OU e `~` para negar uma condição. Ao usar comparações como `>=` e `==`, ponha cada comparação entre parênteses. O `to_string` acima imprime todas as linhas e colunas do recorte no terminal.

### Inspecionar e remover duplicidades

```python
chave_item = ["sistema_origem", "escopo_origem", "codigo_venda", "id_item_origem"]

duplicados = df.loc[df.duplicated(subset=chave_item, keep=False)]
print(duplicados.head(10))

sem_linhas_identicas = df.drop_duplicates()
um_registro_por_item = df.drop_duplicates(subset=chave_item, keep="first")
```

`keep=False` em `duplicated` marca todas as ocorrências das chaves repetidas. `keep="first"` preserva a primeira na ordem atual. Se houver registros diferentes para a mesma chave, defina qual versão deve prevalecer antes de deduplicar. Uma venda pode ter vários itens, então deduplicar só por `codigo_venda` descartaria itens válidos.

### Contar, somar e agrupar

```python
chave_venda = ["sistema_origem", "escopo_origem", "codigo_venda"]
print(f"Linhas de item em outubro: {len(outubro)}")
print(f"Vendas distintas: {len(outubro[chave_venda].drop_duplicates())}")
print(f"Unidades registradas: {outubro['quantidade'].sum()}")

unidades_por_sku = (
    outubro.groupby("sku", as_index=False)["quantidade"]
    .sum()
    .sort_values("quantidade", ascending=False)
)
print(unidades_por_sku.head(10).to_string(index=False))
```

Esses totais consideram todos os status do recorte. Para reconciliar com a Gold, aplique o mesmo critério de status adotado no indicador. Os exemplos operam sobre DataFrames em memória. Para exibir seus resultados no terminal, use `print()`.
