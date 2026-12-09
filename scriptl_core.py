import ast
import tkinter as tk
from tkinter import messagebox, scrolledtext
from lark import Lark, exceptions
from lark.visitors import Interpreter


# ==========================================
# 1. ПРЕПРОЦЕССОР ОТСТУПОВ (ДЛЯ SCRIPTL++)
# ==========================================

def remove_comments(line):
    """Удаляет комментарии #, не трогая символ внутри строк."""
    in_string = False
    escape_next = False
    result = []
    for char in line:
        if escape_next:
            result.append(char)
            escape_next = False
            continue
        if char == "\\":
            result.append(char)
            escape_next = True
            continue
        if char == '"':
            in_string = not in_string
            result.append(char)
            continue
        if char == "#" and not in_string:
            break
        result.append(char)
    return "".join(result)


def preprocess_indentation(code):
    """Преобразует отступы (кратные 4 пробелам) в маркеры _INDENT и _DEDENT."""
    lines = code.split("\n")
    result = []
    indent_stack = [0]

    for line_num, line in enumerate(lines, 1):
        code_part = remove_comments(line)
        stripped = code_part.strip()

        if not stripped:
            result.append(line)
            continue

        normalized = line.replace("\t", "    ")
        indent = len(normalized) - len(normalized.lstrip(" "))

        if indent % 4 != 0:
            raise IndentationError(
                f"Строка {line_num}: отступ ({indent}) должен быть кратен 4 пробелам."
            )

        current_indent = indent_stack[-1]

        if indent > current_indent:
            indent_stack.append(indent)
            result.append("__SCRIPTL_INDENT__\n" + line)
        elif indent < current_indent:
            dedents = 0
            while len(indent_stack) > 1 and indent_stack[-1] > indent:
                indent_stack.pop()
                dedents += 1
            if indent_stack[-1] != indent:
                raise IndentationError(
                    f"Строка {line_num}: некорректный уровень отступа при возврате из блока."
                )
            result.append("\n".join(["__SCRIPTL_DEDENT__"] * dedents) + "\n" + line)
        else:
            result.append(line)

    while len(indent_stack) > 1:
        indent_stack.pop()
        result.append("__SCRIPTL_DEDENT__")

    return "\n".join(result)


# ==========================================
# 2. ГРАММАТИКА И ИНТЕРПРЕТАТОР SCRIPTL++
# ==========================================

grammar = r"""
    start: statement*

    ?statement: _PRINT expression                                   -> print_stmt
              | _VAR CNAME _EQ expression                          -> var_decl_stmt
              | CNAME _LBRACKET expression _RBRACKET _EQ expression -> index_assign_stmt
              | CNAME _EQ expression                               -> assign_stmt
              | _FUNC CNAME _LPAREN arg_list? _RPAREN _COLON body  -> func_decl
              | _RETURN expression?                                -> return_stmt
              | _IF condition _COLON body _ELSE _COLON body       -> if_else_stmt
              | _IF condition _COLON body                          -> if_stmt
              | _WHILE condition _COLON body                       -> while_stmt
              | _FOR CNAME _EQ expression _TO expression _COLON body -> for_stmt
              | CNAME _LPAREN expr_list? _RPAREN                   -> expr_call_stmt

    body: _INDENT statement+ _DEDENT                                 -> block_body
        | statement                                                  -> single_body

    arg_list: CNAME ("," CNAME)*
    expr_list: expression ("," expression)*

    ?condition: condition _OR and_expr                               -> or_op
              | and_expr

    ?and_expr: and_expr _AND not_expr                                -> and_op
             | not_expr

    ?not_expr: _NOT not_expr                                         -> not_op
             | expression comp_op expression                         -> comp
             | expression                                            -> truthy_expr
             | _LPAREN condition _RPAREN                             -> paren_cond

    ?comp_op: LE | GE | EQ_OP | NE | LT | GT

    LE: "<="
    GE: ">="
    EQ_OP: "=="
    NE: "!="
    LT: "<"
    GT: ">"

    ?expression: expression "+" term -> add
               | expression "-" term -> sub
               | term

    ?term: term "*" factor -> mul
         | term "/" factor -> div
         | term "%" factor -> mod
         | factor

    ?factor: NUMBER                                                -> number
           | ESCAPED_STRING                                        -> string
           | TRUE                                                  -> bool_true
           | FALSE                                                 -> bool_false
           | _LBRACKET expr_list? _RBRACKET                        -> list_literal
           | CNAME _LBRACKET expression _RBRACKET                  -> index_access
           | CNAME _LPAREN expr_list? _RPAREN                      -> func_call
           | "-" factor                                            -> neg
           | "+" factor                                            -> pos
           | _INPUT _LPAREN _RPAREN                                -> input_fn
           | _LPAREN expression _RPAREN
           | CNAME                                                 -> variable

    TRUE: "true"
    FALSE: "false"
    _AND: "and"
    _OR: "or"
    _NOT: "no"

    _VAR: "var"
    _PRINT: "write"
    _FUNC: "func"
    _RETURN: "return"
    _IF: "if"
    _ELSE: "else"
    _WHILE: "as"
    _FOR: "for"
    _TO: "to"
    _INPUT.2: "consol_write"

    _EQ: "="
    _COLON: ":"
    _LPAREN: "("
    _RPAREN: ")"
    _LBRACKET: "["
    _RBRACKET: "]"
    _INDENT: "__SCRIPTL_INDENT__"
    _DEDENT: "__SCRIPTL_DEDENT__"

    COMMENT: /#[^\n]*/

    %import common.CNAME
    %import common.NUMBER
    %import common.ESCAPED_STRING
    %import common.WS
    %ignore WS
    %ignore COMMENT
"""


