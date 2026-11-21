from evals.mapping.score import score  # thêm evals/__init__.py, evals/mapping/__init__.py


def test_score_counts_cells():
    tests, svcs = ["a", "b", "c"], ["x", "y"]
    truth = {"a": {"x"}, "b": {"x", "y"}, "c": "*"}
    pred = {"a": {"x", "y"}, "b": {"x"}}            # c bỏ trống → coi như "*"
    assert score(truth, pred, tests, svcs) == {"missing": 1, "extra": 1, "blank": 1, "cells": 6}
