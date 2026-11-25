import re
import ast
import threading
import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox
from lark import Lark, exceptions
from lark.visitors import Interpreter


# ==========================================
# 1. ПРЕПРОЦЕССОР ОТСТУПОВ
# ==========================================

def remove_comments(line):
    """Удаляет комментарии, но не трогает # внутри строк."""
    in_string = False
    escape_next = False
    result = []
    for char in line:
        if escape_next:
            result.append(char)
            escape_next = False
            continue
        if char == '\\':
            result.append(char)
            escape_next = True
            continue
        if char == '"':
            in_string = not in_string
            result.append(char)
            continue
        if char == '#' and not in_string:
            break
        result.append(char)
    return ''.join(result)


def preprocess_indentation(code):
    """Преобразует отступы в специальные маркеры _INDENT и _DEDENT."""
    lines = code.split('\n')
    result = []
    indent_stack = [0]

    for line_num, line in enumerate(lines, 1):
        code_part = remove_comments(line)
        stripped = code_part.lstrip()

        if not stripped:
            result.append(line)
            continue

        normalized = line.replace('\t', '    ')
        indent = len(normalized) - len(normalized.lstrip())

        current_indent = indent_stack[-1]

        if indent > current_indent:
            indent_stack.append(indent)
            result.append('__SCRIPTL_INDENT__\n' + line)
        elif indent < current_indent:
            dedents = 0
            while len(indent_stack) > 1 and indent_stack[-1] > indent:
                indent_stack.pop()
                dedents += 1
            if indent_stack[-1] != indent:
                raise IndentationError(
                    f"Строка {line_num}: некорректный уровень отступа. Ожидался отступ, кратный 4 пробелам.")
            result.append('\n'.join(['__SCRIPTL_DEDENT__'] * dedents) + '\n' + line)
        else:
            result.append(line)

    while len(indent_stack) > 1:
        indent_stack.pop()
        result.append('__SCRIPTL_DEDENT__')

    return '\n'.join(result)


# ==========================================
# 2. ГРАММАТИКА И ИНТЕРПРЕТАТОР ЯЗЫКА
# ==========================================