class StopExecution(Exception):
    pass


class IndentationError(Exception):
    pass


class ReturnException(Exception):
    def __init__(self, value):
        self.value = value


class ScriptlInterpreter(Interpreter):
    BUILTINS = {"len", "append", "pop", "insert", "delete", "type"}
    RESERVED = BUILTINS | {"consol_write"}

    def __init__(self, output_callback, input_callback, max_steps=50000, trace_callback=None):
        self.env = [{}]
        self.output_callback = output_callback
        self.input_callback = input_callback
        self.steps = 0
        self.max_steps = max_steps
        self.trace_callback = trace_callback

    def _tick(self, node_label="stmt", line=None):
        self.steps += 1
        if self.steps > self.max_steps:
            raise StopExecution("Превышен лимит шагов выполнения (возможен бесконечный цикл).")
        if self.trace_callback is not None:
            self.trace_callback(self.steps, node_label, line, self.env)

    def _get_var(self, name):
        for scope in reversed(self.env):
            if name in scope:
                return scope[name]
        raise NameError(f"Переменная или функция '{name}' не найдена.")

    def _set_var(self, name, val):
        for scope in reversed(self.env):
            if name in scope:
                scope[name] = val
                return val
        raise NameError(f"Переменная '{name}' не объявлена. Используйте 'var {name} = ...'")

    def _require_number(self, val, op_name):
        if val is None or isinstance(val, bool) or not isinstance(val, (int, float)):
            raise TypeError(f"Операция '{op_name}' применима только к числам.")

    def _require_numbers(self, v1, v2, op_name):
        self._require_number(v1, op_name)
        self._require_number(v2, op_name)

    def _require_int_index(self, idx):
        if not isinstance(idx, int) or isinstance(idx, bool):
            raise TypeError("Индекс должен быть целым числом.")
        return idx

    def _require_list(self, val, func_name):
        if not isinstance(val, list):
            raise TypeError(f"Аргумент {func_name}() должен быть списком.")
        return val

    def start(self, tree):
        for child in tree.children:
            self._tick("start_stmt", getattr(getattr(child, "meta", None), "line", None))
            try:
                self.visit(child)
            except ReturnException:
                raise SyntaxError("'return' можно использовать только внутри функции.")

    def expr_call_stmt(self, tree):
        self._tick("expr_call", getattr(getattr(tree, "meta", None), "line", None))
        name = str(tree.children[0])
        args = self.visit(tree.children[1]) if len(tree.children) == 2 else []
        return self._invoke_function(name, args)

    def print_stmt(self, tree):
        self._tick("write", getattr(getattr(tree, "meta", None), "line", None))
        val = self.visit(tree.children[0])
        if isinstance(val, bool):
            self.output_callback("true" if val else "false")
        elif val is None:
            self.output_callback("null")
        elif isinstance(val, list):
            self.output_callback(self._format_list(val))
        else:
            self.output_callback(str(val))

    def _format_list(self, lst, depth=0):
        if depth > 4:
            return "[...]"
        items = []
        for item in lst:
            if isinstance(item, bool):
                items.append("true" if item else "false")
            elif item is None:
                items.append("null")
            elif isinstance(item, list):
                items.append(self._format_list(item, depth + 1))
            elif isinstance(item, str):
                items.append(f'"{item}"')
            else:
                items.append(str(item))
        return "[" + ", ".join(items) + "]"

    def var_decl_stmt(self, tree):
        self._tick("var_decl", getattr(getattr(tree, "meta", None), "line", None))
        var_name = str(tree.children[0])
        if var_name in self.RESERVED:
            raise NameError(f"Имя '{var_name}' зарезервировано.")
        if var_name in self.env[-1]:
            raise NameError(f"Переменная '{var_name}' уже объявлена в этой области.")
        val = self.visit(tree.children[1])
        self.env[-1][var_name] = val
        return val

    def assign_stmt(self, tree):
        self._tick("assign", getattr(getattr(tree, "meta", None), "line", None))
        var_name = str(tree.children[0])
        val = self.visit(tree.children[1])
        return self._set_var(var_name, val)

    def index_assign_stmt(self, tree):
        self._tick("index_assign", getattr(getattr(tree, "meta", None), "line", None))
        var_name = str(tree.children[0])
        idx = self._require_int_index(self.visit(tree.children[1]))
        val = self.visit(tree.children[2])
        arr = self._get_var(var_name)
        if not isinstance(arr, list):
            raise TypeError(f"Переменная '{var_name}' не является списком.")
        if idx < 0 or idx >= len(arr):
            raise IndexError(f"Индекс {idx} вне границ списка (длина {len(arr)}).")
        arr[idx] = val
        return val

    def block_body(self, tree):
        for stmt in tree.children:
            self._tick("block_stmt", getattr(getattr(stmt, "meta", None), "line", None))
            self.visit(stmt)

    def single_body(self, tree):
        self._tick("single_stmt", getattr(getattr(tree, "meta", None), "line", None))
        self.visit(tree.children[0])

    def func_decl(self, tree):
        name = str(tree.children[0])
        if name in self.RESERVED:
            raise NameError(f"Нельзя переопределить встроенное имя '{name}'.")
        if len(tree.children) == 3:
            params = self.visit(tree.children[1])
            body = tree.children[2]
        else:
            params = []
            body = tree.children[1]
        self.env[-1][name] = {"type": "func", "params": params, "body": body}

    def func_call(self, tree):
        self._tick("func_call", getattr(getattr(tree, "meta", None), "line", None))
        name = str(tree.children[0])
        args = self.visit(tree.children[1]) if len(tree.children) == 2 else []
        return self._invoke_function(name, args)

    def _invoke_function(self, name, args):
        if name in self.BUILTINS:
            return self._call_builtin(name, args)
        func_def = self._get_var(name)
        if not isinstance(func_def, dict) or func_def.get("type") != "func":
            raise TypeError(f"'{name}' не является функцией.")
        if len(args) != len(func_def["params"]):
            raise TypeError(f"Функция '{name}' ожидает {len(func_def['params'])} аргументов, получено {len(args)}.")
        self.env.append(dict(zip(func_def["params"], args)))
        try:
            self.visit(func_def["body"])
            return None
        except ReturnException as e:
            return e.value
        finally:
            self.env.pop()

    def _call_builtin(self, name, args):
        if name == "len":
            if len(args) != 1:
                raise TypeError("len() принимает 1 аргумент.")
            if isinstance(args[0], (list, str)):
                return len(args[0])
            raise TypeError("len() работает только со списками и строками.")
        if name == "append":
            if len(args) != 2:
                raise TypeError("append() принимает 2 аргумента.")
            lst = self._require_list(args[0], "append")
            lst.append(args[1])
            return None
        if name == "pop":
            if len(args) != 1:
                raise TypeError("pop() принимает 1 аргумент.")
            lst = self._require_list(args[0], "pop")
            if not lst:
                raise IndexError("pop() из пустого списка.")
            return lst.pop()
        if name == "insert":
            if len(args) != 3:
                raise TypeError("insert() принимает 3 аргумента.")
            lst = self._require_list(args[0], "insert")
            idx = self._require_int_index(args[1])
            if idx < 0 or idx > len(lst):
                raise IndexError(f"Индекс {idx} вне границ для insert.")
            lst.insert(idx, args[2])
            return None
        if name == "delete":
            if len(args) != 2:
                raise TypeError("delete() принимает 2 аргумента.")
            lst = self._require_list(args[0], "delete")
            idx = self._require_int_index(args[1])
            if idx < 0 or idx >= len(lst):
                raise IndexError(f"Индекс {idx} вне границ списка.")
            return lst.pop(idx)
        if name == "type":
            if len(args) != 1:
                raise TypeError("type() принимает 1 аргумент.")
            arg = args[0]
            if isinstance(arg, bool): return "bool"
            if isinstance(arg, int): return "int"
            if isinstance(arg, float): return "float"
            if isinstance(arg, str): return "str"
            if isinstance(arg, list): return "list"
            if arg is None: return "null"
            return "unknown"
        raise NameError(f"Неизвестная функция '{name}'.")

    def return_stmt(self, tree):
        self._tick("return", getattr(getattr(tree, "meta", None), "line", None))
        val = self.visit(tree.children[0]) if tree.children else None
        raise ReturnException(val)

    def arg_list(self, tree):
        return [str(child) for child in tree.children]

    def expr_list(self, tree):
        return [self.visit(child) for child in tree.children]

    def list_literal(self, tree):
        return self.visit(tree.children[0]) if tree.children else []

    def index_access(self, tree):
        arr = self.visit(tree.children[0])
        idx = self._require_int_index(self.visit(tree.children[1]))
        if not isinstance(arr, list):
            raise TypeError("Обращение по индексу возможно только к списку.")
        if idx < 0 or idx >= len(arr):
            raise IndexError(f"Индекс {idx} вне границ списка.")
        return arr[idx]

    def if_stmt(self, tree):
        self._tick("if", getattr(getattr(tree, "meta", None), "line", None))
        if self.visit(tree.children[0]):
            self.visit(tree.children[1])

    def if_else_stmt(self, tree):
        self._tick("if_else", getattr(getattr(tree, "meta", None), "line", None))
        if self.visit(tree.children[0]):
            self.visit(tree.children[1])
        else:
            self.visit(tree.children[2])

    def while_stmt(self, tree):
        cond_node = tree.children[0]
        body_node = tree.children[1]
        while self.visit(cond_node):
            self._tick("as_loop", getattr(getattr(tree, "meta", None), "line", None))
            self.visit(body_node)

    def for_stmt(self, tree):
        var_name = str(tree.children[0])
        start_val = self.visit(tree.children[1])
        end_val = self.visit(tree.children[2])
        body_node = tree.children[3]
        self._require_numbers(start_val, end_val, "for")

        self.env.append({})
        try:
            current_val = start_val
            while current_val <= end_val:
                self._tick("for_loop", getattr(getattr(tree, "meta", None), "line", None))
                self.env[-1][var_name] = current_val
                self.visit(body_node)
                current_val += 1
        finally:
            self.env.pop()

    def add(self, tree):
        v1 = self.visit(tree.children[0])
        v2 = self.visit(tree.children[1])
        if v1 is None or v2 is None:
            raise TypeError("Операция '+' не применима к null.")
        if isinstance(v1, bool) or isinstance(v2, bool):
            raise TypeError("Оператор '+' не поддерживается для bool.")
        if isinstance(v1, list) or isinstance(v2, list):
            raise TypeError("Оператор '+' не поддерживается для списков. Используйте append().")
        if isinstance(v1, str) or isinstance(v2, str):
            return str(v1) + str(v2)
        self._require_numbers(v1, v2, "+")
        return v1 + v2

    def sub(self, tree):
        v1, v2 = self.visit(tree.children[0]), self.visit(tree.children[1])
        self._require_numbers(v1, v2, "-")
        return v1 - v2

    def mul(self, tree):
        v1, v2 = self.visit(tree.children[0]), self.visit(tree.children[1])
        self._require_numbers(v1, v2, "*")
        return v1 * v2

    def div(self, tree):
        v1, v2 = self.visit(tree.children[0]), self.visit(tree.children[1])
        self._require_numbers(v1, v2, "/")
        if v2 == 0:
            raise ZeroDivisionError("Деление на ноль.")
        return v1 / v2

    def mod(self, tree):
        v1, v2 = self.visit(tree.children[0]), self.visit(tree.children[1])
        self._require_numbers(v1, v2, "%")
        if v2 == 0:
            raise ZeroDivisionError("Остаток от деления на ноль.")
        return v1 % v2

    def number(self, tree):
        s = str(tree.children[0])
        return float(s) if "." in s else int(s)

    def string(self, tree):
        return ast.literal_eval(str(tree.children[0]))

    def bool_true(self, tree):
        return True

    def bool_false(self, tree):
        return False

    def variable(self, tree):
        return self._get_var(str(tree.children[0]))

    def pos(self, tree):
        val = self.visit(tree.children[0])
        self._require_number(val, "+")
        return +val

    def neg(self, tree):
        val = self.visit(tree.children[0])
        self._require_number(val, "-")
        return -val

    def input_fn(self, tree):
        self._tick("consol_write", getattr(getattr(tree, "meta", None), "line", None))
        val = self.input_callback()
        if val is None:
            raise StopExecution("Не переданы входные данные для consol_write().")
        val = str(val).strip()
        lower_val = val.lower()
        if lower_val in ("true", "истина", "да"):
            return True
        if lower_val in ("false", "ложь", "нет"):
            return False
        try:
            return float(val) if "." in val else int(val)
        except ValueError:
            return val

    def comp(self, tree):
        left = self.visit(tree.children[0])
        op_token = tree.children[1]
        op = op_token.value if hasattr(op_token, "value") else str(op_token)
        right = self.visit(tree.children[2])
        ops = {
            "==": lambda a, b: a == b,
            "!=": lambda a, b: a != b,
            "<": lambda a, b: a < b,
            ">": lambda a, b: a > b,
            "<=": lambda a, b: a <= b,
            ">=": lambda a, b: a >= b,
        }
        return ops[op](left, right) if op in ops else False

    def truthy_expr(self, tree):
        return bool(self.visit(tree.children[0]))

    def paren_cond(self, tree):
        return self.visit(tree.children[0])

    def and_op(self, tree):
        return bool(self.visit(tree.children[0])) and bool(self.visit(tree.children[1]))

    def or_op(self, tree):
        return bool(self.visit(tree.children[0])) or bool(self.visit(tree.children[1]))

    def not_op(self, tree):
        return not bool(self.visit(tree.children[0]))


