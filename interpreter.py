import ast
from lark import Lark, exceptions
from lark.visitors import Interpreter
from grammar import grammar
from preprocessor import preprocess_indentation


class StopExecution(Exception):
    pass


class ReturnException(Exception):
    def __init__(self, value):
        self.value = value


class BreakException(Exception):
    pass


class ContinueException(Exception):
    pass


class GUIInterpreter(Interpreter):
    BUILTINS = {
        "len", "append", "pop", "insert", "delete", "type", "consol_write",
        "upper", "lower", "strip", "split", "replace", "find",
        "starts_with", "ends_with", "to_str", "to_int", "to_float"
    }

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

    def _require_number(self, val, op_name):
        if val is None or isinstance(val, bool) or not isinstance(val, (int, float)):
            raise TypeError(f"Операция '{op_name}' применима только к числам.")

    def _require_numbers(self, v1, v2, op_name):
        self._require_number(v1, op_name)
        self._require_number(v2, op_name)

    def _normalize_index(self, idx, length):
        """Поддержка отрицательных индексов: -1 = последний элемент."""
        if not isinstance(idx, int) or isinstance(idx, bool):
            raise TypeError("Индекс должен быть целым числом.")
        if idx < 0:
            idx = length + idx
        if idx < 0 or idx >= length:
            raise IndexError(f"Индекс вне границ списка (длина {length}).")
        return idx

    def _require_list(self, val, func_name):
        if not isinstance(val, list):
            raise TypeError(f"Аргумент {func_name}() должен быть списком.")
        return val

    # --- Служебные узлы ---
    def start(self, tree):
        for child in tree.children:
            self._check_stop()
            try:
                self.visit(child)
            except ReturnException:
                raise SyntaxError("'return' можно использовать только внутри функции.")

    def expr_call_stmt(self, tree):
        self._check_stop()
        name = str(tree.children[0])
        args = self.visit(tree.children[1]) if len(tree.children) == 2 else []
        return self._invoke_function(name, args)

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
        self._check_stop()
        var_name = str(tree.children[0])
        if var_name in self.BUILTINS:
            raise NameError(f"Имя '{var_name}' зарезервировано.")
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
        arr = self._get_var(var_name)
        if not isinstance(arr, list):
            raise TypeError(f"Переменная '{var_name}' не является списком.")
        idx = self._normalize_index(idx, len(arr))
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
            raise NameError(f"Нельзя переопределить встроенное имя '{name}'.")
        if len(tree.children) == 3:
            params = self.visit(tree.children[1])
            body = tree.children[2]
        else:
            params = []
            body = tree.children[1]
        self.env[-1][name] = {"type": "func", "params": params, "body": body}

    def func_call(self, tree):
        self._check_stop()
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

    # --- ВСТРОЕННЫЕ ФУНКЦИИ ---
    def _call_builtin(self, name, args):
        # Списки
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
            idx = args[1]
            if not isinstance(idx, int) or isinstance(idx, bool):
                raise TypeError("Индекс должен быть целым числом.")
            if idx < 0:
                idx = len(lst) + idx
            if idx < 0 or idx > len(lst):
                raise IndexError(f"Индекс {args[1]} вне границ для insert.")
            lst.insert(idx, args[2])
            return None

        if name == "delete":
            if len(args) != 2:
                raise TypeError("delete() принимает 2 аргумента.")
            lst = self._require_list(args[0], "delete")
            idx = self._normalize_index(args[1], len(lst))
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

        # Строковые методы
        if name == "upper":
            if len(args) != 1 or not isinstance(args[0], str):
                raise TypeError("upper() принимает 1 строковый аргумент.")
            return args[0].upper()

        if name == "lower":
            if len(args) != 1 or not isinstance(args[0], str):
                raise TypeError("lower() принимает 1 строковый аргумент.")
            return args[0].lower()

        if name == "strip":
            if len(args) != 1 or not isinstance(args[0], str):
                raise TypeError("strip() принимает 1 строковый аргумент.")
            return args[0].strip()

        if name == "split":
            if len(args) == 1 and isinstance(args[0], str):
                return args[0].split()
            if len(args) == 2 and isinstance(args[0], str) and isinstance(args[1], str):
                return args[0].split(args[1])
            raise TypeError("split(str[, sep]) — строка и опциональный разделитель.")

        if name == "replace":
            if len(args) != 3 or not all(isinstance(a, str) for a in args):
                raise TypeError("replace(str, old, new) — три строковых аргумента.")
            return args[0].replace(args[1], args[2])

        if name == "find":
            if len(args) != 2 or not isinstance(args[0], str) or not isinstance(args[1], str):
                raise TypeError("find(str, sub) — две строки.")
            return args[0].find(args[1])

        if name == "starts_with":
            if len(args) != 2 or not isinstance(args[0], str) or not isinstance(args[1], str):
                raise TypeError("starts_with(str, prefix) — две строки.")
            return args[0].startswith(args[1])

        if name == "ends_with":
            if len(args) != 2 or not isinstance(args[0], str) or not isinstance(args[1], str):
                raise TypeError("ends_with(str, suffix) — две строки.")
            return args[0].endswith(args[1])

        # Преобразования типов
        if name == "to_str":
            if len(args) != 1:
                raise TypeError("to_str() принимает 1 аргумент.")
            arg = args[0]
            if isinstance(arg, bool): return "true" if arg else "false"
            if arg is None: return "null"
            if isinstance(arg, list): return self._format_list(arg)
            return str(arg)

        if name == "to_int":
            if len(args) != 1:
                raise TypeError("to_int() принимает 1 аргумент.")
            arg = args[0]
            if isinstance(arg, bool): return 1 if arg else 0
            if isinstance(arg, int): return arg
            if isinstance(arg, float): return int(arg)
            if isinstance(arg, str):
                try:
                    return int(arg)
                except ValueError:
                    raise ValueError(f"Невозможно преобразовать '{arg}' в int.")
            raise TypeError(f"to_int() не поддерживает тип {type(arg).__name__}.")

        if name == "to_float":
            if len(args) != 1:
                raise TypeError("to_float() принимает 1 аргумент.")
            arg = args[0]
            if isinstance(arg, bool): return 1.0 if arg else 0.0
            if isinstance(arg, (int, float)): return float(arg)
            if isinstance(arg, str):
                try:
                    return float(arg)
                except ValueError:
                    raise ValueError(f"Невозможно преобразовать '{arg}' в float.")
            raise TypeError(f"to_float() не поддерживает тип {type(arg).__name__}.")

        raise NameError(f"Неизвестная функция '{name}'.")

    # --- УПРАВЛЯЮЩИЕ КОНСТРУКЦИИ ---
    def return_stmt(self, tree):
        self._check_stop()
        val = self.visit(tree.children[0]) if tree.children else None
        raise ReturnException(val)

    def break_stmt(self, tree):
        self._check_stop()
        raise BreakException()

    def continue_stmt(self, tree):
        self._check_stop()
        raise ContinueException()

    def if_stmt(self, tree):
        self._check_stop()
        if self.visit(tree.children[0]):
            self.visit(tree.children[1])

    def if_else_stmt(self, tree):
        self._check_stop()
        if self.visit(tree.children[0]):
            self.visit(tree.children[1])
        else:
            self.visit(tree.children[2])

    def while_stmt(self, tree):
        cond_node = tree.children[0]
        body_node = tree.children[1]
        while self.visit(cond_node):
            self._check_stop()
            try:
                self.visit(body_node)
            except BreakException:
                break
            except ContinueException:
                continue

    def for_stmt(self, tree):
        """Цикл for — переменная живёт в текущей области (как в Python)."""
        var_name = str(tree.children[0])
        start_val = self.visit(tree.children[1])
        end_val = self.visit(tree.children[2])
        body_node = tree.children[3]

        self._require_numbers(start_val, end_val, "for")


        had_prev = False
        prev_val = None
        owner_scope_idx = None

        for i, scope in enumerate(reversed(self.env)):
            if var_name in scope:
                had_prev = True
                prev_val = scope[var_name]
                owner_scope_idx = len(self.env) - 1 - i
                break

        # НЕ создаём новый scope — пишем в тот, где объявлена переменная (или в глобальный)
        current_val = start_val
        try:
            while current_val <= end_val:
                self._check_stop()
                if owner_scope_idx is not None:
                    self.env[owner_scope_idx][var_name] = current_val
                else:
                    self.env[-1][var_name] = current_val
                try:
                    self.visit(body_node)
                except BreakException:
                    break
                except ContinueException:
                    pass
                current_val += 1
        finally:

            if not had_prev:
                for scope in reversed(self.env):
                    if var_name in scope:
                        del scope[var_name]
                        break
            else:
                self.env[owner_scope_idx][var_name] = prev_val

    # --- АРИФМЕТИКА ---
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

    def pow(self, tree):
        v1, v2 = self.visit(tree.children[0]), self.visit(tree.children[1])
        self._require_numbers(v1, v2, "**")
        return v1 ** v2

    # --- ЛИТЕРАЛЫ И ПЕРЕМЕННЫЕ ---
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
        self._check_stop()
        val = self.input_callback()
        self._check_stop()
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

    # --- СПИСКИ И СРАВНЕНИЯ ---
    def arg_list(self, tree):
        return [str(child) for child in tree.children]

    def expr_list(self, tree):
        return [self.visit(child) for child in tree.children]

    def list_literal(self, tree):
        return self.visit(tree.children[0]) if tree.children else []

    def index_access(self, tree):
        arr = self.visit(tree.children[0])
        idx = self.visit(tree.children[1])
        if not isinstance(arr, list):
            raise TypeError("Обращение по индексу возможно только к списку.")
        idx = self._normalize_index(idx, len(arr))
        return arr[idx]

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