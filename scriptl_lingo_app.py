import os
import json
import tkinter as tk
from tkinter import messagebox, scrolledtext
from scriptl_core import run_scriptl
from scriptl_course_data import INTRO_LESSONS, LESSONS

PROGRESS_FILE = "scriptl_progress.lingoscrt++"


class ScriptlLingoApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Scriptl++ Lingo — Вводный курс и курс Scriptl++ (13 модулей)")
        self.geometry("1180x840")
        self.minsize(980, 720)
        self.configure(bg="#131f24")

        self.hearts = 5
        self.xp = 0
        self.streak = 0
        self.completed_lessons = set()
        self.completed_intro_lessons = set()
        self.course_mode = "intro"

        self.current_lesson_idx = None
        self.current_step_idx = 0
        self.step_checked = False
        self.selected_option = tk.IntVar(value=-1)
        self.fill_values = []

        self._load_progress()
        self._build_topbar()
        self._build_tabs()

        self.main_container = tk.Frame(self, bg="#131f24")
        self.main_container.pack(fill=tk.BOTH, expand=True, padx=24, pady=16)

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.show_map_screen()

    # --- Сохранение прогресса ---
    def _load_progress(self):
        if not os.path.exists(PROGRESS_FILE):
            return
        try:
            with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.hearts = data.get("hearts", 5)
            self.xp = data.get("xp", 0)
            self.streak = data.get("streak", 0)
            self.completed_lessons = set(data.get("completed_lessons", []))
            self.completed_intro_lessons = set(data.get("completed_intro_lessons", []))
        except Exception:
            pass

    def _save_progress(self):
        try:
            data = {
                "hearts": self.hearts,
                "xp": self.xp,
                "streak": self.streak,
                "completed_lessons": list(self.completed_lessons),
                "completed_intro_lessons": list(self.completed_intro_lessons),
            }
            with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _on_close(self):
        self._save_progress()
        self.destroy()

    def reset_progress(self):
        if messagebox.askyesno("Сброс прогресса",
                               "Вы уверены? Весь прогресс будет удалён.",
                               parent=self):
            self.hearts = 5
            self.xp = 0
            self.streak = 0
            self.completed_lessons.clear()
            self.completed_intro_lessons.clear()
            self._update_stats()
            self._save_progress()
            self.show_map_screen()

    # --- Навигация ---
    def _active_lessons(self):
        return INTRO_LESSONS if self.course_mode == "intro" else LESSONS

    def _active_completed_set(self):
        return self.completed_intro_lessons if self.course_mode == "intro" else self.completed_lessons

    def _course_label(self):
        return "Вводный курс (без языка)" if self.course_mode == "intro" else "Scriptl++ (13 модулей)"

    def switch_course(self, mode):
        if mode not in ("intro", "scriptl"):
            return
        self.course_mode = mode
        self.current_lesson_idx = None
        self.current_step_idx = 0
        self.step_checked = False
        self.show_map_screen()

    # --- UI: верхняя панель ---
    def _build_topbar(self):
        bar = tk.Frame(self, bg="#1b2b32", height=54, padx=20)
        bar.pack(fill=tk.X)
        bar.pack_propagate(False)

        brand = tk.Frame(bar, bg="#1b2b32")
        brand.pack(side=tk.LEFT)
        tk.Label(brand, text="🦉 Scriptl++ Lingo", bg="#1b2b32", fg="#58cc02",
                 font=("Segoe UI", 14, "bold")).pack(side=tk.LEFT)

        stats = tk.Frame(bar, bg="#1b2b32")
        stats.pack(side=tk.RIGHT)

        self.lbl_streak = tk.Label(stats, text=f"🔥 Серия: {self.streak}", bg="#1b2b32", fg="#ff9600",
                                   font=("Segoe UI", 11, "bold"))
        self.lbl_streak.pack(side=tk.LEFT, padx=12)

        self.lbl_xp = tk.Label(stats, text=f"⚡ {self.xp} XP", bg="#1b2b32", fg="#1cb0f6",
                               font=("Segoe UI", 11, "bold"))
        self.lbl_xp.pack(side=tk.LEFT, padx=12)

        self.lbl_hearts = tk.Label(stats, text=f"❤️ {self.hearts}", bg="#1b2b32", fg="#ff4b4b",
                                   font=("Segoe UI", 11, "bold"))
        self.lbl_hearts.pack(side=tk.LEFT, padx=(12, 0))

    def _update_stats(self):
        self.lbl_streak.config(text=f"🔥 Серия: {self.streak}")
        self.lbl_xp.config(text=f"⚡ {self.xp} XP")
        self.lbl_hearts.config(text=f"❤️ {self.hearts}")

    def _build_tabs(self):
        self.tab_bar = tk.Frame(self, bg="#162329", padx=20, pady=6)
        self.tab_bar.pack(fill=tk.X)

        self.btn_tab_intro = tk.Button(
            self.tab_bar, text="🌱 Вводный курс (без языка)", command=lambda: self.switch_course("intro"),
            bg="#58cc02", fg="#131f24", relief=tk.FLAT, padx=14, pady=4,
            font=("Segoe UI", 10, "bold"), cursor="hand2"
        )
        self.btn_tab_intro.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_tab_course = tk.Button(
            self.tab_bar, text="💻 Курс Scriptl++ (13 модулей)", command=lambda: self.switch_course("scriptl"),
            bg="#26343b", fg="#cdd6f4", relief=tk.FLAT, padx=14, pady=4,
            font=("Segoe UI", 10, "bold"), cursor="hand2"
        )
        self.btn_tab_course.pack(side=tk.LEFT, padx=(0, 8))

        self.btn_tab_about = tk.Button(
            self.tab_bar, text="ℹ️ О программе", command=self.show_about_screen,
            bg="#26343b", fg="#cdd6f4", relief=tk.FLAT, padx=14, pady=4,
            font=("Segoe UI", 10, "bold"), cursor="hand2"
        )
        self.btn_tab_about.pack(side=tk.LEFT)

    def _set_active_tab(self, active_name):
        if not hasattr(self, "btn_tab_course") or not hasattr(self, "btn_tab_about") or not hasattr(self,
                                                                                                    "btn_tab_intro"):
            return
        idle_bg, idle_fg = "#26343b", "#cdd6f4"
        act_bg, act_fg = "#58cc02", "#131f24"

        self.btn_tab_intro.config(bg=act_bg if active_name == "intro" else idle_bg,
                                  fg=act_fg if active_name == "intro" else idle_fg)
        self.btn_tab_course.config(bg=act_bg if active_name == "scriptl" else idle_bg,
                                   fg=act_fg if active_name == "scriptl" else idle_fg)
        self.btn_tab_about.config(bg=act_bg if active_name == "about" else idle_bg,
                                  fg=act_fg if active_name == "about" else idle_fg)

    # --- Экран «О программе» ---
    def show_about_screen(self):
        self.current_lesson_idx = None
        self._clear_main()
        self._set_active_tab("about")

        header = tk.Frame(self.main_container, bg="#131f24")
        header.pack(fill=tk.X, pady=(2, 12))
        tk.Label(header, text="О программе — Scriptl++ Lingo", bg="#131f24", fg="#ffffff",
                 font=("Segoe UI", 17, "bold")).pack(side=tk.LEFT)
        tk.Button(header, text="← Вернуться к курсу", command=self.show_map_screen,
                  bg="#26343b", fg="#89b4fa", relief=tk.FLAT, padx=12, pady=5,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side=tk.RIGHT)

        card = tk.Frame(self.main_container, bg="#1b2b32", highlightbackground="#37464f",
                        highlightthickness=2, padx=20, pady=18)
        card.pack(fill=tk.BOTH, expand=True)

        about_lines = [
            "SCRIPTL++ LINGO — ВВОДНЫЙ КУРС И ПРАКТИКУМ ПО ЯЗЫКУ SCRIPTL++",
            "=================================================================",
            "",
            "• Вводный курс (без языка программирования): 7 модулей (42 задания).",
            "",
            "• Курс Scriptl++ (13 модулей, 104 задания): практический курс по языку",
            "  Scriptl++ с тестами, пропуском элементов и встроенным редактором кода.",
            "",
            "• Прогресс сохраняется автоматически в файл scriptl_progress.lingoscrt++.",
            "",
            "• Новые возможности языка:",
            "  - break / continue в циклах",
            "  - оператор ** (возведение в степень)",
            "  - отрицательные индексы списков (-1 = последний элемент)",
            "  - строковые методы: upper, lower, strip, split, replace, find,",
            "    starts_with, ends_with",
            "  - преобразования типов: to_str, to_int, to_float",
        ]
        about_text = "\n".join(about_lines)

        txt = scrolledtext.ScrolledText(card, bg="#1b2b32", fg="#e6edf3",
                                        font=("Consolas", 11), wrap=tk.WORD,
                                        relief=tk.FLAT, borderwidth=0, padx=6, pady=6)
        txt.pack(fill=tk.BOTH, expand=True)
        txt.insert("1.0", about_text)
        txt.config(state=tk.DISABLED)

        # Кнопка сброса прогресса
        tk.Button(card, text="🗑 Сбросить весь прогресс", command=self.reset_progress,
                  bg="#3b1d22", fg="#ff4b4b", relief=tk.FLAT, padx=14, pady=6,
                  font=("Segoe UI", 10, "bold"), cursor="hand2").pack(pady=12)

    def _clear_main(self):
        for w in self.main_container.winfo_children():
            w.destroy()

    # --- Экран 1: КАРТА МОДУЛЕЙ ---
    def show_map_screen(self):
        self.current_lesson_idx = None
        self._clear_main()
        self._set_active_tab(self.course_mode)

        lessons_list = self._active_lessons()
        done_set = self._active_completed_set()

        header = tk.Frame(self.main_container, bg="#131f24")
        header.pack(fill=tk.X, pady=(2, 12))

        title_text = (
            "Вводный курс: основы программирования без языка (7 модулей)"
            if self.course_mode == "intro"
            else "Полный курс Scriptl++: 13 модулей"
        )
        tk.Label(header, text=title_text, bg="#131f24", fg="#ffffff",
                 font=("Segoe UI", 17, "bold")).pack(side=tk.LEFT)

        tk.Label(header, text=f"Пройдено модулей: {len(done_set)} из {len(lessons_list)}",
                 bg="#131f24", fg="#afafaf", font=("Segoe UI", 11, "bold")).pack(side=tk.RIGHT, pady=6)

        canvas = tk.Canvas(self.main_container, bg="#131f24", highlightthickness=0)
        scrollbar = tk.Scrollbar(self.main_container, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg="#131f24")

        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        def _resize_inner(event):
            canvas.itemconfig(canvas_window, width=event.width)

        canvas.bind("<Configure>", _resize_inner)
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        scrollable_frame.columnconfigure(0, weight=1)
        scrollable_frame.columnconfigure(1, weight=1)

        for idx, lesson in enumerate(lessons_list):
            row, col = divmod(idx, 2)
            done = idx in done_set
            sequential_unlocked = (idx == 0) or ((idx - 1) in done_set) or done

            card_bg = "#1f3524" if done else ("#1b2b32" if sequential_unlocked else "#172227")
            border_col = "#58cc02" if done else ("#37464f" if sequential_unlocked else "#233036")

            card = tk.Frame(scrollable_frame, bg=card_bg, highlightbackground=border_col,
                            highlightthickness=2, padx=14, pady=12)
            card.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)

            top_row = tk.Frame(card, bg=card_bg)
            top_row.pack(fill=tk.X)

            status_icon = "✅" if done else ("🔓" if sequential_unlocked else "🔒")
            tk.Label(top_row, text=f"{status_icon} {lesson['badge']}", bg=card_bg,
                     fg="#58cc02" if done else "#1cb0f6", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)

            tk.Label(top_row, text=f"Конспект + тест ({len(lesson['steps'])} вопр.)", bg=card_bg,
                     fg="#8fa3ad", font=("Segoe UI", 9)).pack(side=tk.RIGHT)

            tk.Label(card, text=lesson["title"], bg=card_bg,
                     fg="#ffffff" if sequential_unlocked else "#6b7d86",
                     font=("Segoe UI", 11, "bold"), anchor="w", justify=tk.LEFT).pack(fill=tk.X, pady=(6, 10))

            btn_row = tk.Frame(card, bg=card_bg)
            btn_row.pack(fill=tk.X)

            tk.Button(btn_row, text="📖 Конспект",
                      state=tk.NORMAL if sequential_unlocked else tk.DISABLED,
                      command=lambda i=idx: self.show_summary_screen(i),
                      bg="#26343b" if sequential_unlocked else "#1f2a30",
                      fg="#89b4fa" if sequential_unlocked else "#586870",
                      font=("Segoe UI", 9, "bold"), relief=tk.FLAT, padx=10, pady=5,
                      cursor="hand2" if sequential_unlocked else "arrow").pack(side=tk.LEFT, padx=(0, 8))

            test_text = "Пройти тест заново" if done else ("Открыть модуль →" if sequential_unlocked else "Закрыто")
            tk.Button(btn_row, text=test_text,
                      state=tk.NORMAL if sequential_unlocked else tk.DISABLED,
                      command=lambda i=idx: self.show_summary_screen(i),
                      bg="#58cc02" if sequential_unlocked else "#26343b",
                      fg="#131f24" if sequential_unlocked else "#6b7d86",
                      activebackground="#46a302",
                      font=("Segoe UI", 9, "bold"), relief=tk.FLAT, pady=5,
                      cursor="hand2" if sequential_unlocked else "arrow").pack(side=tk.LEFT, fill=tk.X, expand=True)

    # --- Экран 2: КОНСПЕКТ ---
    def show_summary_screen(self, lesson_idx, return_to_test=False):
        lessons_list = self._active_lessons()
        self.current_lesson_idx = lesson_idx
        self._clear_main()
        self._set_active_tab(self.course_mode)

        lesson = lessons_list[lesson_idx]

        nav = tk.Frame(self.main_container, bg="#131f24")
        nav.pack(fill=tk.X, pady=(0, 12))

        back_cmd = self.render_step if return_to_test else self.show_map_screen
        back_lbl = "← Вернуться к тесту" if return_to_test else "✕ К карте модулей"
        tk.Button(nav, text=back_lbl, command=back_cmd,
                  bg="#26343b", fg="#d4d4d4", relief=tk.FLAT, padx=12, pady=5,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side=tk.LEFT)

        tk.Label(nav, text=f"📖 {lesson['title']}", bg="#131f24", fg="#1cb0f6",
                 font=("Segoe UI", 13, "bold")).pack(side=tk.LEFT, padx=14)

        card = tk.Frame(self.main_container, bg="#1b2b32", highlightbackground="#37464f",
                        highlightthickness=2, padx=18, pady=16)
        card.pack(fill=tk.BOTH, expand=True, pady=(0, 14))

        txt = scrolledtext.ScrolledText(card, bg="#1b2b32", fg="#e6edf3", font=("Consolas", 11),
                                        wrap=tk.WORD, relief=tk.FLAT, borderwidth=0, padx=6, pady=6)
        txt.pack(fill=tk.BOTH, expand=True)
        txt.insert("1.0", lesson["summary"])
        txt.config(state=tk.DISABLED)

        footer = tk.Frame(self.main_container, bg="#1b2b32", padx=16, pady=12)
        footer.pack(fill=tk.X)

        has_code = any(st["type"] == "code" for st in lesson["steps"])
        desc_text = (
            f"Тест модуля состоит из {len(lesson['steps'])} заданий (выбор, вставка кода, редактор кода)."
            if has_code
            else f"Тест модуля состоит из {len(lesson['steps'])} заданий (выбор ответа и заполнение пропусков)."
        )
        tk.Label(footer, text=desc_text, bg="#1b2b32", fg="#afafaf",
                 font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)

        start_cmd = self.render_step if return_to_test else (lambda: self.start_test(lesson_idx))
        start_lbl = "Продолжить тест →" if return_to_test else "Начать тест модуля →"
        tk.Button(footer, text=start_lbl, command=start_cmd,
                  bg="#58cc02", fg="#131f24", font=("Segoe UI", 11, "bold"),
                  relief=tk.FLAT, padx=22, pady=8, cursor="hand2").pack(side=tk.RIGHT)

    # --- Экран 3: ТЕСТ ---
    def start_test(self, lesson_idx):
        if self.hearts <= 0:
            self.hearts = 5
            self._update_stats()
        self.current_lesson_idx = lesson_idx
        self.current_step_idx = 0
        self.render_step()

    def render_step(self):
        lessons_list = self._active_lessons()
        self._clear_main()
        self._set_active_tab(self.course_mode)
        self.step_checked = False

        lesson = lessons_list[self.current_lesson_idx]
        steps = lesson["steps"]
        step = steps[self.current_step_idx]

        nav = tk.Frame(self.main_container, bg="#131f24")
        nav.pack(fill=tk.X, pady=(0, 12))

        tk.Button(nav, text="✕ К модулям", command=self.show_map_screen,
                  bg="#26343b", fg="#d4d4d4", relief=tk.FLAT, padx=10, pady=4,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side=tk.LEFT)

        # Кнопка «Назад» к предыдущему шагу
        if self.current_step_idx > 0:
            tk.Button(nav, text="← Предыдущий", command=self._go_prev_step,
                      bg="#26343b", fg="#89b4fa", relief=tk.FLAT, padx=10, pady=4,
                      font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side=tk.LEFT, padx=(8, 0))

        tk.Button(nav, text="📖 Конспект модуля",
                  command=lambda: self.show_summary_screen(self.current_lesson_idx, return_to_test=True),
                  bg="#1b2b32", fg="#89b4fa", relief=tk.FLAT, padx=10, pady=4,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side=tk.LEFT, padx=(8, 0))

        progress_frame = tk.Frame(nav, bg="#26343b", height=14)
        progress_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=16)
        progress_frame.pack_propagate(False)

        ratio = (self.current_step_idx + 1) / len(steps)
        fill_bar = tk.Frame(progress_frame, bg="#58cc02")
        fill_bar.place(relx=0, rely=0, relwidth=ratio, relheight=1)

        tk.Label(nav, text=f"{lesson['badge']} • Шаг {self.current_step_idx + 1}/{len(steps)}",
                 bg="#131f24", fg="#afafaf", font=("Segoe UI", 10, "bold")).pack(side=tk.RIGHT)

        task_area = tk.Frame(self.main_container, bg="#131f24")
        task_area.pack(fill=tk.BOTH, expand=True, pady=(6, 0))

        tk.Label(task_area, text=step["prompt"], bg="#131f24", fg="#ffffff",
                 font=("Segoe UI", 13, "bold"), wraplength=1080, justify=tk.LEFT, anchor="w").pack(fill=tk.X,
                                                                                                   pady=(0, 14))

        if step["type"] == "quiz":
            self._render_quiz(task_area, step)
        elif step["type"] == "fill":
            self._render_fill(task_area, step)
        elif step["type"] == "code":
            self._render_code(task_area, step)

        self.footer = tk.Frame(self.main_container, bg="#1b2b32", padx=16, pady=12)
        self.footer.pack(fill=tk.X, side=tk.BOTTOM, pady=(10, 0))

        self.feedback_lbl = tk.Label(self.footer, text="Выберите ответ и нажмите «Проверить».",
                                     bg="#1b2b32", fg="#afafaf", font=("Segoe UI", 10, "bold"),
                                     wraplength=780, justify=tk.LEFT)
        self.feedback_lbl.pack(side=tk.LEFT)

        self.action_btn = tk.Button(self.footer, text="Проверить", command=self.on_action_click,
                                    bg="#58cc02", fg="#131f24", font=("Segoe UI", 11, "bold"),
                                    relief=tk.FLAT, padx=22, pady=8, cursor="hand2")
        self.action_btn.pack(side=tk.RIGHT)

    def _go_prev_step(self):
        if self.current_step_idx > 0:
            self.current_step_idx -= 1
            self.step_checked = False
            self.render_step()

    def _render_quiz(self, parent, step):
        self.selected_option.set(-1)
        for idx, opt in enumerate(step["options"]):
            rb = tk.Radiobutton(parent, text=f"  {opt}", variable=self.selected_option, value=idx,
                                bg="#1b2b32", fg="#ffffff", selectcolor="#131f24",
                                activebackground="#26343b", activeforeground="#ffffff",
                                indicatoron=False, font=("Consolas", 12, "bold"),
                                padx=16, pady=12, anchor="w", relief=tk.FLAT,
                                highlightbackground="#37464f", highlightthickness=2, cursor="hand2")
            rb.pack(fill=tk.X, pady=5)

    def _render_fill(self, parent, step):
        self.fill_values = [""] * len(step["blanks"])
        code_card = tk.Frame(parent, bg="#0d1518", highlightbackground="#37464f",
                             highlightthickness=1, padx=16, pady=14)
        code_card.pack(fill=tk.X, pady=(0, 14))

        self.fill_preview_lbl = tk.Label(code_card, text="", bg="#0d1518", fg="#a6e3a1",
                                         font=("Consolas", 13), justify=tk.LEFT, anchor="w", wraplength=1040)
        self.fill_preview_lbl.pack(fill=tk.X)
        self._refresh_fill_preview(step)

        bank_frame = tk.Frame(parent, bg="#131f24")
        bank_frame.pack(fill=tk.X)
        tk.Label(bank_frame, text="Нажмите на элементы по порядку пропусков:",
                 bg="#131f24", fg="#afafaf", font=("Segoe UI", 10)).pack(anchor="w", pady=(0, 6))

        btn_row = tk.Frame(bank_frame, bg="#131f24")
        btn_row.pack(fill=tk.X)
        for word in step["choices"]:
            b = tk.Button(btn_row, text=word, command=lambda w=word, s=step: self._pick_fill_word(w, s),
                          bg="#26343b", fg="#ffffff", font=("Consolas", 11, "bold"),
                          relief=tk.FLAT, padx=14, pady=6, cursor="hand2")
            b.pack(side=tk.LEFT, padx=(0, 8))

        tk.Button(btn_row, text="↺ Сброс", command=lambda s=step: self._reset_fill(s),
                  bg="#37464f", fg="#f38ba8", font=("Segoe UI", 10, "bold"),
                  relief=tk.FLAT, padx=12, pady=6, cursor="hand2").pack(side=tk.RIGHT)

    def _refresh_fill_preview(self, step):
        parts = step["template"].split("___")
        out = []
        for i, part in enumerate(parts):
            out.append(part)
            if i < len(self.fill_values):
                val = self.fill_values[i] if self.fill_values[i] else f"[{i + 1}]"
                out.append(val)
        self.fill_preview_lbl.config(text="".join(out))

    def _pick_fill_word(self, word, step):
        if self.step_checked:
            return
        for i in range(len(self.fill_values)):
            if not self.fill_values[i]:
                self.fill_values[i] = word
                break
        self._refresh_fill_preview(step)

    def _reset_fill(self, step):
        if self.step_checked:
            return
        self.fill_values = [""] * len(step["blanks"])
        self._refresh_fill_preview(step)

    def _render_code(self, parent, step):
        split = tk.Frame(parent, bg="#131f24")
        split.pack(fill=tk.BOTH, expand=True)

        left = tk.Frame(split, bg="#131f24")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 8))

        top_ed = tk.Frame(left, bg="#1b2b32", padx=10, pady=4)
        top_ed.pack(fill=tk.X)
        tk.Label(top_ed, text="Редактор кода Scriptl++ (Tab = 4 пробела)",
                 bg="#1b2b32", fg="#afafaf", font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)
        tk.Button(top_ed, text="↺ Шаблон", command=lambda s=step: self._reset_code_editor(s),
                  bg="#26343b", fg="#cdd6f4", relief=tk.FLAT, padx=8, pady=1,
                  font=("Segoe UI", 9), cursor="hand2").pack(side=tk.RIGHT, padx=(6, 0))
        tk.Button(top_ed, text="💡 Подсказка",
                  command=lambda: messagebox.showinfo("Подсказка", step["hint"], parent=self),
                  bg="#26343b", fg="#f9e2af", relief=tk.FLAT, padx=8, pady=1,
                  font=("Segoe UI", 9), cursor="hand2").pack(side=tk.RIGHT)

        ed_wrap = tk.Frame(left, bg="#0d1518")
        ed_wrap.pack(fill=tk.BOTH, expand=True)

        self.line_numbers = tk.Text(ed_wrap, width=4, bg="#111b20", fg="#6b7d86",
                                    font=("Consolas", 12), padx=6, pady=10, state=tk.DISABLED,
                                    borderwidth=0, highlightthickness=0, takefocus=0)
        self.line_numbers.pack(side=tk.LEFT, fill=tk.Y)

        self.code_editor = tk.Text(ed_wrap, bg="#0d1518", fg="#ffffff", insertbackground="#ffffff",
                                   font=("Consolas", 12), padx=10, pady=10, undo=True, borderwidth=0)
        self.code_editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.code_editor.insert("1.0", step["starter"])
        self.code_editor.bind("<Tab>", self._editor_tab)
        self.code_editor.bind("<KeyRelease>", self._refresh_line_numbers)
        self.code_editor.bind("<<Modified>>", self._on_editor_modified)
        self._refresh_line_numbers()

        right = tk.Frame(split, bg="#1b2b32", width=380)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)

        hdr = tk.Frame(right, bg="#26343b", padx=8, pady=4)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="Консоль", bg="#26343b", fg="#ffffff",
                 font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)

        info_txt = f"Вход: {step['inputs'] if step['inputs'] else 'нет'} | Ожидается: {step['expected']}"
        tk.Label(right, text=info_txt, bg="#1b2b32", fg="#89b4fa", font=("Consolas", 9),
                 justify=tk.LEFT, anchor="w", padx=10, pady=6, wraplength=360).pack(fill=tk.X)

        self.mini_console = scrolledtext.ScrolledText(right, bg="#0d1518", fg="#d4d4d4",
                                                      font=("Consolas", 9), state=tk.DISABLED,
                                                      borderwidth=0, padx=10, pady=8)
        self.mini_console.pack(fill=tk.BOTH, expand=True)

    def _on_editor_modified(self, event=None):
        self.code_editor.edit_modified(False)
        self._refresh_line_numbers()

    def _refresh_line_numbers(self, event=None):
        if not hasattr(self, "line_numbers") or not hasattr(self, "code_editor"):
            return
        line_count = int(self.code_editor.index("end-1c").split(".")[0])
        nums = "\n".join(str(i) for i in range(1, max(1, line_count) + 1))
        self.line_numbers.config(state=tk.NORMAL)
        self.line_numbers.delete("1.0", tk.END)
        self.line_numbers.insert("1.0", nums)
        self.line_numbers.config(state=tk.DISABLED)

    def _reset_code_editor(self, step):
        self.code_editor.delete("1.0", tk.END)
        self.code_editor.insert("1.0", step["starter"])
        self._refresh_line_numbers()

    def _editor_tab(self, event):
        self.code_editor.insert(tk.INSERT, "    ")
        self._refresh_line_numbers()
        return "break"

    def _set_mini_console(self, lines, is_err=False):
        self.mini_console.config(state=tk.NORMAL)
        self.mini_console.delete("1.0", tk.END)
        self.mini_console.config(fg="#ff4b4b" if is_err else "#a6e3a1")
        self.mini_console.insert("1.0", "\n".join(lines) if lines else "(пустой вывод)")
        self.mini_console.config(state=tk.DISABLED)

    def _flash_success(self):
        """Краткая зелёная вспышка фона при правильном ответе."""
        original = self.footer.cget("bg")
        self.footer.config(bg="#1f5524")
        self.after(200, lambda: self.footer.config(bg=original))

    def on_action_click(self):
        lessons_list = self._active_lessons()
        lesson = lessons_list[self.current_lesson_idx]
        step = lesson["steps"][self.current_step_idx]

        if self.step_checked:
            if self.current_step_idx + 1 < len(lesson["steps"]):
                self.current_step_idx += 1
                self.render_step()
            else:
                self._finish_lesson()
            return

        passed = False
        msg = ""

        if step["type"] == "quiz":
            choice = self.selected_option.get()
            if choice == -1:
                self.feedback_lbl.config(text="Выберите один из вариантов ответа.", fg="#ff9600")
                return
            passed = (choice == step["answer"])
            msg = step["explain"]

        elif step["type"] == "fill":
            if any(not v for v in self.fill_values):
                self.feedback_lbl.config(text="Заполните все пропуски перед проверкой.", fg="#ff9600")
                return
            passed = (self.fill_values == step["blanks"])
            msg = step["explain"]

        elif step["type"] == "code":
            user_code = self.code_editor.get("1.0", "end-1c")
            outputs, err = run_scriptl(user_code, step["inputs"])

            if err:
                self._set_mini_console([err], is_err=True)
                passed = False
                msg = f"Ошибка в коде: {err}"
            else:
                passed = (outputs == step["expected"])
                self._set_mini_console(outputs, is_err=False)
                msg = "Отлично! Вывод совпадает с эталоном." if passed else f"Ожидалось {step['expected']}, получено {outputs}."

        if passed:
            self.step_checked = True
            self.xp += 15
            self.streak += 1
            self._update_stats()
            self._save_progress()
            self.footer.config(bg="#1f3524")
            self.feedback_lbl.config(text=f"✔ Верно! +15 XP. {msg}", bg="#1f3524", fg="#58cc02")
            self.action_btn.config(text="Дальше →", bg="#58cc02", fg="#131f24")
            self._flash_success()
        else:
            self.hearts = max(0, self.hearts - 1)
            self.streak = 0
            self._update_stats()
            self._save_progress()
            self.footer.config(bg="#3b1d22")
            self.feedback_lbl.config(text=f"✘ Неверно (-1 ❤️). {msg}", bg="#3b1d22", fg="#ff4b4b")
            if self.hearts == 0:
                messagebox.showwarning("Закончились жизни",
                                       "Жизни закончились! Перечитайте конспект модуля и попробуйте тест снова.",
                                       parent=self)
                self.hearts = 5
                self._update_stats()
                self._save_progress()
                self.show_summary_screen(self.current_lesson_idx)

    def _finish_lesson(self):
        lessons_list = self._active_lessons()
        done_set = self._active_completed_set()
        done_set.add(self.current_lesson_idx)
        self.xp += 25
        self._update_stats()
        self._save_progress()
        messagebox.showinfo("Модуль пройден!",
                            f"Поздравляем! Вы разобрали конспект и прошли тест «{lessons_list[self.current_lesson_idx]['title']}».\nБонус: +25 XP!",
                            parent=self)
        self.show_map_screen()


if __name__ == "__main__":
    app = ScriptlLingoApp()
    app.mainloop()