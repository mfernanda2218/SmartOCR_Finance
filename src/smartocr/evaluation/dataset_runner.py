"""Runner de avaliacao sobre datasets de imagens.

Itera sobre imagens de um diretorio, executa o pipeline
(`OCRService.process_image`) e compara o resultado com um
gabarito (ground truth) usando as metricas de `metrics.py`.

Nao depende de Kaggle nem de formato especifico de anotacao:
o ground truth e um JSON generico (ver `load_ground_truth`).
Adaptadores para datasets especificos (CORD, SROIE) podem
ser adicionados aqui ou nos notebooks.
"""

import json
import time
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from smartocr.evaluation.metrics import (
    DEFAULT_FIELDS,
    aggregate_results,
    evaluate_extraction,
)
from smartocr.services.ocr_service import OCRService
from smartocr.utils.logger import log

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


def iter_images(image_dir: Path | str,
                recursive: bool = True) -> Iterator[Path]:
    """Itera sobre arquivos de imagem em um diretorio.

    Args:
        image_dir: Diretorio raiz das imagens.
        recursive: Se True, busca em subdiretorios.

    Yields:
        Path de cada imagem encontrada (ordenado por caminho).

    """
    root = Path(image_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"Diretorio de imagens nao encontrado: {root}")

    pattern = "**/*" if recursive else "*"
    files = sorted(
        p for p in root.glob(pattern)
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    )
    log.info(f"{len(files)} imagens encontradas em {root}")
    yield from files


def _normalize_ground_truth_entry(entry: Any) -> dict[str, Any]:
    """Normaliza uma entrada de ground truth para {campo: [valores]}.

    Aceita valores escalares (converte para lista) e ignora
    chaves de metadados (filename, image, path, etc.).
    """
    meta_keys = {"filename", "image", "path", "file", "id", "image_id"}
    normalized: dict[str, Any] = {}
    if not isinstance(entry, dict):
        return normalized
    for key, value in entry.items():
        if key.lower() in meta_keys:
            continue
        if value is None:
            continue
        if isinstance(value, (list, tuple)):
            normalized[key] = [str(v) for v in value]
        else:
            normalized[key] = [str(value)]
    return normalized


def load_ground_truth(path: Path | str) -> dict[str, dict[str, Any]]:
    """Carrega ground truth de um arquivo JSON.

    Formatos aceitos:

    1. Dict por nome de arquivo::

        {
          "recibo_001.png": {"values": ["12,00"], "dates": ["01/01/2024"]},
          "recibo_002.png": {"total": "50,00"}
        }

    2. Lista de objetos::

        [
          {"filename": "recibo_001.png", "values": ["12,00"]},
          {"image": "img/recibo_002.png", "total": "50,00"}
        ]

    O casamento e feito por basename, entao paths relativos
    ("images/recibo_001.png") tambem funcionam.

    Returns:
        Dict {basename: {campo: [valores]}}.

    """
    gt_path = Path(path)
    data = json.loads(gt_path.read_text(encoding="utf-8"))

    ground_truth: dict[str, dict[str, Any]] = {}

    if isinstance(data, dict):
        # Formato 1: {filename: {campos}}
        for filename, entry in data.items():
            ground_truth[Path(filename).name] = \
                _normalize_ground_truth_entry(entry)
    elif isinstance(data, list):
        # Formato 2: [{filename|image|path, ...campos}]
        for item in data:
            if not isinstance(item, dict):
                continue
            filename = (
                item.get("filename") or item.get("image")
                or item.get("path") or item.get("file")
            )
            if not filename:
                continue
            ground_truth[Path(str(filename)).name] = \
                _normalize_ground_truth_entry(item)
    else:
        raise ValueError(
            f"Ground truth invalido em {gt_path}: esperado dict ou lista."
        )

    log.info(f"Ground truth carregado: {len(ground_truth)} entradas")
    return ground_truth


def run_evaluation(
    image_paths: Iterable[Path | str],
    ground_truth: dict[str, dict[str, Any]] | None = None,
    service: OCRService | None = None,
    fields: Iterable[str] = DEFAULT_FIELDS,
    on_result: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Executa o pipeline em cada imagem e avalia contra o ground truth.

    Args:
        image_paths: Lista/iterador de Paths de imagens.
        ground_truth: Dict {basename: {campo: [valores]}} (opcional).
            Se None, roda o pipeline sem avaliar (modo "so extracao").
        service: Instancia de OCRService (criada se None).
        fields: Campos a avaliar.
        on_result: Callback chamado a cada imagem processada
            (util para progresso em notebooks).

    Returns:
        Dict com:
            - "results": lista por imagem {filename, extracted,
              expected, evaluation, processing_time_ms, error}
            - "summary": agregado de aggregate_results (se houver GT)
            - "errors": quantidade de imagens que falharam

    """
    if service is None:
        service = OCRService()

    fields = list(fields)
    results: list[dict[str, Any]] = []
    evaluations: list[dict[str, Any]] = []
    errors = 0

    paths = list(image_paths)
    log.info(f"Iniciando avaliacao em {len(paths)} imagens...")

    for i, image_path in enumerate(paths, 1):
        image_path = Path(image_path)
        filename = image_path.name
        start = time.time()

        entry: dict[str, Any] = {
            "filename": filename,
            "path": str(image_path),
        }

        try:
            image_bytes = image_path.read_bytes()
            extracted = service.process_image(
                image_bytes, filename=filename, db=None
            )
            elapsed_ms = int((time.time() - start) * 1000)

            entry["extracted"] = extracted
            entry["processing_time_ms"] = elapsed_ms

            if ground_truth is not None:
                expected = ground_truth.get(filename, {})
                entry["expected"] = expected
                evaluation = evaluate_extraction(
                    extracted, expected, fields=fields
                )
                entry["evaluation"] = evaluation
                evaluations.append(evaluation)

        except Exception as exc:
            errors += 1
            entry["error"] = f"{type(exc).__name__}: {exc}"
            entry["processing_time_ms"] = int(
                (time.time() - start) * 1000
            )
            log.warning(f"Falha ao processar {filename}: {exc}")

        results.append(entry)
        if on_result is not None:
            on_result(entry)

        if i % 10 == 0 or i == len(paths):
            log.info(f"Progresso: {i}/{len(paths)} imagens processadas")

    output: dict[str, Any] = {
        "results": results,
        "total_images": len(paths),
        "errors": errors,
    }

    if ground_truth is not None:
        output["summary"] = aggregate_results(evaluations, fields=fields)

    return output
