from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple, Union


# ----------------------------- Lexer -----------------------------


@dataclass(frozen=True)
class Token:
    kind: str
    value: str


KEYWORDS = {"let", "in", "fn", "if", "then", "else", "true", "false"}
SINGLE = {"(": "LPAREN", ")": "RPAREN", "+": "PLUS", "-": "MINUS", "*": "STAR", "=": "EQ"}


def lex(src: str) -> List[Token]:
    tokens: List[Token] = []
    i = 0
    while i < len(src):
        c = src[i]
        if c.isspace():
            i += 1
            continue
        if c.isdigit():
            j = i
            while j < len(src) and src[j].isdigit():
                j += 1
            tokens.append(Token("INT", src[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < len(src) and (src[j].isalnum() or src[j] == "_"):
                j += 1
            word = src[i:j]
            if word in KEYWORDS:
                tokens.append(Token(word.upper(), word))
            else:
                tokens.append(Token("IDENT", word))
            i = j
            continue
        if src.startswith("=>", i):
            tokens.append(Token("ARROW", "=>"))
            i += 2
            continue
        if src.startswith("==", i):
            tokens.append(Token("EQEQ", "=="))
            i += 2
            continue
        if c in SINGLE:
            tokens.append(Token(SINGLE[c], c))
            i += 1
            continue
        raise SyntaxError(f"Unexpected character: {c!r}")
    tokens.append(Token("EOF", ""))
    return tokens


# ----------------------------- AST -----------------------------


class Expr:
    pass


@dataclass
class EInt(Expr):
    value: int


@dataclass
class EBool(Expr):
    value: bool


@dataclass
class EVar(Expr):
    name: str


@dataclass
class ELam(Expr):
    param: str
    body: Expr


@dataclass
class EApp(Expr):
    fn: Expr
    arg: Expr


@dataclass
class ELet(Expr):
    name: str
    value: Expr
    body: Expr


@dataclass
class EIf(Expr):
    cond: Expr
    then_branch: Expr
    else_branch: Expr


@dataclass
class EBinOp(Expr):
    op: str
    left: Expr
    right: Expr


# ----------------------------- Parser -----------------------------


class Parser:
    def __init__(self, tokens: List[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def current(self) -> Token:
        return self.tokens[self.pos]

    def eat(self, kind: str) -> Token:
        tok = self.current()
        if tok.kind != kind:
            raise SyntaxError(f"Expected {kind}, got {tok.kind}")
        self.pos += 1
        return tok

    def parse(self) -> Expr:
        expr = self.parse_expr()
        self.eat("EOF")
        return expr

    def parse_expr(self) -> Expr:
        if self.current().kind == "LET":
            self.eat("LET")
            name = self.eat("IDENT").value
            self.eat("EQ")
            value = self.parse_expr()
            self.eat("IN")
            body = self.parse_expr()
            return ELet(name, value, body)
        if self.current().kind == "IF":
            self.eat("IF")
            cond = self.parse_expr()
            self.eat("THEN")
            then_branch = self.parse_expr()
            self.eat("ELSE")
            else_branch = self.parse_expr()
            return EIf(cond, then_branch, else_branch)
        if self.current().kind == "FN":
            self.eat("FN")
            param = self.eat("IDENT").value
            self.eat("ARROW")
            body = self.parse_expr()
            return ELam(param, body)
        return self.parse_eq()

    def parse_eq(self) -> Expr:
        expr = self.parse_add()
        while self.current().kind == "EQEQ":
            op = self.eat("EQEQ").value
            rhs = self.parse_add()
            expr = EBinOp(op, expr, rhs)
        return expr

    def parse_add(self) -> Expr:
        expr = self.parse_mul()
        while self.current().kind in {"PLUS", "MINUS"}:
            op = self.eat(self.current().kind).value
            rhs = self.parse_mul()
            expr = EBinOp(op, expr, rhs)
        return expr

    def parse_mul(self) -> Expr:
        expr = self.parse_app()
        while self.current().kind == "STAR":
            op = self.eat("STAR").value
            rhs = self.parse_app()
            expr = EBinOp(op, expr, rhs)
        return expr

    def parse_app(self) -> Expr:
        expr = self.parse_atom()
        while self.current().kind in {"INT", "TRUE", "FALSE", "IDENT", "LPAREN", "FN"}:
            rhs = self.parse_atom()
            expr = EApp(expr, rhs)
        return expr

    def parse_atom(self) -> Expr:
        tok = self.current()
        if tok.kind == "INT":
            self.eat("INT")
            return EInt(int(tok.value))
        if tok.kind == "TRUE":
            self.eat("TRUE")
            return EBool(True)
        if tok.kind == "FALSE":
            self.eat("FALSE")
            return EBool(False)
        if tok.kind == "IDENT":
            self.eat("IDENT")
            return EVar(tok.value)
        if tok.kind == "LPAREN":
            self.eat("LPAREN")
            expr = self.parse_expr()
            self.eat("RPAREN")
            return expr
        if tok.kind == "FN":
            return self.parse_expr()
        raise SyntaxError(f"Unexpected token: {tok.kind}")


# ----------------------------- HM Types -----------------------------


class Type:
    pass


@dataclass(frozen=True)
class TInt(Type):
    pass


@dataclass(frozen=True)
class TBool(Type):
    pass


@dataclass(frozen=True)
class TVar(Type):
    id: int


@dataclass(frozen=True)
class TFun(Type):
    arg: Type
    ret: Type


@dataclass
class Scheme:
    vars: List[int]
    typ: Type


Subst = Dict[int, Type]
TypeEnv = Dict[str, Scheme]


class InferState:
    def __init__(self) -> None:
        self.next_id = 0

    def fresh(self) -> TVar:
        t = TVar(self.next_id)
        self.next_id += 1
        return t


def ftv_type(t: Type) -> Set[int]:
    if isinstance(t, (TInt, TBool)):
        return set()
    if isinstance(t, TVar):
        return {t.id}
    if isinstance(t, TFun):
        return ftv_type(t.arg) | ftv_type(t.ret)
    raise TypeError("Unknown type node")


def ftv_scheme(s: Scheme) -> Set[int]:
    return ftv_type(s.typ) - set(s.vars)


def ftv_env(env: TypeEnv) -> Set[int]:
    out: Set[int] = set()
    for sch in env.values():
        out |= ftv_scheme(sch)
    return out


def apply_subst_type(s: Subst, t: Type) -> Type:
    if isinstance(t, (TInt, TBool)):
        return t
    if isinstance(t, TVar):
        if t.id in s:
            return apply_subst_type(s, s[t.id])
        return t
    if isinstance(t, TFun):
        return TFun(apply_subst_type(s, t.arg), apply_subst_type(s, t.ret))
    raise TypeError("Unknown type node")


def apply_subst_scheme(s: Subst, sch: Scheme) -> Scheme:
    filtered = {k: v for k, v in s.items() if k not in sch.vars}
    return Scheme(sch.vars, apply_subst_type(filtered, sch.typ))


def apply_subst_env(s: Subst, env: TypeEnv) -> TypeEnv:
    return {k: apply_subst_scheme(s, v) for k, v in env.items()}


def compose(s2: Subst, s1: Subst) -> Subst:
    # compose(s2, s1) means apply s1 then s2
    out = {k: apply_subst_type(s2, v) for k, v in s1.items()}
    out.update(s2)
    return out


def bind(var: TVar, t: Type) -> Subst:
    if t == var:
        return {}
    if var.id in ftv_type(t):
        raise TypeError("Occurs check failed")
    return {var.id: t}


def unify(t1: Type, t2: Type) -> Subst:
    if isinstance(t1, TVar):
        return bind(t1, t2)
    if isinstance(t2, TVar):
        return bind(t2, t1)
    if isinstance(t1, TInt) and isinstance(t2, TInt):
        return {}
    if isinstance(t1, TBool) and isinstance(t2, TBool):
        return {}
    if isinstance(t1, TFun) and isinstance(t2, TFun):
        s1 = unify(t1.arg, t2.arg)
        s2 = unify(apply_subst_type(s1, t1.ret), apply_subst_type(s1, t2.ret))
        return compose(s2, s1)
    raise TypeError(f"Cannot unify {t1} with {t2}")


def generalize(env: TypeEnv, t: Type) -> Scheme:
    vars_ = list(ftv_type(t) - ftv_env(env))
    return Scheme(vars_, t)


def instantiate(state: InferState, sch: Scheme) -> Type:
    mapping: Dict[int, Type] = {v: state.fresh() for v in sch.vars}
    return apply_subst_type(mapping, sch.typ)


def infer(state: InferState, env: TypeEnv, expr: Expr) -> Tuple[Subst, Type]:
    if isinstance(expr, EInt):
        return {}, TInt()
    if isinstance(expr, EBool):
        return {}, TBool()
    if isinstance(expr, EVar):
        if expr.name not in env:
            raise TypeError(f"Unbound variable: {expr.name}")
        return {}, instantiate(state, env[expr.name])
    if isinstance(expr, ELam):
        tv = state.fresh()
        new_env = dict(env)
        new_env[expr.param] = Scheme([], tv)
        s1, t_body = infer(state, new_env, expr.body)
        return s1, TFun(apply_subst_type(s1, tv), t_body)
    if isinstance(expr, EApp):
        s1, t_fn = infer(state, env, expr.fn)
        s2, t_arg = infer(state, apply_subst_env(s1, env), expr.arg)
        tv = state.fresh()
        s3 = unify(apply_subst_type(s2, t_fn), TFun(t_arg, tv))
        s = compose(s3, compose(s2, s1))
        return s, apply_subst_type(s3, tv)
    if isinstance(expr, ELet):
        s1, t1 = infer(state, env, expr.value)
        env1 = apply_subst_env(s1, env)
        sch = generalize(env1, apply_subst_type(s1, t1))
        env2 = dict(env1)
        env2[expr.name] = sch
        s2, t2 = infer(state, env2, expr.body)
        return compose(s2, s1), t2
    if isinstance(expr, EIf):
        s1, t_cond = infer(state, env, expr.cond)
        s_bool = unify(t_cond, TBool())
        s1b = compose(s_bool, s1)
        s2, t_then = infer(state, apply_subst_env(s1b, env), expr.then_branch)
        s3, t_else = infer(state, apply_subst_env(compose(s2, s1b), env), expr.else_branch)
        s4 = unify(apply_subst_type(s3, t_then), t_else)
        s = compose(s4, compose(s3, compose(s2, s1b)))
        return s, apply_subst_type(s4, t_else)
    if isinstance(expr, EBinOp):
        s1, t1 = infer(state, env, expr.left)
        s2, t2 = infer(state, apply_subst_env(s1, env), expr.right)
        s = compose(s2, s1)
        if expr.op in {"+", "-", "*"}:
            s3 = unify(apply_subst_type(s, t1), TInt())
            s4 = unify(apply_subst_type(compose(s3, s), t2), TInt())
            all_s = compose(s4, compose(s3, s))
            return all_s, TInt()
        if expr.op == "==":
            s3 = unify(apply_subst_type(s, t1), apply_subst_type(s, t2))
            return compose(s3, s), TBool()
        raise TypeError(f"Unknown operator: {expr.op}")
    raise TypeError("Unknown expression node")


def type_to_str(t: Type) -> str:
    names = "abcdefghijklmnopqrstuvwxyz"
    mapping: Dict[int, str] = {}
    counter = 0

    def go(tp: Type) -> str:
        nonlocal counter
        if isinstance(tp, TInt):
            return "Int"
        if isinstance(tp, TBool):
            return "Bool"
        if isinstance(tp, TVar):
            if tp.id not in mapping:
                idx = counter
                counter += 1
                label = names[idx] if idx < len(names) else f"t{idx}"
                mapping[tp.id] = "'" + label
            return mapping[tp.id]
        if isinstance(tp, TFun):
            left = go(tp.arg)
            right = go(tp.ret)
            if isinstance(tp.arg, TFun):
                left = f"({left})"
            return f"{left} -> {right}"
        raise TypeError("Unknown type node")

    return go(t)


# ----------------------------- Evaluator -----------------------------


class Value:
    pass


@dataclass
class VInt(Value):
    value: int


@dataclass
class VBool(Value):
    value: bool


@dataclass
class VClosure(Value):
    param: str
    body: Expr
    env: Dict[str, Value]


ValEnv = Dict[str, Value]


def eval_expr(expr: Expr, env: ValEnv) -> Value:
    if isinstance(expr, EInt):
        return VInt(expr.value)
    if isinstance(expr, EBool):
        return VBool(expr.value)
    if isinstance(expr, EVar):
        if expr.name not in env:
            raise RuntimeError(f"Unbound runtime variable: {expr.name}")
        return env[expr.name]
    if isinstance(expr, ELam):
        return VClosure(expr.param, expr.body, dict(env))
    if isinstance(expr, EApp):
        fn = eval_expr(expr.fn, env)
        arg = eval_expr(expr.arg, env)
        if not isinstance(fn, VClosure):
            raise RuntimeError("Attempted to call non-function")
        call_env = dict(fn.env)
        call_env[fn.param] = arg
        return eval_expr(fn.body, call_env)
    if isinstance(expr, ELet):
        val = eval_expr(expr.value, env)
        new_env = dict(env)
        new_env[expr.name] = val
        return eval_expr(expr.body, new_env)
    if isinstance(expr, EIf):
        cond = eval_expr(expr.cond, env)
        if not isinstance(cond, VBool):
            raise RuntimeError("if condition must be Bool")
        return eval_expr(expr.then_branch if cond.value else expr.else_branch, env)
    if isinstance(expr, EBinOp):
        left = eval_expr(expr.left, env)
        right = eval_expr(expr.right, env)
        if expr.op in {"+", "-", "*"}:
            if not isinstance(left, VInt) or not isinstance(right, VInt):
                raise RuntimeError("Arithmetic requires Int")
            if expr.op == "+":
                return VInt(left.value + right.value)
            if expr.op == "-":
                return VInt(left.value - right.value)
            return VInt(left.value * right.value)
        if expr.op == "==":
            if isinstance(left, VInt) and isinstance(right, VInt):
                return VBool(left.value == right.value)
            if isinstance(left, VBool) and isinstance(right, VBool):
                return VBool(left.value == right.value)
            raise RuntimeError("== requires both sides of same primitive type")
        raise RuntimeError(f"Unknown operator: {expr.op}")
    raise RuntimeError("Unknown expression node")


def value_to_str(v: Value) -> str:
    if isinstance(v, VInt):
        return str(v.value)
    if isinstance(v, VBool):
        return "true" if v.value else "false"
    if isinstance(v, VClosure):
        return "<function>"
    raise RuntimeError("Unknown runtime value")


def run_program(source: str) -> None:
    print(f"source: {source}")
    ast = Parser(lex(source)).parse()
    st = InferState()
    subst, typ = infer(st, {}, ast)
    final_type = apply_subst_type(subst, typ)
    result = eval_expr(ast, {})
    print(f"type  : {type_to_str(final_type)}")
    print(f"value : {value_to_str(result)}")
    print("-" * 60)


if __name__ == "__main__":
    programs = [
        "let id = fn x => x in let a = id 42 in let b = id true in if b then a + 1 else 0",
        "let compose = fn f => fn g => fn x => f (g x) in let inc = fn n => n + 1 in let double = fn n => n * 2 in compose inc double 10",
        "let choose = fn c => fn x => fn y => if c then x else y in choose (3 == 3) 100 200",
    ]
    for p in programs:
        run_program(p)
