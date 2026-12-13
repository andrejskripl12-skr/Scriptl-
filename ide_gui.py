import re
import threading
import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox
from lark import Lark, exceptions
from preprocessor import preprocess_indentation, remove_comments
from grammar import grammar
from interpreter import GUIInterpreter, StopExecution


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
            ("kw_control", r"\b(if|else|as|for|to|break|continue)\b"),
            ("kw_decl", r"\b(var|true|false)\b"),
            ("kw_builtin",
             r"\b(write|consol_write|len|append|pop|insert|delete|type|upper|lower|strip|split|replace|find|starts_with|ends_with|to_str|to_int|to_float)\b"),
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
            except Exception as e:
                if isinstance(e, StopExecution):
                    self.write_console(f"\n[Остановлено] {e}", tag="error")
                elif isinstance(e, exceptions.UnexpectedCharacters):
                    self.write_console(
                        f"\n[Синтаксическая ошибка] Недопустимый символ '{e.char}' на строке {e.line}, колонке {e.column}.",
                        tag="error")
                elif isinstance(e, exceptions.UnexpectedToken):
                    token_val = e.token.value if e.token else "EOF"
                    self.write_console(
                        f"\n[Синтаксическая ошибка] Неожиданный токен '{token_val}' на строке {e.line}, колонке {e.column}. Ожидалось: {e.expected}",
                        tag="error")
                elif isinstance(e, exceptions.UnexpectedEOF):
                    self.write_console(
                        "\n[Синтаксическая ошибка] Неожиданный конец файла. Проверьте отступы блоков.",
                        tag="error")
                elif isinstance(e, (NameError, TypeError, ZeroDivisionError, SyntaxError, IndexError, ValueError)):
                    self.write_console(f"\n[Ошибка выполнения] {e}", tag="error")
                else:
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

        text_area.tag_configure("h1", foreground="#569cd6", font=("Segoe UI", 16, "bold"), spacing3=10)
        text_area.tag_configure("h2", foreground="#4fc1ff", font=("Segoe UI", 13, "bold"), spacing1=10, spacing3=5)
        text_area.tag_configure("code", background="#2d2d30", foreground="#ce9178", font=("Consolas", 11),
                                lmargin1=20, lmargin2=20, rmargin=20)
        text_area.tag_configure("normal", font=("Segoe UI", 11), spacing1=3)
        text_area.tag_configure("warning", foreground="#f48771", font=("Segoe UI", 11, "italic"))

        doc_text = """ДОКУМЕНТАЦИЯ ПО ЯЗЫКУ ПРОГРАММИРОВАНИЯ Scriptl++
Данный язык представляет собой интерпретируемый язык общего назначения с простым синтаксисом. Блоки кода определяются ОТСТУПАМИ (как в Python), а не фигурными скобками.
Файлы программ имеют расширение .scriptl++

ОТСТУПЫ И БЛОКИ КОДА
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

ПЕРЕМЕННЫЕ И ТИПЫ ДАННЫХ
Объявление переменной:
var имя = значение

Изменение переменной:
имя = новое_значение

Поддерживаемые типы данных:
• Числа: целые (42) и дробные (3.14)
• Строки: "Привет мир" (поддержка \n, \t, \")
• Логический тип (bool): true и false
• Списки: [1, 2, 3] — упорядоченные наборы значений
• null — отсутствие значения (возвращается функциями без return)

СПИСКИ (МАССИВЫ)
Список — это упорядоченный набор значений. Индексация начинается с 0.
Поддерживаются отрицательные индексы: -1 означает последний элемент, -2 предпоследний и т.д.

Создание списка:
var arr = [1, 2, 3]
var empty = []
var mixed = [1, "текст", true, 3.14]

Обращение по индексу:
write arr[0]        # выведет 1
write arr[-1]       # выведет последний элемент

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

ОПЕРАТОРЫ
Арифметические:
+  (сложение / конкатенация строк)
-  (вычитание)
*  (умножение)
/  (деление)
%  (остаток от деления)
** (возведение в степень)

Сравнения:
== (равно), != (не равно)
<  (меньше), > (больше)
<= (меньше или равно), >= (больше или равно)

Логические:
and (И), or (ИЛИ), no (НЕ)

УПРАВЛЯЮЩИЕ КОНСТРУКЦИИ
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

Управление циклами:
break   — досрочный выход из цикла
continue — пропуск текущей итерации и переход к следующей

КОММЕНТАРИИ
Однострочные комментарии начинаются с символа #.
# Это комментарий, интерпретатор его игнорирует
write "Цвет: #ff0000"  # Символ # внутри строки не ломает код

ФУНКЦИИ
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

ВСТРОЕННЫЕ ФУНКЦИИ
Работа со списками:
• len(x) — длина списка или строки
• append(list, value) — добавить элемент в конец списка
• pop(list) — удалить и вернуть последний элемент списка
• insert(list, index, value) — вставить элемент по индексу
• delete(list, index) — удалить и вернуть элемент по индексу
• type(x) — получить тип значения ("int", "float", "str", "bool", "list", "null")

Работа со строками:
• upper(str) — перевод в верхний регистр
• lower(str) — перевод в нижний регистр
• strip(str) — удаление пробелов по краям
• split(str[, sep]) — разбиение строки на список
• replace(str, old, new) — замена подстроки
• find(str, sub) — поиск подстроки (возвращает индекс или -1)
• starts_with(str, prefix) — проверка начала строки
• ends_with(str, suffix) — проверка конца строки

Преобразование типов:
• to_str(x) — преобразование в строку
• to_int(x) — преобразование в целое число
• to_float(x) — преобразование в дробное число

ВВОД И ВЫВОД
Вывод данных в консоль:
write выражение
Пример: write "Привет!" или write x + 10

Ввод данных из консоли:
var x = consol_write()
Примечание: Несмотря на название, функция consol_write() ОЖИДАЕТ ВВОД данных от пользователя в нижней панели консоли IDE. Введенные данные автоматически преобразуются в число, bool или строку.

ПРИМЕР ПРОГРАММЫ
Работа со списком и функциями
var numbers = [10, 20, 30]
append(numbers, 40)
write "Список: "
write numbers
write "Длина: " + len(numbers)

Функция для поиска максимума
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