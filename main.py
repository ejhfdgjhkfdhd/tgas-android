
import asyncio
import json
import os
import random
import threading
import time
import traceback
import math

from kivy.app import App
from kivy.clock import Clock
from kivy.animation import Animation
from kivy.metrics import dp
from kivy.properties import NumericProperty
from kivy.graphics import Color, RoundedRectangle, Ellipse, Line
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.switch import Switch
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget


# =========================================================
# НАСТРОЙКИ
# =========================================================

APP_TITLE = "TGAS - TG Auto Sender"

MIN_INTERVAL_SEC = 60
MAX_CHATS = 3

DEFAULT_API_ID = 2040
DEFAULT_API_HASH = "b18441a1ff607e10a989891a5462e627"

BG = (0.025, 0.035, 0.065, 1)
CARD = (0.055, 0.075, 0.12, 1)
BLUE = (0.10, 0.43, 1.0, 1)
BLUE_DARK = (0.055, 0.25, 0.65, 1)
WHITE = (0.92, 0.95, 1, 1)
MUTED = (0.48, 0.56, 0.70, 1)
RED = (0.95, 0.25, 0.32, 1)


# =========================================================
# TELETHON
# =========================================================

TELETHON_IMPORT_ERROR = None

try:
    from telethon import TelegramClient
    from telethon.errors import (
        FloodWaitError,
        SessionPasswordNeededError,
    )
except Exception as exc:
    TelegramClient = None
    FloodWaitError = Exception
    SessionPasswordNeededError = Exception
    TELETHON_IMPORT_ERROR = f"{exc}\n{traceback.format_exc()}"


# =========================================================
# СОХРАНЕНИЕ НАСТРОЕК
# =========================================================

def load_local_settings(path):
    if not os.path.exists(path):
        return {}

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_local_settings(path, payload):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(
                payload,
                f,
                ensure_ascii=False,
                indent=2,
            )
    except Exception:
        pass


# =========================================================
# КАРТОЧКА
# =========================================================

class Card(BoxLayout):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.padding = dp(13)
        self.spacing = dp(8)

        with self.canvas.before:
            Color(*CARD)
            self.bg = RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(15)],
            )

        self.bind(
            pos=self.update_bg,
            size=self.update_bg,
        )

    def update_bg(self, *_):
        self.bg.pos = self.pos
        self.bg.size = self.size


# =========================================================
# КНОПКА С АНИМАЦИЕЙ
# =========================================================

class TGASButton(Button):

    def __init__(self, accent=False, danger=False, **kwargs):
        self.accent = accent
        self.danger = danger

        if danger:
            normal = RED
        elif accent:
            normal = BLUE
        else:
            normal = (0.10, 0.14, 0.22, 1)

        self.normal_color = normal

        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", normal)
        kwargs.setdefault("color", WHITE)
        kwargs.setdefault("font_size", "14sp")
        kwargs.setdefault("bold", True)

        super().__init__(**kwargs)

        self.bind(on_press=self.animate_press)
        self.bind(on_release=self.animate_release)

    def animate_press(self, *_):
        Animation(
            background_color=BLUE_DARK,
            duration=0.09,
        ).start(self)

    def animate_release(self, *_):
        Animation(
            background_color=self.normal_color,
            duration=0.15,
        ).start(self)


# =========================================================
# КРУГ ЗАГРУЗКИ
# =========================================================

