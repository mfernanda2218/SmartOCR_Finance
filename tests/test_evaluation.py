"""Testes unitarios do modulo smartocr.evaluation."""

import json
from decimal import Decimal

import pytest

from smartocr.evaluation.dataset_runner import (
    iter_images,
    load_ground_truth,
)
from smartocr.evaluation.metrics import (
    aggregate_results,
    evaluate_extraction,
    field_metrics,
    normalize_monetary_value,
    values_match,
)


class TestNormalizeMonetaryValue:
    def test_brazilian_format(self):
        assert normalize_monetary_value("1.234,56") == Decimal("1234.56")

    def test_with_currency_symbol(self):
        assert normalize_monetary_value("R$ 1.250,00") == Decimal("1250.00")

    def test_plain_decimal(self):
        assert normalize_monetary_value("1250.50") == Decimal("1250.50")

    def test_integer_brazilian(self):
        assert normalize_monetary_value("1.250") == Decimal("1250")

    def test_invalid_returns_none(self):
        assert normalize_monetary_value("abc") is None
        assert normalize_monetary_value(None) is None
        assert normalize_monetary_value("") is None


class TestValuesMatch:
    def test_same_value_different_format(self):
        assert values_match("R$ 1.250,00", "1250,0") is True

    def test_different_values(self):
        assert values_match("10,00", "20,00") is False

    def test_within_tolerance(self):
        assert values_match("10,005", "10,00") is True

    def test_outside_tolerance(self):
        assert values_match("10,02", "10,00") is False

    def test_both_unparseable_falls_back_to_string(self):
        assert values_match("abc", "abc") is True
        assert values_match("abc", "abd") is False


class TestFieldMetrics:
    def test_perfect_match(self):
        m = field_metrics(["123.456.789-00"], ["123.456.789-00"], "cpfs")
        assert m["f1"] == 1.0
        assert m["tp"] == 1 and m["fp"] == 0 and m["fn"] == 0

    def test_partial_match(self):
        m = field_metrics(
            ["111.111.111-11", "222.222.222-22"],
            ["111.111.111-11"],
            "cpfs",
        )
        assert m["tp"] == 1
        assert m["fp"] == 1
        assert m["fn"] == 0
        assert m["precision"] == 0.5
        assert m["recall"] == 1.0

    def test_empty_expected(self):
        m = field_metrics(["x"], [], "dates")
        assert m["precision"] == 0.0
        assert m["recall"] == 1.0
        assert m["f1"] == 0.0

    def test_both_empty_is_perfect(self):
        m = field_metrics([], [], "dates")
        assert m["f1"] == 1.0

    def test_numeric_field_uses_value_match(self):
        m = field_metrics(["R$ 1.250,00"], ["1250,0"], "values")
        assert m["tp"] == 1
        assert m["f1"] == 1.0

    def test_none_inputs(self):
        m = field_metrics(None, None, "values")
        assert m["tp"] == 0


class TestEvaluateExtraction:
    def test_overall_f1_and_exact_match(self):
        predicted = {
            "cpfs": ["123.456.789-00"],
            "dates": ["01/01/2024"],
            "values": ["10,00"],
        }
        expected = {
            "cpfs": ["123.456.789-00"],
            "dates": ["01/01/2024"],
            "values": ["R$ 10,00"],
        }
        result = evaluate_extraction(predicted, expected)
        assert result["overall_f1"] == 1.0
        assert result["exact_match"] is True

    def test_missing_field_lowers_score(self):
        predicted = {"values": ["10,00"]}
        expected = {"values": ["10,00"], "dates": ["01/01/2024"]}
        result = evaluate_extraction(predicted, expected)
        assert result["overall_f1"] < 1.0
        assert result["exact_match"] is False


class TestAggregateResults:
    def test_aggregate_two_images(self):
        per_image = [
            evaluate_extraction(
                {"values": ["10,00"]}, {"values": ["10,00"]}
            ),
            evaluate_extraction(
                {"values": ["20,00"]}, {"values": ["99,00"]}
            ),
        ]
        summary = aggregate_results(per_image)
        assert summary["count"] == 2
        assert summary["per_field"]["values"]["tp"] == 1
        assert summary["per_field"]["values"]["fn"] == 1
        assert 0 < summary["overall_f1_mean"] < 1

    def test_empty_results(self):
        summary = aggregate_results([])
        assert summary["count"] == 0
        assert summary["overall_f1"] == 0.0


class TestDatasetRunnerHelpers:
    def test_iter_images_finds_only_images(self, tmp_path):
        (tmp_path / "a.png").write_bytes(b"fake")
        (tmp_path / "b.jpg").write_bytes(b"fake")
        (tmp_path / "c.txt").write_text("not image")
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "d.jpeg").write_bytes(b"fake")

        images = list(iter_images(tmp_path))
        assert len(images) == 3
        assert all(p.suffix.lower() in {".png", ".jpg", ".jpeg"}
                   for p in images)

    def test_iter_images_missing_dir(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            list(iter_images(tmp_path / "nao_existe"))

    def test_load_ground_truth_dict_format(self, tmp_path):
        gt_file = tmp_path / "gt.json"
        gt_file.write_text(json.dumps({
            "recibo_001.png": {"values": ["10,00"], "total": "10,00"},
        }), encoding="utf-8")

        gt = load_ground_truth(gt_file)
        assert "recibo_001.png" in gt
        assert gt["recibo_001.png"]["values"] == ["10,00"]

    def test_load_ground_truth_list_format(self, tmp_path):
        gt_file = tmp_path / "gt.json"
        gt_file.write_text(json.dumps([
            {"filename": "imgs/recibo_001.png", "values": "10,00"},
            {"image": "recibo_002.png", "dates": ["01/01/2024"]},
        ]), encoding="utf-8")

        gt = load_ground_truth(gt_file)
        # Casa por basename
        assert "recibo_001.png" in gt
        assert gt["recibo_001.png"]["values"] == ["10,00"]
        assert gt["recibo_002.png"]["dates"] == ["01/01/2024"]