PARSER = Lark(grammar, parser="lalr", propagate_positions=True)


def _snapshot_env(env):
    """Создаёт безопасный читаемый снимок стека областей видимости для отладчика."""
    frames = []
    for idx, scope in enumerate(env):
        items = {}
        for k, v in scope.items():
            if isinstance(v, dict) and v.get("type") == "func":
                params = ", ".join(v.get("params", []))
                items[k] = f"<func({params})>"
            else:
                items[k] = repr(v)
        frames.append((idx, items))
    return frames


def run_scriptl(code, inputs=None, debug=False):
    """
    Запускает код Scriptl++ и возвращает:
    (список строк вывода, текст ошибки или None, debug_report).
    """
    outputs = []
    traces = []
    last_frames = []
    inp_iter = iter(inputs or [])

    def _inp():
        try:
            return next(inp_iter)
        except StopIteration:
            return None

    def _trace(step_num, label, line, env):
        nonlocal last_frames
        last_frames = _snapshot_env(env)
        if debug:
            top_vars = last_frames[-1][1] if last_frames else {}
            traces.append(
                f"#{step_num:03d} [{label}] depth={len(last_frames)} vars={top_vars}"
            )

    report = {
        "preprocessed": None,
        "ast_pretty": None,
        "steps_count": 0,
        "traces": traces,
        "final_frames": [],
    }

    try:
        processed = preprocess_indentation(code)
        report["preprocessed"] = processed
        tree = PARSER.parse(processed)
        if debug:
            report["ast_pretty"] = tree.pretty()
        interp = ScriptlInterpreter(
            output_callback=outputs.append,
            input_callback=_inp,
            trace_callback=_trace if debug else None,
        )
        interp.visit(tree)
        report["steps_count"] = interp.steps
        report["final_frames"] = _snapshot_env(interp.env)
        return outputs, None, report
    except IndentationError as e:
        report["final_frames"] = last_frames
        return outputs, f"Ошибка отступа: {e}", report
    except exceptions.UnexpectedCharacters as e:
        report["final_frames"] = last_frames
        return outputs, f"Синтаксическая ошибка: символ '{e.char}' (строка {e.line})", report
    except exceptions.UnexpectedToken as e:
        report["final_frames"] = last_frames
        tok = e.token.value if e.token else "EOF"
        return outputs, f"Синтаксическая ошибка около '{tok}' (строка {e.line})", report
    except exceptions.UnexpectedEOF:
        report["final_frames"] = last_frames
        return outputs, "Неожиданный конец программы. Проверьте двоеточия и отступы.", report
    except (StopExecution, NameError, TypeError, ZeroDivisionError, SyntaxError, IndexError) as e:
        report["final_frames"] = last_frames
        return outputs, str(e), report
    except Exception as e:
        report["final_frames"] = last_frames
        return outputs, f"Ошибка выполнения: {e}", report