grammar = r"""
    start: statement*

    ?statement: _PRINT expression                     -> print_stmt
              | _VAR CNAME _EQ expression            -> var_decl_stmt
              | CNAME _LBRACKET expression _RBRACKET _EQ expression -> index_assign_stmt
              | CNAME _EQ expression                 -> assign_stmt
              | _FUNC CNAME _LPAREN arg_list? _RPAREN _COLON body -> func_decl
              | _RETURN expression?                  -> return_stmt
              | _IF condition _COLON body _ELSE _COLON body -> if_else_stmt
              | _IF condition _COLON body            -> if_stmt
              | _WHILE condition _COLON body         -> while_stmt
              | _FOR CNAME _EQ expression _TO expression _COLON body -> for_stmt

    body: _INDENT statement+ _DEDENT                 -> block_body
        | statement                                  -> single_body

    arg_list: CNAME ("," CNAME)*
    expr_list: expression ("," expression)*

    ?condition: condition _OR and_expr               -> or_op
              | and_expr

    ?and_expr: and_expr _AND not_expr                -> and_op
             | not_expr

    ?not_expr: _NOT not_expr                         -> not_op
             | expression comp_op expression         -> comp
             | expression                            -> truthy_expr
             | _LPAREN condition _RPAREN             -> paren_cond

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

    ?factor: NUMBER                              -> number
           | ESCAPED_STRING                      -> string
           | TRUE                                -> bool_true
           | FALSE                               -> bool_false
           | _LBRACKET expr_list? _RBRACKET      -> list_literal
           | CNAME _LBRACKET expression _RBRACKET -> index_access
           | CNAME _LPAREN expr_list? _RPAREN    -> func_call
           | "-" factor                          -> neg
           | _INPUT _LPAREN _RPAREN              -> input_fn
           | _LPAREN expression _RPAREN
           | CNAME                               -> variable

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


class GUIInterpreter(Interpreter):
    BUILTINS = {"len", "append", "pop", "insert", "delete", "type", "consol_write"}

    def __init__(self, output_callback, input_callback, stop_event):
        self.env = [{}]
        self.output_callback = output_callback
        self.input_callback = input_callback
        self.stop_event = stop_event

    def _check_stop(self):
        if self.stop_event.is_set():
            raise StopExecution("Выполнение прервано пользователем.")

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

    def start(self, tree):
        for child in tree.children:
            self._check_stop()
            try:
                self.visit(child)
            except ReturnException:
                raise SyntaxError("'return' можно использовать только внутри функции.")

    def print_stmt(self, tree):
        self._check_stop()
        val = self.visit(tree.children[0])
        if isinstance(val, bool):
            self.output_callback("true" if val else "false")
        elif val is None:
            self.output_callback("null")
        elif isinstance(val, list):
            self.output_callback(self._format_list(val))
        else:
            self.output_callback(str(val))

    def _format_list(self, lst, depth=0, max_items=15):
        """Рекурсивное форматирование списка для вывода."""
        if depth > 5:
            return "[...]"

        items = []
        display_count = min(len(lst), max_items)

        for i in range(display_count):
            item = lst[i]
            if isinstance(item, bool):
                items.append("true" if item else "false")
            elif item is None:
                items.append("null")
            elif isinstance(item, list):
                items.append(self._format_list(item, depth + 1, max_items))
            elif isinstance(item, str):
                items.append(f'"{item}"')
            else:
                items.append(str(item))

        if len(lst) > max_items:
            items.append("...")

        return "[" + ", ".join(items) + "]"

    def var_decl_stmt(self, tree):
        self._check_stop()
        var_name = str(tree.children[0])
        if var_name in self.BUILTINS:
            raise NameError(f"Нельзя использовать встроенное имя '{var_name}' для переменной.")
        if var_name in self.env[-1]:
            raise NameError(f"Переменная '{var_name}' уже объявлена в этой области.")
        val = self.visit(tree.children[1])
        self.env[-1][var_name] = val
        return val

    def assign_stmt(self, tree):
        self._check_stop()
        var_name = str(tree.children[0])
        val = self.visit(tree.children[1])
        return self._set_var(var_name, val)

    def index_assign_stmt(self, tree):
        self._check_stop()
        var_name = str(tree.children[0])
        idx = self.visit(tree.children[1])
        val = self.visit(tree.children[2])

        arr = None
        for scope in reversed(self.env):
            if var_name in scope:
                arr = scope[var_name]
                break

        if arr is None:
            raise NameError(f"Переменная '{var_name}' не найдена.")
        if not isinstance(arr, list):
            raise TypeError(f"Переменная '{var_name}' не является списком.")
        if not isinstance(idx, int) or isinstance(idx, bool):
            raise TypeError("Индекс должен быть целым числом.")
        if idx < 0 or idx >= len(arr):
            raise IndexError(f"Индекс {idx} вне границ списка (длина {len(arr)}).")

        arr[idx] = val
        return val

    def block_body(self, tree):
        for stmt in tree.children:
            self._check_stop()
            self.visit(stmt)

    def single_body(self, tree):
        self._check_stop()
        self.visit(tree.children[0])

    def func_decl(self, tree):
        name = str(tree.children[0])
        if name in self.BUILTINS:
            raise NameError(f"Нельзя переопределить встроенную функцию '{name}'.")

        if len(tree.children) == 3:
            params = self.visit(tree.children[1])
            body = tree.children[2]
        else:
            params = []
            body = tree.children[1]

        self.env[-1][name] = {'type': 'func', 'params': params, 'body': body}

    def func_call(self, tree):
        self._check_stop()
        name = str(tree.children[0])
        if len(tree.children) == 2:
            args = self.visit(tree.children[1])
        else:
            args = []

        if name in self.BUILTINS:
            return self._call_builtin(name, args)

        func_def = self._get_var(name)
        if not isinstance(func_def, dict) or func_def.get('type') != 'func':
            raise TypeError(f"'{name}' не является функцией.")

        if len(args) != len(func_def['params']):
            raise TypeError(f"Функция '{name}' ожидает {len(func_def['params'])} аргументов, получено {len(args)}.")

        new_scope = {}
        for param, arg_val in zip(func_def['params'], args):
            new_scope[param] = arg_val

        self.env.append(new_scope)
        try:
            self.visit(func_def['body'])
            return None
        except ReturnException as e:
            return e.value
        finally:
            self.env.pop()

    def _call_builtin(self, name, args):
        """Логика встроенных функций."""
        if name == "len":
            if len(args) != 1:
                raise TypeError("len() принимает 1 аргумент.")
            arg = args[0]
            if isinstance(arg, (list, str)):
                return len(arg)
            raise TypeError("len() работает только со списками и строками.")

        if name == "append":
            if len(args) != 2:
                raise TypeError("append() принимает 2 аргумента: список и значение.")
            if not isinstance(args[0], list):
                raise TypeError("Первый аргумент append() должен быть списком.")
            args[0].append(args[1])
            return None

        if name == "pop":
            if len(args) != 1:
                raise TypeError("pop() принимает 1 аргумент: список.")
            if not isinstance(args[0], list):
                raise TypeError("Аргумент pop() должен быть списком.")
            if len(args[0]) == 0:
                raise IndexError("pop() из пустого списка.")
            return args[0].pop()

        if name == "insert":
            if len(args) != 3:
                raise TypeError("insert() принимает 3 аргумента: список, индекс, значение.")
            if not isinstance(args[0], list):
                raise TypeError("Первый аргумент insert() должен быть списком.")
            if not isinstance(args[1], int) or isinstance(args[1], bool):
                raise TypeError("Индекс должен быть целым числом.")
            idx = args[1]
            if idx < 0 or idx > len(args[0]):
                raise IndexError(f"Индекс {idx} вне границ для insert (допустимо 0..{len(args[0])}).")
            args[0].insert(idx, args[2])
            return None

        if name == "delete":
            if len(args) != 2:
                raise TypeError("delete() принимает 2 аргумента: список и индекс.")
            if not isinstance(args[0], list):
                raise TypeError("Первый аргумент delete() должен быть списком.")
            if not isinstance(args[1], int) or isinstance(args[1], bool):
                raise TypeError("Индекс должен быть целым числом.")
            idx = args[1]
            if idx < 0 or idx >= len(args[0]):
                raise IndexError(f"Индекс {idx} вне границ списка (длина {len(args[0])}).")
            return args[0].pop(idx)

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

        if name == "consol_write":
            raise NameError("Ошибка вызова встроенной функции ввода.")

        raise NameError(f"Неизвестная встроенная функция '{name}'.")

    def return_stmt(self, tree):
        self._check_stop()
        val = self.visit(tree.children[0]) if tree.children else None
        raise ReturnException(val)

    def arg_list(self, tree):
        return [str(child) for child in tree.children]

    def expr_list(self, tree):
        return [self.visit(child) for child in tree.children]

    def list_literal(self, tree):
        if tree.children:
            return self.visit(tree.children[0])
        return []

    def index_access(self, tree):
        arr = self.visit(tree.children[0])
        idx = self.visit(tree.children[1])
        if not isinstance(arr, list):
            raise TypeError("Обращение по индексу возможно только к списку.")
        if not isinstance(idx, int) or isinstance(idx, bool):
            raise TypeError("Индекс должен быть целым числом.")
        if idx < 0 or idx >= len(arr):
            raise IndexError(f"Индекс {idx} вне границ списка (длина {len(arr)}).")
        return arr[idx]

    def if_stmt(self, tree):
        self._check_stop()
        cond = self.visit(tree.children[0])
        if cond:
            self.visit(tree.children[1])

    def if_else_stmt(self, tree):
        self._check_stop()
        cond = self.visit(tree.children[0])
        if cond:
            self.visit(tree.children[1])
        else:
            self.visit(tree.children[2])

    def while_stmt(self, tree):
        cond_node = tree.children[0]
        body_node = tree.children[1]
        while self.visit(cond_node):
            self._check_stop()
            self.visit(body_node)

    def for_stmt(self, tree):
        var_name = str(tree.children[0])
        start_val = self.visit(tree.children[1])
        end_val = self.visit(tree.children[2])
        body_node = tree.children[3]

        if not isinstance(start_val, (int, float)) or not isinstance(end_val, (int, float)):
            raise TypeError("Границы цикла 'for' должны быть числами.")

        self.env[-1][var_name] = start_val
        current_val = start_val
        while current_val <= end_val:
            self._check_stop()
            self.env[-1][var_name] = current_val
            self.visit(body_node)
            current_val += 1

    def add(self, tree):
        v1 = self.visit(tree.children[0])
        v2 = self.visit(tree.children[1])
        if v1 is None or v2 is None:
            raise TypeError("Операция не может быть выполнена с значением null/None.")
        if isinstance(v1, bool) or isinstance(v2, bool):
            raise TypeError("Оператор '+' не поддерживается для логического типа (bool).")
        if isinstance(v1, list) or isinstance(v2, list):
            raise TypeError(
                "Оператор '+' не поддерживается для списков. Используйте append() для добавления элементов.")
        if isinstance(v1, str) or isinstance(v2, str):
            return str(v1) + str(v2)
        if type(v1) is not type(v2) and not (isinstance(v1, (int, float)) and isinstance(v2, (int, float))):
            raise TypeError(f"Нельзя сложить типы '{type(v1).__name__}' и '{type(v2).__name__}'.")
        return v1 + v2

    def sub(self, tree):
        v1 = self.visit(tree.children[0])
        v2 = self.visit(tree.children[1])
        if v1 is None or v2 is None: raise TypeError("Операция с null.")
        if not (isinstance(v1, (int, float)) and isinstance(v2, (int, float))) or isinstance(v1, bool) or isinstance(v2,
                                                                                                                     bool):
            raise TypeError("Операция вычитания поддерживается только для чисел.")
        return v1 - v2

    def mul(self, tree):
        v1 = self.visit(tree.children[0])
        v2 = self.visit(tree.children[1])
        if v1 is None or v2 is None: raise TypeError("Операция с null.")
        if not (isinstance(v1, (int, float)) and isinstance(v2, (int, float))) or isinstance(v1, bool) or isinstance(v2,
                                                                                                                     bool):
            raise TypeError("Операция умножения поддерживается только для чисел.")
        return v1 * v2

    def div(self, tree):
        v1 = self.visit(tree.children[0])
        v2 = self.visit(tree.children[1])
        if v1 is None or v2 is None: raise TypeError("Операция с null.")
        if not (isinstance(v1, (int, float)) and isinstance(v2, (int, float))) or isinstance(v1, bool) or isinstance(v2,
                                                                                                                     bool):
            raise TypeError("Операция деления поддерживается только для чисел.")
        if v2 == 0:
            raise ZeroDivisionError("Ошибка: деление на ноль.")
        return v1 / v2

    def mod(self, tree):
        v1 = self.visit(tree.children[0])
        v2 = self.visit(tree.children[1])
        if v1 is None or v2 is None: raise TypeError("Операция с null.")
        if not (isinstance(v1, (int, float)) and isinstance(v2, (int, float))) or isinstance(v1, bool) or isinstance(v2,
                                                                                                                     bool):
            raise TypeError("Ошибка: операция взятия остатка поддерживается только для чисел.")
        if v2 == 0:
            raise ZeroDivisionError("Ошибка: деление на ноль при вычислении остатка.")
        return v1 % v2

    def number(self, tree):
        s = str(tree.children[0])
        return float(s) if "." in s else int(s)

    def string(self, tree):
        raw_str = str(tree.children[0])
        return ast.literal_eval(raw_str)

    def bool_true(self, tree):
        return True

    def bool_false(self, tree):
        return False

    def variable(self, tree):
        name = str(tree.children[0])
        return self._get_var(name)

    def neg(self, tree):
        val = self.visit(tree.children[0])
        if val is None: raise TypeError("Операция с null.")
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            raise TypeError("Унарный минус применим только к числам.")
        return -val

    def input_fn(self, tree):
        self._check_stop()
        val = self.input_callback()
        self._check_stop()
        val = val.strip()
        lower_val = val.lower()
        if lower_val in ("true", "истина", "да"): return True
        if lower_val in ("false", "ложь", "нет"): return False
        try:
            return float(val) if "." in val else int(val)
        except ValueError:
            return val

    def comp(self, tree):
        left = self.visit(tree.children[0])
        op_token = tree.children[1]
        op = op_token.value if hasattr(op_token, 'value') else str(op_token)
        right = self.visit(tree.children[2])

        if op == "==":
            return left == right
        elif op == "!=":
            return left != right
        elif op == "<":
            return left < right
        elif op == ">":
            return left > right
        elif op == "<=":
            return left <= right
        elif op == ">=":
            return left >= right
        return False

    def truthy_expr(self, tree):
        return bool(self.visit(tree.children[0]))

    def paren_cond(self, tree):
        return self.visit(tree.children[0])

    def and_op(self, tree):
        if not bool(self.visit(tree.children[0])):
            return False
        return bool(self.visit(tree.children[1]))

    def or_op(self, tree):
        if bool(self.visit(tree.children[0])):
            return True
        return bool(self.visit(tree.children[1]))

    def not_op(self, tree):
        return not bool(self.visit(tree.children[0]))


# ==========================================
# 3. ГРАФИЧЕСКИЙ РЕДАКТОР (IDE) НА TKINTER
# ==========================================

class CustomLanguageIDE:
    def __init__(self, root):
        self.root = root
        self.root.title("Scriptl++ IDE — Редактор кода")
        self.root.geometry("1000x720")
        self.root.configure(bg="#1e1e1e")

        self.current_file = None
        self.parser = Lark(grammar, parser='lalr')
        self.stop_event = threading.Event()
        self.input_event = threading.Event()
        self.user_input_value = ""
        self.is_running = False
        self.waiting_input = False
        self.input_start_idx = "1.0"

        self._setup_colors()
        self._build_menu()
        self._build_toolbar()
        self._build_workspace()
        self._bind_shortcuts()

        self._on_text_change()
        self.editor.focus_set()

    def _setup_colors(self):
        self.colors = {
            "bg_dark": "#1e1e1e", "bg_panel": "#252526", "bg_toolbar": "#2d2d30",
            "fg_text": "#d4d4d4", "fg_muted": "#858585", "accent": "#007acc",
            "run_btn": "#2ea043", "stop_btn": "#da3633", "kw_control": "#c586c0",
            "kw_decl": "#569cd6", "kw_builtin": "#dcdcaa", "kw_logic": "#4fc1ff",
            "kw_func": "#dcdcaa", "string": "#ce9178", "number": "#b5cea8",
            "comment": "#6a9955", "err_text": "#f48771", "sys_text": "#4ec9b0",
        }

    def _build_menu(self):
        menubar = tk.Menu(self.root, bg=self.colors["bg_panel"], fg=self.colors["fg_text"])

        file_menu = tk.Menu(menubar, tearoff=0, bg=self.colors["bg_panel"], fg=self.colors["fg_text"])
        file_menu.add_command(label="Новый файл .scriptl++", command=self.new_file, accelerator="Ctrl+N")
        file_menu.add_command(label="Открыть .scriptl++...", command=self.open_file, accelerator="Ctrl+O")
        file_menu.add_command(label="Сохранить", command=self.save_file, accelerator="Ctrl+S")
        file_menu.add_command(label="Сохранить как...", command=self.save_file_as)
        file_menu.add_separator()
        file_menu.add_command(label="Выход", command=self.root.quit)
        menubar.add_cascade(label="Файл", menu=file_menu)

        edit_menu = tk.Menu(menubar, tearoff=0, bg=self.colors["bg_panel"], fg=self.colors["fg_text"])
        edit_menu.add_command(label="Отменить", command=self.undo_action, accelerator="Ctrl+Z")
        edit_menu.add_command(label="Вернуть", command=self.redo_action, accelerator="Ctrl+Y")
        edit_menu.add_separator()
        edit_menu.add_command(label="Вырезать", command=self.cut_text, accelerator="Ctrl+X")
        edit_menu.add_command(label="Копировать", command=self.copy_text, accelerator="Ctrl+C")
        edit_menu.add_command(label="Вставить", command=self.paste_text, accelerator="Ctrl+V")
        edit_menu.add_separator()
        edit_menu.add_command(label="Выделить всё", command=self.select_all, accelerator="Ctrl+A")
        menubar.add_cascade(label="Редактирование", menu=edit_menu)

        run_menu = tk.Menu(menubar, tearoff=0, bg=self.colors["bg_panel"], fg=self.colors["fg_text"])
        run_menu.add_command(label="Запустить код", command=self.run_script, accelerator="F5")
        run_menu.add_command(label="Остановить выполнение", command=self.stop_script)
        run_menu.add_command(label="Очистить консоль", command=self.clear_console)
        menubar.add_cascade(label="Выполнение", menu=run_menu)

        help_menu = tk.Menu(menubar, tearoff=0, bg=self.colors["bg_panel"], fg=self.colors["fg_text"])
        help_menu.add_command(label="Документация по языку", command=self.show_documentation, accelerator="F1")
        help_menu.add_command(label="О программе", command=self.show_about)
        menubar.add_cascade(label="Справка", menu=help_menu)

        self.root.bind("<F1>", lambda e: self.show_documentation())
        self.root.config(menu=menubar)

    def _build_toolbar(self):
        toolbar = tk.Frame(self.root, bg=self.colors["bg_toolbar"], height=42, padx=10, pady=6)
        toolbar.pack(side=tk.TOP, fill=tk.X)
        self.btn_run = tk.Button(toolbar, text="▶ Запустить (F5)", command=self.run_script, bg=self.colors["run_btn"],
                                 fg="white", font=("Segoe UI", 10, "bold"), relief=tk.FLAT, padx=12, pady=3,
                                 cursor="hand2")
        self.btn_run.pack(side=tk.LEFT, padx=(0, 8))
        self.btn_stop = tk.Button(toolbar, text="■ Стоп", command=self.stop_script, bg=self.colors["stop_btn"],
                                  fg="white", font=("Segoe UI", 10, "bold"), relief=tk.FLAT, padx=12, pady=3,
                                  cursor="hand2", state=tk.DISABLED)
        self.btn_stop.pack(side=tk.LEFT, padx=(0, 8))
        btn_clear = tk.Button(toolbar, text="Очистить консоль", command=self.clear_console, bg=self.colors["bg_panel"],
                              fg=self.colors["fg_text"], font=("Segoe UI", 9), relief=tk.FLAT, padx=10, pady=4,
                              cursor="hand2")
        btn_clear.pack(side=tk.LEFT, padx=(0, 15))

    def _build_workspace(self):
        paned = tk.PanedWindow(self.root, orient=tk.VERTICAL, bg=self.colors["bg_toolbar"], sashwidth=6,
                               sashrelief=tk.FLAT)
        paned.pack(fill=tk.BOTH, expand=True)

        editor_container = tk.Frame(paned, bg=self.colors["bg_dark"])
        self.line_numbers = tk.Text(editor_container, width=4, padx=6, pady=8, takefocus=0, border=0,
                                    bg=self.colors["bg_panel"], fg=self.colors["fg_muted"], font=("Consolas", 12),
                                    state=tk.DISABLED, wrap=tk.NONE)
        self.line_numbers.pack(side=tk.LEFT, fill=tk.Y)

        self.editor = tk.Text(editor_container, bg=self.colors["bg_dark"], fg=self.colors["fg_text"],
                              insertbackground="white", selectbackground="#264f78", font=("Consolas", 12), border=0,
                              padx=10, pady=8, undo=True, maxundo=-1, wrap=tk.NONE, tabs=("48",))
        self.editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        v_scroll = tk.Scrollbar(editor_container, orient=tk.VERTICAL, command=self._on_scroll)
        v_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.editor.config(yscrollcommand=v_scroll.set)

        self.editor.tag_configure("kw_control", foreground=self.colors["kw_control"], font=("Consolas", 12, "bold"))
        self.editor.tag_configure("kw_decl", foreground=self.colors["kw_decl"], font=("Consolas", 12, "bold"))
        self.editor.tag_configure("kw_builtin", foreground=self.colors["kw_builtin"])
        self.editor.tag_configure("kw_logic", foreground=self.colors["kw_logic"])
        self.editor.tag_configure("kw_func", foreground=self.colors["kw_func"], font=("Consolas", 12, "bold"))
        self.editor.tag_configure("string", foreground=self.colors["string"])
        self.editor.tag_configure("number", foreground=self.colors["number"])
        self.editor.tag_configure("comment", foreground=self.colors["comment"], font=("Consolas", 12, "italic"))
        paned.add(editor_container, height=480)

        console_container = tk.Frame(paned, bg=self.colors["bg_panel"])
        console_header = tk.Label(console_container, text=" ИНТЕРАКТИВНАЯ КОНСОЛЬ", anchor="w",
                                  bg=self.colors["bg_toolbar"], fg=self.colors["fg_text"], font=("Segoe UI", 9, "bold"),
                                  pady=4)
        console_header.pack(side=tk.TOP, fill=tk.X)
        self.console = scrolledtext.ScrolledText(console_container, bg="#181818", fg=self.colors["fg_text"],
                                                 insertbackground="white", font=("Consolas", 11), border=0, padx=10,
                                                 pady=8, state=tk.DISABLED)
        self.console.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.console.tag_configure("error", foreground=self.colors["err_text"])
        self.console.tag_configure("system", foreground=self.colors["sys_text"])
        self.console.tag_configure("input_prompt", foreground="#dcdcaa", font=("Consolas", 11, "bold"))
        self.console.bind("<Return>", self._on_console_return)
        self.console.bind("<BackSpace>", self._on_console_backspace)
        self.console.bind("<Key>", self._on_console_key)
        paned.add(console_container, height=220)

        self.status_bar = tk.Label(self.root, text=" Готов к работе", anchor="w", bg=self.colors["accent"], fg="white",
                                   font=("Segoe UI", 9), padx=10, pady=2)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def _bind_shortcuts(self):
        self.editor.bind("<KeyRelease>", self._on_text_change)
        self.editor.bind("<Tab>", self._insert_tab)
        self.editor.bind("<Return>", self._auto_indent)
        self.root.bind("<F5>", lambda e: self.run_script())
        self.root.bind("<Control-Return>", lambda e: self.run_script())
        self.root.bind("<Control-s>", lambda e: self.save_file())
        self.root.bind("<Control-o>", lambda e: self.open_file())
        self.root.bind("<Control-n>", lambda e: self.new_file())

        self.editor.bind("<Control-c>", lambda e: self._do_copy(e))
        self.editor.bind("<Control-C>", lambda e: self._do_copy(e))
        self.editor.bind("<Control-v>", lambda e: self._do_paste(e))
        self.editor.bind("<Control-V>", lambda e: self._do_paste(e))
        self.editor.bind("<Control-x>", lambda e: self._do_cut(e))
        self.editor.bind("<Control-X>", lambda e: self._do_cut(e))
        self.editor.bind("<Control-z>", lambda e: self._do_undo(e))
        self.editor.bind("<Control-Z>", lambda e: self._do_undo(e))
        self.editor.bind("<Control-y>", lambda e: self._do_redo(e))
        self.editor.bind("<Control-Y>", lambda e: self._do_redo(e))
        self.editor.bind("<Control-a>", lambda e: self._do_select_all(e))
        self.editor.bind("<Control-A>", lambda e: self._do_select_all(e))

    def _do_copy(self, event):
        self.editor.event_generate("<<Copy>>")
        return "break"

    def _do_paste(self, event):
        self.editor.event_generate("<<Paste>>")
        self._on_text_change()
        return "break"

    def _do_cut(self, event):
        self.editor.event_generate("<<Cut>>")
        self._on_text_change()
        return "break"

    def _do_undo(self, event):
        try:
            self.editor.edit_undo()
            self._on_text_change()
        except tk.TclError:
            pass
        return "break"

    def _do_redo(self, event):
        try:
            self.editor.edit_redo()
            self._on_text_change()
        except tk.TclError:
            pass
        return "break"

    def _do_select_all(self, event):
        self.editor.tag_add("sel", "1.0", "end")
        self.editor.mark_set("insert", "1.0")
        self.editor.see("1.0")
        return "break"

    def copy_text(self):
        self.editor.event_generate("<<Copy>>")

    def paste_text(self):
        self.editor.event_generate("<<Paste>>")
        self._on_text_change()

    def cut_text(self):
        self.editor.event_generate("<<Cut>>")
        self._on_text_change()

    def undo_action(self):
        try:
            self.editor.edit_undo()
            self._on_text_change()
        except tk.TclError:
            pass

    def redo_action(self):
        try:
            self.editor.edit_redo()
            self._on_text_change()
        except tk.TclError:
            pass

    def select_all(self):
        self.editor.tag_add("sel", "1.0", "end")
        self.editor.mark_set("insert", "1.0")
        self.editor.see("1.0")

    def _on_scroll(self, *args):
        self.editor.yview(*args)
        self.line_numbers.yview(*args)

    def _insert_tab(self, event):
        self.editor.insert(tk.INSERT, "    ")
        return "break"

    def _auto_indent(self, event):
        line_idx = self.editor.index("insert linestart")
        line_text = self.editor.get(line_idx, "insert")
        indent = re.match(r"^\s*", line_text).group(0)
        code_part = remove_comments(line_text).rstrip()
        if code_part.endswith(":"):
            indent += "    "
        self.editor.insert(tk.INSERT, "\n" + indent)
        self._on_text_change()
        return "break"

    def _on_text_change(self, event=None):
        self._update_line_numbers()
        self._highlight_syntax()

    def _update_line_numbers(self):
        lines_count = int(self.editor.index("end-1c").split(".")[0])
        numbers_str = "\n".join(str(i) for i in range(1, lines_count + 1))
        self.line_numbers.config(state=tk.NORMAL)
        self.line_numbers.delete("1.0", tk.END)
        self.line_numbers.insert("1.0", numbers_str)
        self.line_numbers.config(state=tk.DISABLED)
        self.line_numbers.yview_moveto(self.editor.yview()[0])

    def _highlight_syntax(self):
        content = self.editor.get("1.0", "end-1c")
        for tag in ("kw_control", "kw_decl", "kw_builtin", "kw_logic", "kw_func", "string", "number", "comment"):
            self.editor.tag_remove(tag, "1.0", tk.END)

        patterns = [
            ("kw_control", r"\b(if|else|as|for|to)\b"),
            ("kw_decl", r"\b(var|true|false)\b"),
            ("kw_builtin", r"\b(write|consol_write|len|append|pop|insert|delete|type)\b"),
            ("kw_logic", r"\b(and|or|no)\b"),
            ("kw_func", r"\b(func|return)\b"),
            ("number", r"\b\d+(\.\d+)?\b"),
            ("string", r'"[^"\\]*(\\.[^"\\]*)*"'),
            ("comment", r"#[^\n]*"),
        ]
        for tag, pattern in patterns:
            for match in re.finditer(pattern, content):
                start_idx = f"1.0 + {match.start()} chars"
                end_idx = f"1.0 + {match.end()} chars"
                self.editor.tag_add(tag, start_idx, end_idx)

    def new_file(self):
        self.editor.delete("1.0", tk.END)
        self.editor.edit_reset()
        self.current_file = None
        self.root.title("Scriptl++ IDE — Новый файл.scriptl++")
        self._on_text_change()

    def open_file(self):
        path = filedialog.askopenfilename(title="Открыть файл Scriptl++",
                                          filetypes=[("Файлы Scriptl++", "*.scriptl++"), ("Все файлы", "*.*"),
                                                     ("Текстовые файлы", "*.txt")])
        if path:
            with open(path, "r", encoding="utf-8") as f:
                self.editor.delete("1.0", tk.END)
                self.editor.edit_reset()
                self.editor.insert("1.0", f.read())
            self.current_file = path
            self.root.title(f"Scriptl++ IDE — {path}")
            self._on_text_change()

    def save_file(self):
        if not self.current_file: return self.save_file_as()
        with open(self.current_file, "w", encoding="utf-8") as f:
            f.write(self.editor.get("1.0", "end-1c"))
        self.status_bar.config(text=f" Сохранено: {self.current_file}")

    def save_file_as(self):
        path = filedialog.asksaveasfilename(title="Сохранить файл Scriptl++", defaultextension=".scriptl++",
                                            filetypes=[("Файлы Scriptl++", "*.scriptl++"), ("Текстовые файлы", "*.txt"),
                                                       ("Все файлы", "*.*")])
        if path:
            if not path.lower().endswith('.scriptl++'): path += '.scriptl++'
            self.current_file = path
            self.save_file()
            self.root.title(f"Scriptl++ IDE — {path}")

    def write_console(self, text, tag=None):
        def _append():
            self.console.config(state=tk.NORMAL)
            if tag:
                self.console.insert(tk.END, text + "\n", tag)
            else:
                self.console.insert(tk.END, text + "\n")
            self.console.see(tk.END)
            self.console.config(state=tk.DISABLED)

        self.root.after(0, _append)

    def clear_console(self):
        self.console.config(state=tk.NORMAL)
        self.console.delete("1.0", tk.END)
        self.console.config(state=tk.DISABLED)

    def request_input(self):
        self.input_event.clear()

        def _start_input():
            self.console.config(state=tk.NORMAL)
            self.console.insert(tk.END, "> ", "input_prompt")
            self.console.see(tk.END)
            self.input_start_idx = self.console.index("insert")
            self.waiting_input = True
            self.console.focus_force()
            self.status_bar.config(text=" Ожидание ввода в консоли...", bg="#b58900")

        self.root.after(0, _start_input)
        self.input_event.wait()
        if self.stop_event.is_set():
            raise StopExecution("Ввод прерван пользователем.")
        return self.user_input_value

    def _on_console_key(self, event):
        if self.waiting_input and self.console.compare("insert", "<", self.input_start_idx):
            self.console.mark_set("insert", "end")

    def _on_console_backspace(self, event):
        if self.waiting_input and self.console.compare("insert", "<=", self.input_start_idx):
            return "break"

    def _on_console_return(self, event):
        if self.waiting_input:
            val = self.console.get(self.input_start_idx, "end-1c")
            self.user_input_value = val
            self.waiting_input = False
            self.console.insert(tk.END, "\n")
            self.console.config(state=tk.DISABLED)
            self.status_bar.config(text=" Выполнение программы...", bg=self.colors["accent"])
            self.input_event.set()
            return "break"
        return "break"

    def stop_script(self):
        if self.is_running:
            self.stop_event.set()
            self.waiting_input = False
            self.input_event.set()

    def run_script(self):
        if self.is_running: return
        code_str = self.editor.get("1.0", "end-1c")
        self.clear_console()
        self.write_console("--- Запуск программы ---", tag="system")
        self.is_running = True
        self.waiting_input = False
        self.stop_event.clear()
        self.btn_run.config(state=tk.DISABLED)
        self.btn_stop.config(state=tk.NORMAL)
        self.status_bar.config(text=" Выполнение программы...", bg=self.colors["accent"])

        def _worker():
            try:
                processed_code = preprocess_indentation(code_str)
                tree = self.parser.parse(processed_code)
                interpreter = GUIInterpreter(output_callback=self.write_console, input_callback=self.request_input,
                                             stop_event=self.stop_event)
                interpreter.visit(tree)
                self.write_console("--- Выполнение успешно завершено ---", tag="system")
            except IndentationError as e:
                self.write_console(f"\n[Ошибка отступа] {e}", tag="error")
            except StopExecution as e:
                self.write_console(f"\n[Остановлено] {e}", tag="error")
            except exceptions.UnexpectedCharacters as e:
                self.write_console(
                    f"\n[Синтаксическая ошибка] Недопустимый символ '{e.char}' на строке {e.line}, колонке {e.column}.",
                    tag="error")
            except exceptions.UnexpectedToken as e:
                token_val = e.token.value if e.token else "EOF"
                self.write_console(
                    f"\n[Синтаксическая ошибка] Неожиданный токен '{token_val}' на строке {e.line}, колонке {e.column}. Ожидалось: {e.expected}",
                    tag="error")
            except exceptions.UnexpectedEOF:
                self.write_console(
                    "\n[Синтаксическая ошибка] Неожиданный конец файла. Проверьте отступы блоков.",
                    tag="error")
            except (NameError, TypeError, ZeroDivisionError, SyntaxError, IndexError) as e:
                self.write_console(f"\n[Ошибка выполнения] {e}", tag="error")
            except Exception as e:
                self.write_console(f"\n[Неизвестная ошибка] {e}", tag="error")
            finally:
                self.root.after(0, self._on_execution_finished)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_execution_finished(self):
        self.is_running = False
        self.waiting_input = False
        self.btn_run.config(state=tk.NORMAL)
        self.btn_stop.config(state=tk.DISABLED)
        self.status_bar.config(text=" Готов к работе", bg=self.colors["accent"])

    def show_documentation(self):
        doc_win = tk.Toplevel(self.root)
        doc_win.title("Справка — Документация по языку Scriptl++")
        doc_win.geometry("850x750")
        doc_win.configure(bg=self.colors["bg_dark"])
        doc_win.transient(self.root)
        text_area = scrolledtext.ScrolledText(doc_win, bg=self.colors["bg_dark"], fg=self.colors["fg_text"],
                                              font=("Consolas", 11), padx=25, pady=25, wrap=tk.WORD, state=tk.NORMAL,
                                              relief=tk.FLAT, border=0)
        text_area.pack(fill=tk.BOTH, expand=True)

        # Стили для красивого отображения документации
        text_area.tag_configure("h1", foreground="#569cd6", font=("Segoe UI", 16, "bold"), spacing3=10)
        text_area.tag_configure("h2", foreground="#4fc1ff", font=("Segoe UI", 13, "bold"), spacing1=10, spacing3=5)
        text_area.tag_configure("code", background="#2d2d30", foreground="#ce9178", font=("Consolas", 11),
                                lmargin1=20, lmargin2=20, rmargin=20)
        text_area.tag_configure("normal", font=("Segoe UI", 11), spacing1=3)
        text_area.tag_configure("warning", foreground="#f48771", font=("Segoe UI", 11, "italic"))

        doc_text = """ДОКУМЕНТАЦИЯ ПО ЯЗЫКУ ПРОГРАММИРОВАНИЯ Scriptl++

