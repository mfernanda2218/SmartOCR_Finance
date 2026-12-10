# Notebooks — Camada de Experimentação

Notebooks neste diretório são **apenas para experimentação, visualização
e análise**. Toda a lógica de processamento vive em `src/smartocr/`.

## Regras

1. **Proibido** implementar pipeline (OCR, parser, validação, métricas)
   dentro de um notebook — sempre importar de `smartocr.*`.
2. Notebook pode conter: carregamento de dados, adaptação de formato de
   anotação para o ground truth do `smartocr.evaluation`, chamadas ao
   pipeline, visualização e documentação do experimento.
3. Cada experimento deve ter um documento correspondente em
   `docs/experimentos/`.

## Como importar o pacote

### Localmente (repo clonado + `pip install -e .`)

```python
from smartocr.services.ocr_service import OCRService
from smartocr.evaluation import iter_images, load_ground_truth, run_evaluation
```

### No Kaggle

O pacote precisa estar instalado no ambiente do notebook. Opções:

**Opção A — anexar o repositório como dataset (recomendado)**
1. No Kaggle, *Add Input → Your Work → New Dataset* e envie a pasta `src/`
   (ou clone o repo e compacte `src/smartocr`).
2. No notebook:

```python
import sys, glob
# localiza o pacote anexado e coloca src/ no path
src_path = glob.glob("/kaggle/input/**/src", recursive=True)[0]
sys.path.insert(0, src_path)

from smartocr.services.ocr_service import OCRService
```

> Dependências (`easyocr`, `opencv`, `fastapi` etc.) devem ser instaladas
> via `pip install` na primeira célula ou usando uma Kaggle Image/conda
> env que já as contenha. O pipeline em si não precisa de FastAPI.

**Opção B — git clone (se o repo for público)**

```python
!git clone https://github.com/mfernanda2218/SmartOCR_Finance.git
%cd SmartOCR_Finance
!pip install -e . --no-deps   # --no-deps se as deps já existirem
```

## Convenção de nomes

```
NN_nome_do_experimento.ipynb
```

Ex.: `01_exploracao_cord.ipynb`, `02_avaliacao_sroie.ipynb`.

## Ground truth

`smartocr.evaluation.load_ground_truth` aceita JSON neste formato:

```json
{
  "recibo_001.png": {"values": ["12,00"], "dates": ["01/01/2024"]},
  "recibo_002.png": {"total": "50,00"}
}
```

ou lista:

```json
[
  {"filename": "img/recibo_001.png", "values": ["12,00"], "total": "12,00"}
]
```

Campos avaliados por padrão: `cpfs`, `cnpjs`, `dates`, `values`,
`boleto_lines`. O casamento é por **basename** do arquivo.

Para datasets com anotação própria (CORD, SROIE), o notebook deve
**converter** as anotações para esse formato — essa conversão é
específica do experimento e fica no notebook, não em `src/`.
