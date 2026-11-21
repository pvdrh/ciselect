"""Chấm touches do agent lập so với chuẩn (tiêu chí 6). Ô = (test, service). Test bỏ trống = "*" như ciselect."""
import json
import sys


def cells(touches, tests, services):
    return {(t, s) for t in tests for s in services if (v := touches.get(t, "*")) == "*" or s in v}


def score(truth, pred, tests, services):
    t, p = cells(truth, tests, services), cells(pred, tests, services)
    return {"missing": len(t - p), "extra": len(p - t), "blank": sum(x not in pred for x in tests),
            "cells": len(tests) * len(services)}


if __name__ == "__main__":
    from ciselect.config import load
    tr, pr = (load(open(p, encoding="utf-8").read()) for p in sys.argv[1:3])
    tests = list(tr.tests_list) if tr.tests_list is not None else sorted(tr.touches)
    print(json.dumps(score(tr.touches, pr.touches, tests, list(tr.services))))
