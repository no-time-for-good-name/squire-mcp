"""Unit tests for test runner helpers."""

from squire_mcp.core.test_runner import parse_test_result_counts


def test_parse_pytest_passed_failed() -> None:
    out = "===== 3 passed, 1 failed in 0.5s ====="
    assert parse_test_result_counts("pytest", out, 1) == (3, 1)


def test_parse_pytest_fallback_success() -> None:
    assert parse_test_result_counts("pytest", "no summary line", 0) == (1, 0)


def test_parse_pytest_fallback_failure() -> None:
    assert parse_test_result_counts("pytest", "no summary line", 1) == (0, 1)


def test_parse_other_framework() -> None:
    assert parse_test_result_counts("other", "x", 0) == (1, 0)
    assert parse_test_result_counts("other", "x", 1) == (0, 1)


def test_strip_ansi_in_parse() -> None:
    out = "\x1b[32m===== 2 passed in 1s =====\x1b[0m"
    assert parse_test_result_counts("pytest", out, 0) == (2, 0)
