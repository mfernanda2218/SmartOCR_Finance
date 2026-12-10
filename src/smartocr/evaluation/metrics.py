"""Métricas de avaliação para comparacao entre extracao e ground truth.

Os campos extraidos pelo pipeline sao listas de strings
(`cpfs`, `cnpjs`, `dates`, `values`, `boleto_lines`, `raw_text`).
As metricas aqui tratam essas listas como conjuntos e calculam
precision, recall e F1 por campo, alem de uma acuracia geral.

Para `values` (valores monetarios), a comparacao e numerica com
tolerancia, normalizando formatos brasileiros ("1.234,56", "R$ 1.234,56").
"""

import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation
from typing import Any

# Campos avaliados por padrao (list fields do resultado do pipeline)
DEFAULT_FIELDS = ("cpfs", "cnpjs", "dates", "values", "boleto_lines")

# Campos cujo match e numerico (valores monetarios)
NUMERIC_FIELDS = {"values"}

_VALUE_TOLERANCE = Decimal("0.01")


def _to_set(items: Iterable[Any] | None) -> set[str]:
    """Converta uma lista (ou None) em conjunto de strings normalizadas."""
    if not items:
        return set()
    return {str(item).strip() for item in items if item is not None}


def normalize_monetary_value(text: Any) -> Decimal | None:
    """Converta uma string de valor monetario para Decimal.

    Aceita formatos brasileiros e variantes comuns:
        "1.234,56" -> Decimal("1234.56")
        "R$ 1.234,56" -> Decimal("1234.56")
        "1234.56" -> Decimal("1234.56")
        "R$ 1.250" -> Decimal("1250")

    Returns:
        Decimal normalizado ou None se nao for possivel interpretar.

    """
    if text is None:
        return None

    s = str(text).strip()
    if not s:
        return None

    # Remove simbolos de moeda e espacos
    s = re.sub(r"[^\d,.\-]", "", s)
    if not s:
        return None

    # Formato brasileiro: ponto = milhar, virgula = decimal
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    else:
        # Sem virgula: pontos podem ser milhar ("1.250") ou decimal ("1.5")
        # Heuristica: se houver exatamente um ponto seguido de 1-2 digitos no fim,
        # trata como decimal; caso contrario, remove os pontos (milhar).
        if s.count(".") == 1 and re.search(r"\.\d{1,2}$", s):
            pass  # decimal
        else:
            s = s.replace(".", "")

    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def values_match(predicted: Any, expected: Any,
                 tolerance: Decimal = _VALUE_TOLERANCE) -> bool:
    """Compara dois valores monetarios com tolerancia numerica.

    Diferente de match exato de string, "R$ 1.250,00" e "1250,0"
    sao considerados iguais.
    """
    pred = normalize_monetary_value(predicted)
    exp = normalize_monetary_value(expected)
    if pred is None or exp is None:
        # Fallback: match exato de string normalizada
        return str(predicted).strip() == str(expected).strip()
    return abs(pred - exp) <= tolerance


def _match_count(pred_set: set[str], exp_set: set[str],
                 numeric: bool) -> int:
    """Conta quantos itens esperados foram cobertos pelas predicoes."""
    matched = 0
    remaining_pred = set(pred_set)
    for exp in exp_set:
        if numeric:
            hit = next(
                (p for p in remaining_pred if values_match(p, exp)),
                None,
            )
        else:
            hit = exp if exp in remaining_pred else None
        if hit is not None:
            matched += 1
            remaining_pred.discard(hit)
    return matched


