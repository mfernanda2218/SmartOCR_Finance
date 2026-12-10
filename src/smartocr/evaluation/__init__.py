"""Módulo de avaliação do SmartOCR Finance.

Contém métricas reutilizáveis para comparar a saída do pipeline
(`OCRService.process_image`) com um gabarito (ground truth), e um
runner que itera sobre um dataset de imagens.

Pensado para ser usado por notebooks de experimentação e por testes,
sem depender de plataforma (Kaggle, local, CI).
"""

from smartocr.evaluation.dataset_runner import (
    iter_images,
    load_ground_truth,
    run_evaluation,
)
from smartocr.evaluation.metrics import (
    aggregate_results,
    evaluate_extraction,
    field_metrics,
    normalize_monetary_value,
    values_match,
)

__all__ = [
    "aggregate_results",
    "evaluate_extraction",
    "field_metrics",
    "iter_images",
    "load_ground_truth",
    "normalize_monetary_value",
    "run_evaluation",
    "values_match",
]
