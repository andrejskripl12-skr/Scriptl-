import ast
from lark import Lark, exceptions
from lark.visitors import Interpreter
from grammar import grammar
# Если preprocessor.py лежит в той же папке
from preprocessor import preprocess_indentation 

class StopExecution(Exception):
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
        if not (isinstance(v1, (int, float)) and isinstance(v2, (int, float))) or isinstance(v1, bool) or isinstance(v2, bool):
            raise TypeError("Операция вычитания поддерживается только для чисел.")
        return v1 - v2

    def mul(self, tree):
        v1 = self.visit(tree.children[0])
        v2 = self.visit(tree.children[1])
        if v1 is None or v2 is None: raise TypeError("Операция с null.")
        if not (isinstance(v1, (int, float)) and isinstance(v2, (int, float))) or isinstance(v1, bool) or isinstance(v2, bool):
            raise TypeError("Операция умножения поддерживается только для чисел.")
        return v1 * v2

    def div(self, tree):
        v1 = self.visit(tree.children[0])
        v2 = self.visit(tree.children[1])
        if v1 is None or v2 is None: raise TypeError("Операция с null.")
        if not (isinstance(v1, (int, float)) and isinstance(v2, (int, float))) or isinstance(v1, bool) or isinstance(v2, bool):
            raise TypeError("Операция деления поддерживается только для чисел.")
        if v2 == 0:
            raise ZeroDivisionError("Ошибка: деление на ноль.")
        return v1 / v2

    def mod(self, tree):
        v1 = self.visit(tree.children[0])
        v2 = self.visit(tree.children[1])
        if v1 is None or v2 is None: raise TypeError("Операция с null.")
        if not (isinstance(v1, (int, float)) and isinstance(v2, (int, float))) or isinstance(v1, bool) or isinstance(v2, bool):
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