Данный язык представляет собой интерпретируемый язык общего назначения с простым синтаксисом. Блоки кода определяются ОТСТУПАМИ (как в Python), а не фигурными скобками.

Файлы программ имеют расширение .scriptl++


1. ОТСТУПЫ И БЛОКИ КОДА

В языке Scriptl++ блоки кода определяются ОТСТУПАМИ. Это главное правило оформления программ.

Основные правила:
• После ключевых слов if, else, for, as, func ВСЕГДА ставится ДВОЕТОЧИЕ (:)
• Блок кода начинается с НОВОЙ СТРОКИ с ОТСТУПОМ (4 пробела или Tab)
• Блок заканчивается, когда отступ уменьшается до предыдущего уровня
• Отступы должны быть последовательными (кратны 4 пробелам)

Пример многострочного блока:
    if x > 5:
        write "Больше пяти"
        write x

Пример однострочного блока (если инструкция всего одна):
    if x > 5: write "Больше пяти"
    for i = 1 to 5: write i


2. ПЕРЕМЕННЫЕ И ТИПЫ ДАННЫХ

Объявление переменной:
    var имя = значение

Изменение переменной:
    имя = новое_значение

Поддерживаемые типы данных:
• Числа: целые (42) и дробные (3.14)
• Строки: "Привет мир" (поддержка \\n, \\t, \\\")
• Логический тип (bool): true и false
• Списки: [1, 2, 3] — упорядоченные наборы значений
• null — отсутствие значения (возвращается функциями без return)


3. СПИСКИ (МАССИВЫ)

Список — это упорядоченный набор значений. Индексация начинается с 0.

Создание списка:
    var arr = [1, 2, 3]
    var empty = []
    var mixed = [1, "текст", true, 3.14]

Обращение по индексу:
    write arr[0]        # выведет 1
    write arr[2]        # выведет 3

Изменение элемента:
    arr[1] = 100        # теперь arr = [1, 100, 3]

Добавление элементов:
    append(arr, 50)     # добавить в конец → [1, 100, 3, 50]
    insert(arr, 0, 10)  # вставить по индексу → [10, 1, 100, 3, 50]

Удаление элементов:
    var last = pop(arr)      # удалить и вернуть последний
    var val = delete(arr, 1) # удалить и вернуть элемент по индексу

Длина списка:
    var n = len(arr)

Вложенные списки (матрицы):
    var matrix = [[1, 2], [3, 4]]
    write matrix[0][1]  # выведет 2

ВАЖНО:
• Индекс должен быть целым числом.
• Индекс вне границ вызывает ошибку выполнения.
• Списки изменяемы — операции append/pop/insert/delete меняют исходный список.


4. ОПЕРАТОРЫ

Арифметические:
    +  (сложение / конкатенация строк)
    -  (вычитание)
    *  (умножение)
    /  (деление)
    %  (остаток от деления)

Сравнения:
    == (равно), != (не равно)
    <  (меньше), > (больше)
    <= (меньше или равно), >= (больше или равно)

Логические:
    and (И), or (ИЛИ), no (НЕ)


5. ВВОД И ВЫВОД

Вывод данных в консоль:
    write выражение
Пример: write "Привет!" или write x + 10

Ввод данных из консоли:
    var x = consol_write()
Примечание: Несмотря на название, функция consol_write() ОЖИДАЕТ ВВОД данных от пользователя в нижней панели консоли IDE. Введенные данные автоматически преобразуются в число, bool или строку.


6. УПРАВЛЯЮЩИЕ КОНСТРУКЦИИ

Условие:
    if условие:
        код
    else:
        код

Цикл с условием (аналог while):
    as условие:
        код

Цикл со счётчиком (аналог for):
    for переменная = начало to конец:
        код


7. КОММЕНТАРИИ

Однострочные комментарии начинаются с символа #.
    # Это комментарий, интерпретатор его игнорирует
    write "Цвет: #ff0000"  # Символ # внутри строки не ломает код


8. ФУНКЦИИ

Объявление:
    func имя(параметры):
        код
        return результат

Пример:
    func sum(a, b):
        return a + b
    write "Сумма: " + sum(5, 7)

Рекурсия:
    func factorial(n):
        if n <= 1:
            return 1
        return n * factorial(n - 1)

Особенности:
• Функции имеют свою локальную область видимости.
• Если функция не содержит return, она возвращает null.
• Функции поддерживают рекурсию.
• Нельзя переопределить встроенную функцию consol_write.


9. ВСТРОЕННЫЕ ФУНКЦИИ

• len(x) — длина списка или строки
• append(list, value) — добавить элемент в конец списка
• pop(list) — удалить и вернуть последний элемент списка
• insert(list, index, value) — вставить элемент по индексу
• delete(list, index) — удалить и вернуть элемент по индексу
• type(x) — получить тип значения ("int", "float", "str", "bool", "list", "null")


10. ПРИМЕР ПРОГРАММЫ

# Работа со списком и функциями
var numbers = [10, 20, 30]
append(numbers, 40)

write "Список: "
write numbers
write "Длина: " + len(numbers)

# Функция для поиска максимума
func find_max(arr):
    if len(arr) == 0:
        return 0
    var max_val = arr[0]
    for i = 1 to len(arr) - 1:
        if arr[i] > max_val:
            max_val = arr[i]
    return max_val

write "Максимум: " + find_max(numbers)
"""
        text_area.insert(tk.END, doc_text)
        text_area.config(state=tk.DISABLED)

    def show_about(self):
        about_win = tk.Toplevel(self.root)
        about_win.title("О программе")
        about_win.geometry("450x300")
        about_win.configure(bg=self.colors["bg_dark"])
        about_win.resizable(False, False)
        about_win.transient(self.root)
        about_win.grab_set()
        about_win.update_idletasks()
        x = (about_win.winfo_screenwidth() // 2) - (450 // 2)
        y = (about_win.winfo_screenheight() // 2) - (300 // 2)
        about_win.geometry(f"450x300+{x}+{y}")
        tk.Label(about_win, text="Scriptl++", bg=self.colors["bg_dark"], fg="#569cd6", font=("Segoe UI", 24, "bold"),
                 pady=20).pack()
        tk.Label(about_win, text="Версия 2.0", bg=self.colors["bg_dark"], fg=self.colors["fg_text"],
                 font=("Segoe UI", 12)).pack()
        tk.Frame(about_win, height=1, bg=self.colors["bg_toolbar"]).pack(fill=tk.X, padx=30, pady=15)
        tk.Label(about_win, text="Среда разработки для языка\nпрограммирования Scriptl++\n\nФайлы программ: .scriptl++",
                 bg=self.colors["bg_dark"], fg=self.colors["fg_muted"], font=("Segoe UI", 10), justify=tk.CENTER).pack()
        tk.Button(about_win, text="OK", command=about_win.destroy, bg=self.colors["accent"], fg="white",
                  font=("Segoe UI", 10, "bold"), relief=tk.FLAT, padx=20, pady=5, cursor="hand2").pack(pady=20)


if __name__ == "__main__":
    root = tk.Tk()
    app = CustomLanguageIDE(root)
    root.mainloop()