def field_metrics(predicted: Iterable[Any] | None,
                  expected: Iterable[Any] | None,
                  field_name: str = "") -> dict[str, Any]:
    """Calcula precision, recall e F1 para um campo.

    Args:
        predicted: Lista de valores extraidos pelo pipeline.
        expected: Lista de valores do ground truth.
        field_name: Nome do campo (usado para decidir match numerico).

    Returns:
        Dict com tp, fp, fn, precision, recall, f1.

    """
    pred_set = _to_set(predicted)
    exp_set = _to_set(expected)
    numeric = field_name in NUMERIC_FIELDS

    tp = _match_count(pred_set, exp_set, numeric)
    fp = len(pred_set) - tp
    fn = len(exp_set) - tp

    # Convencoes para conjuntos vazios:
    # - ambos vazios: nada a encontrar e nada encontrado -> perfeito
    # - esperado vazio: nada a recuperar -> recall 1.0
    # - previsto vazio: nenhum falso positivo -> precision 1.0
    if tp + fp + fn == 0:
        precision = recall = f1 = 1.0
    else:
        precision = tp / (tp + fp) if (tp + fp) else 1.0
        recall = tp / (tp + fn) if (tp + fn) else 1.0
        f1 = (2 * precision * recall / (precision + recall)
              if (precision + recall) else 0.0)

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "predicted_count": len(pred_set),
        "expected_count": len(exp_set),
    }


def evaluate_extraction(predicted: dict[str, Any],
                        expected: dict[str, Any],
                        fields: Iterable[str] = DEFAULT_FIELDS
                        ) -> dict[str, Any]:
    """Avalia uma unica extracao contra o ground truth.

    Args:
        predicted: Resultado de OCRService.process_image (dict).
        expected: Dict com os campos esperados, ex:
            {"values": ["12,00"], "dates": ["01/01/2024"]}
        fields: Campos a avaliar.

    Returns:
        Dict com metricas por campo e acuracia geral (media dos F1).

    """
    per_field = {}
    f1_sum = 0.0
    for field in fields:
        metrics = field_metrics(
            predicted.get(field),
            expected.get(field),
            field_name=field,
        )
        per_field[field] = metrics
        f1_sum += metrics["f1"]

    n = len(list(fields)) or 1
    return {
        "per_field": per_field,
        "overall_f1": round(f1_sum / n, 4),
        "exact_match": all(
            m["f1"] == 1.0 for m in per_field.values()
        ) if per_field else False,
    }


def aggregate_results(per_image: list[dict[str, Any]],
                      fields: Iterable[str] = DEFAULT_FIELDS
                      ) -> dict[str, Any]:
    """Agrega metricas de varios resultados por imagem.

    Args:
        per_image: Lista de dicts retornados por evaluate_extraction,
            cada um podendo ter "per_field" e "overall_f1".
        fields: Campos a agregar.

    Returns:
        Dict com medias de precision/recall/f1 por campo e geral.

    """
    if not per_image:
        return {"count": 0, "per_field": {}, "overall_f1": 0.0}

    field_names = list(fields)
    totals = {
        f: {"tp": 0, "fp": 0, "fn": 0} for f in field_names
    }
    overall_sum = 0.0
    exact_count = 0

    for result in per_image:
        overall_sum += result.get("overall_f1", 0.0)
        if result.get("exact_match"):
            exact_count += 1
        for f in field_names:
            m = result.get("per_field", {}).get(f, {})
            totals[f]["tp"] += m.get("tp", 0)
            totals[f]["fp"] += m.get("fp", 0)
            totals[f]["fn"] += m.get("fn", 0)

    per_field = {}
    for f, t in totals.items():
        tp, fp, fn = t["tp"], t["fp"], t["fn"]
        if tp + fp + fn == 0:
            precision = recall = f1 = 1.0
        else:
            precision = tp / (tp + fp) if (tp + fp) else 1.0
            recall = tp / (tp + fn) if (tp + fn) else 1.0
            f1 = (2 * precision * recall / (precision + recall)
                  if (precision + recall) else 0.0)
        per_field[f] = {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }

    n = len(per_image)
    return {
        "count": n,
        "exact_match_rate": round(exact_count / n, 4),
        "overall_f1_mean": round(overall_sum / n, 4),
        "per_field": per_field,
    }
