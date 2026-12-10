# SmartOCR Finance — Regras do Projeto

## Arquitetura

- **Todo o código de processamento vive em `src/smartocr/`** — pacote único e instalável
  (`pip install -e .`, importável como `smartocr.*`).
- `app/` contém apenas o entrypoint FastAPI (`app.main:app`).
- **Não duplicar módulos**: nunca criar uma segunda cópia do pipeline em outro lugar
  (notebooks, scripts, `src/` fora do pacote).

## Notebooks

- `notebooks/` é **apenas para experimentação, visualização e análise**.
- Notebooks devem **importar** `smartocr.*` — nunca conter lógica de pipeline.
- Notebook que precisa rodar fora da máquina local (ex.: Kaggle) deve documentar
  como obter o pacote (git clone + `pip install -e .` ou anexar `src/` como input).

## Documentação de experimentos

- Resultados e análises de experimentos ficam em `docs/experimentos/`.
- Um experimento = um arquivo `.md` (ver `docs/experimentos/` para o padrão).

## Dados

- `data/raw|processed|samples/` são gitignored — datasets baixados (ex.: CORD)
  ficam fora do repositório.
- Outputs pequenos de experimentos podem ser commitados em `docs/experimentos/`.

## Verificação

```bash
pytest tests -q --no-cov   # testes
python -m app.main         # sobe a API em http://localhost:8000
```

- Banco de testes: SQLite em memória (padrão). `TEST_DATABASE_URL` para Postgres.
- Após mudar `pyproject.toml` (deps/pacotes): `uv pip install -e .`.