class SpinnerRing(Widget):

    angle = NumericProperty(0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.bind(
            pos=self.draw_ring,
            size=self.draw_ring,
            angle=self.draw_ring,
        )

        self.animation = None
        Clock.schedule_once(self.start_animation, 0)

    def draw_ring(self, *_):
        self.canvas.clear()

        with self.canvas:
            cx = self.center_x
            cy = self.center_y
            radius = min(self.width, self.height) * 0.36

            for i in range(12):
                a = math.radians(self.angle + i * 30)

                x = cx + math.cos(a) * radius
                y = cy + math.sin(a) * radius

                alpha = 0.18 + (i / 12) * 0.82

                Color(
                    0.12,
                    0.43,
                    1,
                    alpha,
                )

                size = dp(4) + (i / 12) * dp(3)

                Ellipse(
                    pos=(x - size / 2, y - size / 2),
                    size=(size, size),
                )

    def start_animation(self, *_):
        self.animation = Animation(
            angle=self.angle + 360,
            duration=1.0,
            t="linear",
        )

        self.animation.bind(
            on_complete=self.restart_animation
        )

        self.animation.start(self)

    def restart_animation(self, *_):
        self.angle = 0
        self.start_animation()


# =========================================================
# ПРИЛОЖЕНИЕ
# =========================================================

class TGASApp(App):

    title = APP_TITLE

    # -----------------------------------------------------
    # ЗАПУСК
    # -----------------------------------------------------

    def build(self):

        os.makedirs(self.user_data_dir, exist_ok=True)

        self.settings_path = os.path.join(
            self.user_data_dir,
            "tgas_mobile_settings.json",
        )

        self.saved = load_local_settings(
            self.settings_path
        )

        self.client = None
        self.sending = False
        self.sent_count = 0
        self.log_lines = []

        self.loop = asyncio.new_event_loop()

        threading.Thread(
            target=self._run_async_loop,
            daemon=True,
        ).start()

        self.root_layout = FloatLayout()

        self.create_splash()

        Clock.schedule_once(
            self.begin_splash_end,
            2.5,
        )

        return self.root_layout

    # -----------------------------------------------------
    # ЗАСТАВКА
    # -----------------------------------------------------

    def create_splash(self):

        self.splash = FloatLayout()

        with self.splash.canvas.before:
            Color(*BG)
            self.splash_bg = RoundedRectangle(
                pos=self.splash.pos,
                size=self.splash.size,
            )

        self.splash.bind(
            pos=lambda *_: self.update_splash_bg(),
            size=lambda *_: self.update_splash_bg(),
        )

        self.spinner = SpinnerRing(
            size_hint=(None, None),
            size=(dp(90), dp(90)),
            pos_hint={
                "center_x": 0.5,
                "center_y": 0.56,
            },
        )

        self.splash.add_widget(self.spinner)

        self.loading_text = Label(
            text="INITIALIZING",
            color=MUTED,
            font_size="11sp",
            bold=True,
            size_hint=(1, None),
            height=dp(30),
            pos_hint={
                "center_x": 0.5,
                "center_y": 0.42,
            },
        )

        self.splash.add_widget(self.loading_text)

        self.crack_label = Label(
            text="╱╲",
            font_size="60sp",
            color=BLUE,
            opacity=0,
            size_hint=(1, None),
            height=dp(90),
            pos_hint={
                "center_x": 0.5,
                "center_y": 0.57,
            },
        )

        self.splash.add_widget(self.crack_label)

        self.logo_title = Label(
            text="TGAS",
            font_size="42sp",
            bold=True,
            color=WHITE,
            opacity=0,
            size_hint=(1, None),
            height=dp(60),
            pos_hint={
                "center_x": 0.5,
                "center_y": 0.53,
            },
        )

        self.splash.add_widget(self.logo_title)

        self.logo_subtitle = Label(
            text="TG AUTO SENDER",
            font_size="12sp",
            bold=True,
            color=BLUE,
            opacity=0,
            size_hint=(1, None),
            height=dp(30),
            pos_hint={
                "center_x": 0.5,
                "center_y": 0.45,
            },
        )

        self.splash.add_widget(self.logo_subtitle)

        self.root_layout.add_widget(self.splash)

    def update_splash_bg(self):
        self.splash_bg.pos = self.splash.pos
        self.splash_bg.size = self.splash.size

    def begin_splash_end(self, *_):

        if self.spinner.animation:
            self.spinner.animation.cancel(self.spinner)

        self.loading_text.text = "SYSTEM READY"

        self.spinner.opacity = 0

        self.crack_label.opacity = 1

        # Эффект вибрации
        original_x = self.crack_label.x

        shake = (
            Animation(x=original_x + dp(5), duration=0.045)
            + Animation(x=original_x - dp(5), duration=0.045)
        )

        shake += (
            Animation(x=original_x + dp(3), duration=0.04)
            + Animation(x=original_x - dp(3), duration=0.04)
        )

        shake += Animation(
            x=original_x,
            duration=0.05,
        )

        shake.start(self.crack_label)

        # Проявление логотипа
        Animation(
            opacity=1,
            duration=0.55,
        ).start(self.logo_title)

        Clock.schedule_once(
            self.show_subtitle,
            0.35,
        )

        Clock.schedule_once(
            self.finish_splash,
            1.4,
        )

    def show_subtitle(self, *_):
        Animation(
            opacity=1,
            duration=0.5,
        ).start(self.logo_subtitle)

    def finish_splash(self, *_):

        fade = Animation(
            opacity=0,
            duration=0.4,
        )

        fade.bind(
            on_complete=lambda *_: self.open_dashboard()
        )

        fade.start(self.splash)

    def open_dashboard(self):
        self.root_layout.clear_widgets()

        dashboard = self.create_dashboard()

        self.root_layout.add_widget(dashboard)

        dashboard.opacity = 0

        Animation(
            opacity=1,
            duration=0.4,
        ).start(dashboard)

    # -----------------------------------------------------
    # ГЛАВНЫЙ ЭКРАН
    # -----------------------------------------------------

    def create_dashboard(self):

        root = BoxLayout(
            orientation="vertical",
            padding=dp(13),
            spacing=dp(10),
        )

        with root.canvas.before:
            Color(*BG)
            self.main_bg = RoundedRectangle(
                pos=root.pos,
                size=root.size,
            )

        root.bind(
            pos=lambda *_: self.update_main_bg(root),
            size=lambda *_: self.update_main_bg(root),
        )

        scroll = ScrollView(
            do_scroll_x=False,
            bar_width=dp(3),
        )

        content = BoxLayout(
            orientation="vertical",
            spacing=dp(11),
            size_hint_y=None,
            padding=(0, 0, 0, dp(10)),
        )

        content.bind(
            minimum_height=content.setter("height")
        )

        # Шапка
        header = BoxLayout(
            size_hint_y=None,
            height=dp(65),
            spacing=dp(8),
        )

        logo = Label(
            text="[b]TGAS[/b]",
            markup=True,
            font_size="27sp",
            color=WHITE,
            halign="left",
            valign="middle",
        )

        logo.bind(
            size=lambda inst, val: setattr(
                inst,
                "text_size",
                val,
            )
        )

        version = Label(
            text="MOBILE\n[ b ] v0.1 [ /b ]".replace("[ b ]", "[b]").replace("[ /b ]", "[/b]"),
            markup=True,
            font_size="10sp",
            color=BLUE,
            halign="right",
            valign="middle",
            size_hint_x=0.55,
        )

        header.add_widget(logo)
        header.add_widget(version)

        content.add_widget(header)

        # Статус
        status_card = Card(
            orientation="vertical",
            size_hint_y=None,
            height=dp(105),
        )

        status_title = Label(
            text="СОСТОЯНИЕ СИСТЕМЫ",
            color=MUTED,
            font_size="10sp",
            bold=True,
            halign="left",
            size_hint_y=None,
            height=dp(20),
        )

        status_title.bind(
            size=lambda inst, val: setattr(
                inst,
                "text_size",
                val,
            )
        )

        status_row = BoxLayout(
            spacing=dp(8),
        )

        self.status_lbl = Label(
            text="●  Не выполнен вход",
            color=WHITE,
            font_size="14sp",
            bold=True,
            halign="left",
        )

        self.counter_lbl = Label(
            text="0 отправлено",
            color=BLUE,
            font_size="12sp",
            bold=True,
            halign="right",
            size_hint_x=0.55,
        )

        status_row.add_widget(self.status_lbl)
        status_row.add_widget(self.counter_lbl)

        self.timer_lbl = Label(
            text="Следующая отправка: —",
            color=MUTED,
            font_size="11sp",
            halign="left",
        )

        status_card.add_widget(status_title)
        status_card.add_widget(status_row)
        status_card.add_widget(self.timer_lbl)

        content.add_widget(status_card)

        # Аккаунт
        content.add_widget(
            self.section_title("АККАУНТ TELEGRAM")
        )

        account_card = Card(
            orientation="vertical",
            size_hint_y=None,
            height=dp(112),
        )

        self.phone_input = self.make_input(
            text=self.saved.get("phone", "+380"),
            hint="Номер телефона (+380...)",
            height=dp(43),
        )

        account_card.add_widget(self.phone_input)

        auth_row = BoxLayout(
            size_hint_y=None,
            height=dp(43),
            spacing=dp(8),
        )

        self.login_btn = TGASButton(
            text="Войти",
            accent=True,
        )

        self.logout_btn = TGASButton(
            text="Выйти",
        )

        self.login_btn.bind(
            on_press=self.on_login
        )

        self.logout_btn.bind(
            on_press=self.on_logout
        )

        auth_row.add_widget(self.login_btn)
        auth_row.add_widget(self.logout_btn)

        account_card.add_widget(auth_row)

        content.add_widget(account_card)

        # Чаты
        content.add_widget(
            self.section_title("ПОЛУЧАТЕЛИ")
        )

        chats_card = Card(
            orientation="vertical",
            size_hint_y=None,
            height=dp(174),
        )

        self.chat_inputs = []

        saved_chats = self.saved.get("chats", [])

        if not isinstance(saved_chats, list):
            saved_chats = []

        for i in range(MAX_CHATS):

            value = (
                saved_chats[i]
                if i < len(saved_chats)
                else ""
            )

            inp = self.make_input(
                text=str(value),
                hint=f"Чат {i + 1} — ссылка или @username",
                height=dp(43),
            )

            self.chat_inputs.append(inp)
            chats_card.add_widget(inp)

        content.add_widget(chats_card)

        # Сообщение
        content.add_widget(
            self.section_title("СООБЩЕНИЕ")
        )

        message_card = Card(
            orientation="vertical",
            size_hint_y=None,
            height=dp(125),
        )

        self.msg_input = TextInput(
            text=self.saved.get("text", ""),
            hint_text="Введите текст сообщения...",
            multiline=True,
            background_normal="",
            background_active="",
            background_color=(0.035, 0.05, 0.085, 1),
            foreground_color=WHITE,
            hint_text_color=MUTED,
            cursor_color=BLUE,
            selection_color=(0.1, 0.35, 0.8, 0.5),
            font_size="13sp",
            padding=dp(10),
        )

        message_card.add_widget(self.msg_input)

        content.add_widget(message_card)

        # Настройки
        content.add_widget(
            self.section_title("НАСТРОЙКИ")
        )

        config_card = Card(
            orientation="vertical",
            size_hint_y=None,
            height=dp(105),
        )

        config_row = BoxLayout(
            size_hint_y=None,
            height=dp(42),
            spacing=dp(8),
        )

        try:
            saved_interval = max(
                MIN_INTERVAL_SEC,
                int(self.saved.get("interval", MIN_INTERVAL_SEC)),
            )
        except Exception:
            saved_interval = MIN_INTERVAL_SEC

        self.interval_input = self.make_input(
            text=str(saved_interval),
            hint="Интервал в секундах",
            height=dp(42),
        )

        self.interval_input.input_filter = "int"

        config_row.add_widget(self.interval_input)

        jitter_box = BoxLayout(
            spacing=dp(5),
            size_hint_x=0.8,
        )

        jitter_label = Label(
            text="+0–15 сек",
            color=WHITE,
            font_size="11sp",
        )

        self.jitter_switch = Switch(
         active=bool(self.saved.get("jitter", True)),
        )

        jitter_box.add_widget(jitter_label)
        jitter_box.add_widget(self.jitter_switch)

        config_row.add_widget(jitter_box)

        config_card.add_widget(config_row)

        config_hint = Label(
            text="Минимальный интервал — 60 секунд",
            color=MUTED,
            font_size="10sp",
            halign="left",
        )

        config_card.add_widget(config_hint)

        content.add_widget(config_card)

        # Управление
        content.add_widget(
            self.section_title("УПРАВЛЕНИЕ")
        )

        action_card = Card(
            orientation="vertical",
            size_hint_y=None,
            height=dp(108),
        )

        action_row = BoxLayout(
            size_hint_y=None,
            height=dp(46),
            spacing=dp(8),
        )

        self.start_btn = TGASButton(
            text="ЗАПУСТИТЬ",
            accent=True,
            disabled=True,
        )

        self.stop_btn = TGASButton(
            text="ОСТАНОВИТЬ",
            danger=True,
            disabled=True,
        )

        self.start_btn.bind(
            on_press=self.start_sending
        )

        self.stop_btn.bind(
            on_press=self.on_stop
        )

        action_row.add_widget(self.start_btn)
        action_row.add_widget(self.stop_btn)

        action_card.add_widget(action_row)

        self.journal_btn = TGASButton(
            text="ОТКРЫТЬ ЖУРНАЛ",
            size_hint_y=None,
            height=dp(38),
        )

        self.journal_btn.bind(
            on_press=self.show_journal
        )

        action_card.add_widget(self.journal_btn)

        content.add_widget(action_card)

        # Нижняя подпись
        footer = Label(
            text="TGAS  •  TELEGRAM AUTOMATION",
            color=(0.27, 0.34, 0.46, 1),
            font_size="9sp",
            size_hint_y=None,
            height=dp(28),
        )

        content.add_widget(footer)

        scroll.add_widget(content)
        root.add_widget(scroll)

        return root

    def update_main_bg(self, root):
        self.main_bg.pos = root.pos
        self.main_bg.size = root.size

    # -----------------------------------------------------
    # ЭЛЕМЕНТЫ ИНТЕРФЕЙСА
    # -----------------------------------------------------

    def section_title(self, text):
        label = Label(
            text=text,
            color=BLUE,
            font_size="10sp",
            bold=True,
            halign="left",
            size_hint_y=None,
            height=dp(19),
        )

        label.bind(
            size=lambda inst, val: setattr(
                inst,
                "text_size",
                val,
            )
        )

        return label

    def make_input(self, text="", hint="", height=None):

        return TextInput(
            text=text,
            hint_text=hint,
            multiline=False,
            size_hint_y=None,
            height=height or dp(42),
            background_normal="",
            background_active="",
            background_color=(0.035, 0.05, 0.085, 1),
            foreground_color=WHITE,
            hint_text_color=MUTED,
            cursor_color=BLUE,
            selection_color=(0.1, 0.35, 0.8, 0.5),
            font_size="13sp",
            padding=(dp(11), dp(11)),
        )

    # -----------------------------------------------------
    # ЖУРНАЛ
    # -----------------------------------------------------

    def add_log(self, text):

        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {text}"

        def apply_log(_dt):
            self.log_lines.append(line)
            self.log_lines = self.log_lines[-120:]

            if hasattr(self, "journal_label"):
                self.journal_label.text = "\n".join(
                    self.log_lines
                )

        Clock.schedule_once(apply_log, 0)

    def show_journal(self, *_):

        content = BoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(8),
        )

        self.journal_label = Label(
            text="\n".join(self.log_lines) or "Журнал пуст.",
            color=WHITE,
            font_size="11sp",
            halign="left",
            valign="top",
            size_hint_y=None,
        )

        self.journal_label.bind(
            texture_size=lambda inst, val: setattr(
                inst,
                "height",
                val[1] + dp(10),
            )
        )

        self.journal_label.bind(
            width=lambda inst, val: setattr(
                inst,
                "text_size",
                (val, None),
            )
        )

        scroll = ScrollView()
        scroll.add_widget(self.journal_label)

        close_btn = TGASButton(
            text="ЗАКРЫТЬ",
            accent=True,
            size_hint_y=None,
            height=dp(43),
        )

        content.add_widget(scroll)
        content.add_widget(close_btn)

        popup = Popup(
            title="ЖУРНАЛ TGAS",
            content=content,
            size_hint=(0.92, 0.75),
            separator_color=BLUE,
            background_color=BG,
        )

        close_btn.bind(
            on_press=lambda *_: popup.dismiss()
        )

        popup.open()

    # -----------------------------------------------------
    # ASYNCIO
    # -----------------------------------------------------

    def _run_async_loop(self):

        try:
            asyncio.set_event_loop(self.loop)
            self.loop.run_forever()

        except Exception as exc:
            self.add_log(
                f"Ошибка цикла asyncio: {exc}"
            )

    # -----------------------------------------------------
    # СТАТУС
    # -----------------------------------------------------

    def set_status(self, text, logged_in):

        def apply_status(_dt):

            self.status_lbl.text = f"●  {text}"

            if not self.sending:
                self.start_btn.disabled = not logged_in

        Clock.schedule_once(apply_status, 0)

    # -----------------------------------------------------
    # СОХРАНЕНИЕ ФОРМЫ
    # -----------------------------------------------------

    def persist_form(self):

        save_local_settings(
            self.settings_path,
            {
                "phone": self.phone_input.text.strip(),
                "chats": [
                    inp.text.strip()
                    for inp in self.chat_inputs[:MAX_CHATS]
                ],
                "text": self.msg_input.text.strip(),
                "interval": self.interval_input.text.strip(),
                "jitter": bool(self.jitter_switch.active),
            },
        )

    # -----------------------------------------------------
    # ОКНО ВВОДА КОДА
    # -----------------------------------------------------

    def ask_input_sync(
        self,
        title,
        hint,
        password=False,
    ):

        result = {"value": None}
        event = threading.Event()

        def open_popup(_dt):

            content = BoxLayout(
                orientation="vertical",
                padding=dp(12),
                spacing=dp(10),
            )

            inp = self.make_input(
                hint=hint,
                height=dp(45),
            )

            inp.password = password

            buttons = BoxLayout(
                size_hint_y=None,
                height=dp(43),
                spacing=dp(8),
            )

            ok_btn = TGASButton(
                text="ПОДТВЕРДИТЬ",
                accent=True,
            )

            cancel_btn = TGASButton(
                text="ОТМЕНА",
            )

            buttons.add_widget(cancel_btn)
            buttons.add_widget(ok_btn)

            content.add_widget(inp)
            content.add_widget(buttons)

            popup = Popup(
                title=title,
                content=content,
                size_hint=(0.9, 0.35),
                auto_dismiss=False,
                separator_color=BLUE,
                background_color=BG,
            )

            def on_ok(_btn):
                result["value"] = (
                    inp.text.strip() or None
                )
                popup.dismiss()
                event.set()

            def on_cancel(_btn):
                result["value"] = None
                popup.dismiss()
                event.set()

            ok_btn.bind(on_press=on_ok)
            cancel_btn.bind(on_press=on_cancel)

            popup.open()

        Clock.schedule_once(open_popup, 0)
        event.wait()

        return result["value"]

    # -----------------------------------------------------
    # ПУТЬ К СЕССИИ
    # -----------------------------------------------------

    def session_path(self, phone):

        digits = "".join(
            ch for ch in phone
            if ch.isdigit()
        )

        return os.path.join(
            self.user_data_dir,
            f"tg_mobile_{digits or 'user'}",
        )

    # -----------------------------------------------------
    # ВХОД
    # -----------------------------------------------------

    def on_login(self, _btn):

        if TELETHON_IMPORT_ERROR or TelegramClient is None:
    self.add_log("ОШИБКА ИМПОРТА TELETHON:")

    error_text = str(
        TELETHON_IMPORT_ERROR or "TelegramClient is None"
    )

    for line in error_text.splitlines():
        self.add_log(line)

    return

        phone = self.phone_input.text.strip()

        if len(
            "".join(
                ch for ch in phone
                if ch.isdigit()
            )
        ) < 7:
            self.add_log(
                "Введите корректный номер телефона."
            )
            return

        self.persist_form()

        self.set_status(
            "Подключение...",
            False,
        )

        asyncio.run_coroutine_threadsafe(
            self.do_login(
                phone,
                self.session_path(phone),
            ),
            self.loop,
        )

    async def do_login(self, phone, sess):

        try:

            if self.client and self.client.is_connected():
                await self.client.disconnect()

            client = TelegramClient(
                sess,
                DEFAULT_API_ID,
                DEFAULT_API_HASH,
            )

            await client.connect()

            if not await client.is_user_authorized():

                await client.send_code_request(phone)

                code = self.ask_input_sync(
                    "Код Telegram",
                    "Введите код подтверждения",
                )

                if not code:
                    self.add_log("Вход отменён.")
                    self.set_status(
                        "Не выполнен вход",
                        False,
                    )
                    return

                try:
                    await client.sign_in(
                        phone=phone,
                        code=code,
                    )

                except SessionPasswordNeededError:

                    pwd = self.ask_input_sync(
                        "Облачный пароль",
                        "Введите пароль 2FA",
                        password=True,
                    )

                    if not pwd:
                        self.add_log(
                            "Не введён пароль 2FA."
                        )
                        self.set_status(
                            "Не выполнен вход",
                            False,
                        )
                        return

                    await client.sign_in(password=pwd)

            self.client = client

            me = await client.get_me()

            tag = (
                f"@{me.username}"
                if me.username
                else (me.first_name or "Аккаунт")
            )

            self.set_status(
                f"Подключён: {tag}",
                True,
            )

            self.persist_form()

            self.add_log(
                f"Вход выполнен: {tag}."
            )

        except Exception as exc:

            self.set_status(
                "Ошибка входа",
                False,
            )

            self.add_log(
                f"Ошибка входа: {exc}"
            )

    # -----------------------------------------------------
    # ВЫХОД
    # -----------------------------------------------------

    def on_logout(self, _btn):

        phone = self.phone_input.text.strip()

        asyncio.run_coroutine_threadsafe(
            self.do_logout(phone),
            self.loop,
        )

    async def do_logout(self, phone):

        self.sending = False

        sess = self.session_path(phone)

        if self.client:

            try:
                await self.client.log_out()
            except Exception:
                pass

            try:
                await self.client.disconnect()
            except Exception:
                pass

            self.client = None

        for ext in (
            ".session",
            ".session-journal",
        ):

            fpath = f"{sess}{ext}"

            if os.path.exists(fpath):
                try:
                    os.remove(fpath)
                except OSError:
                    pass

        Clock.schedule_once(
            lambda _dt: setattr(
                self.stop_btn,
                "disabled",
                True,
            ),
            0,
        )

        self.set_status(
            "Не выполнен вход",
            False,
        )

        self.add_log("Сессия удалена.")

    # -----------------------------------------------------
    # ОБРАБОТКА ЧАТОВ
    # -----------------------------------------------------

    @staticmethod
    def parse_chat(raw):

        val = raw.strip()

        if val.lstrip("-").isdigit():
            return int(val)

        for prefix in (
            "https://t.me/",
            "http://t.me/",
        ):

            if val.startswith(prefix):

                slug = val.removeprefix(
                    prefix
                ).strip("/")

                if (
                    slug
                    and not slug.startswith("+")
                    and not slug.startswith("joinchat")
                ):
                    return slug

        return (
            val.lstrip("@")
            if val.startswith("@")
            else val
        )

    # -----------------------------------------------------
    # ЗАПУСК
    # -----------------------------------------------------

    def start_sending(self, _btn):

        if not self.client:
            self.add_log(
                "Сначала войдите в аккаунт."
            )
            return

        raw_chats = [
            inp.text.strip()
            for inp in self.chat_inputs[:MAX_CHATS]
            if inp.text.strip()
        ]

        message = self.msg_input.text.strip()

        try:
            interval = int(
                self.interval_input.text.strip()
                or MIN_INTERVAL_SEC
            )
        except ValueError:
            interval = MIN_INTERVAL_SEC

        if interval < MIN_INTERVAL_SEC:
            interval = MIN_INTERVAL_SEC
            self.interval_input.text = str(
                MIN_INTERVAL_SEC
            )

        if not raw_chats:
            self.add_log(
                "Укажите хотя бы один чат."
            )
            return

        if not message:
            self.add_log(
                "Введите текст сообщения."
            )
            return

        self.persist_form()

        self.sending = True
        self.sent_count = 0

        self.counter_lbl.text = "0 отправлено"

        self.start_btn.disabled = True
        self.stop_btn.disabled = False

        self.add_log(
            f"Запуск: {len(raw_chats)} чат(а)."
        )

        asyncio.run_coroutine_threadsafe(
            self.send_loop(
                raw_chats,
                message,
                interval,
                bool(self.jitter_switch.active),
            ),
            self.loop,
        )

    # -----------------------------------------------------
    # ОСТАНОВКА
    # -----------------------------------------------------

    def on_stop(self, _btn):

        self.sending = False

        self.add_log(
            "Останавливаю отправку..."
        )

    # -----------------------------------------------------
    # ЦИКЛ РАБОТЫ
    # -----------------------------------------------------

    async def send_loop(
        self,
        raw_chats,
        message,
        interval,
        use_jitter,
    ):

        try:

            entities = []

            for raw_chat in raw_chats:

                try:
                    entity = await self.client.get_entity(
                        self.parse_chat(raw_chat)
                    )

                    entities.append(
                        (raw_chat, entity)
                    )

                except Exception as exc:

                    self.add_log(
                        f"Чат недоступен: {raw_chat}: {exc}"
                    )

            if not entities:
                self.add_log(
                    "Нет доступных чатов."
                )
                return

            while self.sending:

                for idx, (raw_chat, entity) in enumerate(entities):

                    if not self.sending:
                        break

                    try:

                        await self.client.send_message(
                            entity,
                            message=message,
                        )

                        self.sent_count += 1
                        count = self.sent_count

                        Clock.schedule_once(
                            lambda _dt, c=count: setattr(
                                self.counter_lbl,
                                "text",
                                f"{c} отправлено",
                            ),
                            0,
                        )

                        self.add_log(
                            f"[{raw_chat}] Отправлено."
                        )

                    except FloodWaitError as exc:

                        self.add_log(
                            f"Telegram ограничил отправку: {exc.seconds} сек."
                        )

                        await asyncio.sleep(
                            max(exc.seconds, MIN_INTERVAL_SEC)
                        )

                    except Exception as exc:

                        self.add_log(
                            f"[{raw_chat}] Ошибка: {exc}"
                        )

                    if (
                        idx < len(entities) - 1
                        and self.sending
                    ):
                        await asyncio.sleep(2)

                if not self.sending:
                    break

                extra = (
                    random.randint(0, 15)
                    if use_jitter
                    else 0
                )

                wait_total = max(
                    MIN_INTERVAL_SEC,
                    interval + extra,
                )

                for remaining in range(
                    wait_total,
                    0,
                    -1,
                ):

                    if not self.sending:
                        break

                    Clock.schedule_once(
                        lambda _dt, rem=remaining: setattr(
                            self.timer_lbl,
                            "text",
                            f"Следующая отправка: {rem} сек",
                        ),
                        0,
                    )

                    await asyncio.sleep(1)

        except Exception as exc:

            self.add_log(
                f"Ошибка цикла: {exc}"
            )

        finally:

            self.sending = False

            def reset_ui(_dt):

                self.start_btn.disabled = (
                    self.client is None
                )

                self.stop_btn.disabled = True

                self.timer_lbl.text = (
                    "Следующая отправка: —"
                )

            Clock.schedule_once(
                reset_ui,
                0,
            )

            self.add_log(
                "Работа остановлена."
            )


if __name__ == "__main__":
    TGASApp().run()
