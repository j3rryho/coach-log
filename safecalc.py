"""Restricted arithmetic for `derived` evidence — replaces eval().

An insight (written by an AI, or imported as JSON) may only ask build.py to recompute a
value from evidence it already cited. Allowed:

    numbers, evidence ids, + - * /, unary -, one comparison (< <= > >= == !=),
    parentheses, and calls to round / min / max / abs / sum with positional arguments

Anything else — attribute access, subscripts, strings, keyword arguments, lambdas,
comprehensions, other function names — is rejected before evaluation. Nothing from the
expression is ever executed as Python code.
"""

from __future__ import annotations

import ast
import operator

MAX_LENGTH = 400
MAX_NODES = 120
FUNCS = {"round": round, "min": min, "max": max, "abs": abs, "sum": lambda *xs: sum(xs)}
BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}
COMPARE = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
           ast.Eq: operator.eq, ast.NotEq: operator.ne}


class CalcError(ValueError):
    pass


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CalcError(f"only numbers are allowed, got {value!r}")
    return value


def evaluate(expression: str, scope: dict):
    """Evaluate `expression` over `scope` (evidence id → number)."""
    if not isinstance(expression, str) or not expression.strip():
        raise CalcError("calc must be a non-empty string")
    if len(expression) > MAX_LENGTH:
        raise CalcError(f"calc longer than {MAX_LENGTH} characters")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as e:
        raise CalcError(f"not an arithmetic expression ({e.msg})") from None
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise CalcError("calc is too complex")
    return _eval(tree.body, scope)


def _eval(node, scope):
    if isinstance(node, ast.Constant):
        return _number(node.value)
    if isinstance(node, ast.Name):
        if node.id not in scope:
            raise CalcError(f"{node.id} is not cited evidence")
        return _number(scope[node.id])
    if isinstance(node, ast.BinOp) and type(node.op) in BINOPS:
        left, right = _eval(node.left, scope), _eval(node.right, scope)
        if isinstance(node.op, ast.Div) and right == 0:
            raise CalcError("division by zero")
        return BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
        return UNARY[type(node.op)](_eval(node.operand, scope))
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE:
        return COMPARE[type(node.ops[0])](_eval(node.left, scope), _eval(node.comparators[0], scope))
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCS:
            raise CalcError(f"function not allowed: {ast.dump(node.func)[:60]}")
        if node.keywords:
            raise CalcError("keyword arguments are not allowed")
        args = [_eval(a, scope) for a in node.args]
        if node.func.id == "round" and not 1 <= len(args) <= 2:
            raise CalcError("round takes 1 or 2 arguments")
        if node.func.id == "round" and len(args) == 2 and not isinstance(args[1], int):
            raise CalcError("round digits must be an integer")
        if node.func.id in ("min", "max", "sum") and not args:
            raise CalcError(f"{node.func.id} needs arguments")
        return FUNCS[node.func.id](*args)
    raise CalcError(f"not allowed in calc: {type(node).__name__}")
