
import asyncio
import json
import os
import random
import threading
import time
import traceback

from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.switch import Switch
from kivy.uix.textinput import TextInput

TELETHON_IMPORT_ERROR = None
try:
    from telethon import TelegramClient
    from telethon.errors import FloodWaitError, SessionPasswordNeededError
except Exception as exc:
    TelegramClient = None
    FloodWaitError = Exception
    SessionPasswordNeededError = Exception
    TELETHON_IMPORT_ERROR = f"{exc}\n{traceback.format_exc()}"

APP_TITLE = "TGAS - TG Auto Sender"
MIN_INTERVAL_SEC = 60
MAX_CHATS = 3
DEFAULT_API_ID = 2040
DEFAULT_API_HASH = "b18441a1ff607e10a989891a5462e627"


def load_local_settings(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_local_settings(path: str, payload: dict):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


class TGASApp(App):
    title = APP_TITLE

    def build(self):
        try:
            os.makedirs(self.user_data_dir, exist_ok=True)
            self.settings_path = os.path.join(self.user_data_dir, "tgas_mobile_settings.json")
            saved = load_local_settings(self.settings_path)

            saved_chats = saved.get("chats", [])
            if not isinstance(saved_chats, list):
                saved_chats = []

            saved_interval = saved.get("interval", MIN_INTERVAL_SEC)
            try:
                saved_interval = max(MIN_INTERVAL_SEC, int(saved_interval))
            except Exception:
                saved_interval = MIN_INTERVAL_SEC

            self.client = None
            self.sending = False
            self.sent_count = 0
            self._log_scroll = None

            root = BoxLayout(orientation="vertical", padding=10, spacing=8)

            # Статус и счётчики
            top_bar = BoxLayout(size_hint_y=None, height=34, spacing=8)
            self.status_lbl = Label(
                text="Статус: не выполнен вход",
                halign="left",
                valign="middle",
            )
            self.status_lbl.bind(size=self._sync_text_size)
            self.counter_lbl = Label(text="Отправлено: 0", size_hint_x=0.45)
            top_bar.add_widget(self.status_lbl)
            top_bar.add_widget(self.counter_lbl)
            root.add_widget(top_bar)

            self.timer_lbl = Label(
                text="Следующая: —",
                size_hint_y=None,
                height=26,
                halign="left",
            )
            self.timer_lbl.bind(size=self._sync_text_size)
            root.add_widget(self.timer_lbl)

            # Аккаунт
            self.phone_input = TextInput(
                text=saved.get("phone", "+380"),
                hint_text="Номер (+380...)",
                multiline=False,
                size_hint_y=None,
                height=42,
            )
            root.add_widget(self.phone_input)

            auth_row = BoxLayout(size_hint_y=None, height=42, spacing=8)

            self.login_btn = Button(text="Войти")
            self.login_btn.bind(on_press=self.on_login)

            self.logout_btn = Button(text="Выйти")
            self.logout_btn.bind(on_press=self.on_logout)

            auth_row.add_widget(self.login_btn)
            auth_row.add_widget(self.logout_btn)
            root.add_widget(auth_row)

            # Чаты
            self.chat_inputs = []

            for i in range(MAX_CHATS):
                val = saved_chats[i] if i < len(saved_chats) else ""

                inp = TextInput(
                    text=str(val),
                    hint_text=f"Чат {i + 1}: ссылка или @username",
                    multiline=False,
                    size_hint_y=None,
                    height=40,
                )

                self.chat_inputs.append(inp)
                root.add_widget(inp)

            # Сообщение
            self.msg_input = TextInput(
                text=saved.get("text", ""),
                hint_text="Текст сообщения",
                multiline=True,
                size_hint_y=None,
                height=80,
            )
            root.add_widget(self.msg_input)

            # Интервал и разброс
            cfg_row = BoxLayout(size_hint_y=None, height=40, spacing=8)

            self.interval_input = TextInput(
                text=str(saved_interval),
                hint_text="Интервал (>=60)",
                multiline=False,
                input_filter="int",
            )

            jitter_box = BoxLayout(spacing=6, size_hint_x=0.65)
            jitter_box.add_widget(Label(text="+0–15с"))

            self.jitter_switch = Switch(
                active=bool(saved.get("jitter", True))
            )
            jitter_box.add_widget(self.jitter_switch)

            cfg_row.add_widget(self.interval_input)
            cfg_row.add_widget(jitter_box)
            root.add_widget(cfg_row)

            # Старт / Стоп
            act_row = BoxLayout(size_hint_y=None, height=46, spacing=8)

            self.start_btn = Button(text="Запустить", disabled=True)
            self.start_btn.bind(on_press=self.start_sending)

            self.stop_btn = Button(text="Остановить", disabled=True)
            self.stop_btn.bind(on_press=self.on_stop)

            act_row.add_widget(self.start_btn)
            act_row.add_widget(self.stop_btn)
            root.add_widget(act_row)

            # Журнал
            self.log_label = Label(
                text="",
                size_hint_y=None,
                halign="left",
                valign="top",
                text_size=(None, None),
            )

            self.log_label.bind(
                texture_size=self._update_log_height,
                width=self._update_log_width,
            )

            scroll = ScrollView(size_hint=(1, 1))
            scroll.add_widget(self.log_label)
            self._log_scroll = scroll
            root.add_widget(scroll)

            # Отдельный цикл asyncio
            self.loop = asyncio.new_event_loop()

            threading.Thread(
                target=self._run_async_loop,
                daemon=True,
            ).start()

            if TELETHON_IMPORT_ERROR:
                self.add_log("Ошибка импорта Telethon:")
                self.add_log(TELETHON_IMPORT_ERROR)
            else:
                self.add_log("Готово к запуску.")

            return root

        except Exception as exc:
            err_box = BoxLayout(orientation="vertical", padding=10)
            err_lbl = Label(
                text=f"Ошибка сборки UI:\n{exc}\n\n{traceback.format_exc()}"
            )
            err_box.add_widget(err_lbl)
            return err_box

    def _run_async_loop(self):
        try:
            asyncio.set_event_loop(self.loop)
            self.loop.run_forever()
        except Exception as exc:
            self.add_log(f"Ошибка цикла asyncio: {exc}")

    def _sync_text_size(self, instance, value):
        instance.text_size = (instance.width, None)

    def _update_log_width(self, instance, width):
        instance.text_size = (width, None)

    def _update_log_height(self, instance, texture_size):
        instance.height = texture_size[1] + 10

        if self._log_scroll:
            self._log_scroll.scroll_y = 0

    def add_log(self, text: str):
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {text}"

        def _apply(_dt):
            if hasattr(self, "log_label") and self.log_label:
                lines = (
                    self.log_label.text + "\n" + line
                ).strip().splitlines()[-120:]

                self.log_label.text = "\n".join(lines)

        Clock.schedule_once(_apply, 0)

    def set_status(self, text: str, logged_in: bool):
        def _apply(_dt):
            self.status_lbl.text = f"Статус: {text}"

            if not self.sending:
                self.start_btn.disabled = not logged_in

        Clock.schedule_once(_apply, 0)

    def ask_input_sync(
        self,
        title: str,
        hint: str,
        password: bool = False,
    ) -> str | None:

        result = {"value": None}
        event = threading.Event()

        def _open_popup(_dt):
            content = BoxLayout(
                orientation="vertical",
                padding=10,
                spacing=10,
            )

            inp = TextInput(
                hint_text=hint,
                password=password,
                multiline=False,
                size_hint_y=None,
                height=42,
            )

            btns = BoxLayout(
                size_hint_y=None,
                height=42,
                spacing=8,
            )

            ok_btn = Button(text="OK")
            cancel_btn = Button(text="Отмена")

            btns.add_widget(cancel_btn)
            btns.add_widget(ok_btn)

            content.add_widget(inp)
            content.add_widget(btns)

            popup = Popup(
                title=title,
                content=content,
                size_hint=(0.85, 0.35),
                auto_dismiss=False,
            )

            def on_ok(_btn):
                result["value"] = (inp.text or "").strip() or None
                popup.dismiss()
                event.set()

            def on_cancel(_btn):
                result["value"] = None
                popup.dismiss()
                event.set()

            ok_btn.bind(on_press=on_ok)
            cancel_btn.bind(on_press=on_cancel)

            popup.open()

        Clock.schedule_once(_open_popup, 0)
        event.wait()

        return result["value"]

    def session_path(self, phone: str) -> str:
        digits = "".join(
            ch for ch in phone if ch.isdigit()
        )

        return os.path.join(
            self.user_data_dir,
            f"tg_mobile_{digits or 'user'}",
        )

    def persist_form(self):
        save_local_settings(
            self.settings_path,
            {
                "phone": (self.phone_input.text or "").strip(),
                "chats": [
                    (inp.text or "").strip()
                    for inp in self.chat_inputs[:MAX_CHATS]
                ],
                "text": (self.msg_input.text or "").strip(),
                "interval": (
                    self.interval_input.text
                    or str(MIN_INTERVAL_SEC)
                ).strip(),
                "jitter": bool(self.jitter_switch.active),
            },
        )

    def on_login(self, _btn):
        if TELETHON_IMPORT_ERROR or TelegramClient is None:
            self.add_log("Telethon не загружен — вход недоступен.")
            return

        phone = (self.phone_input.text or "").strip()

        if len("".join(ch for ch in phone if ch.isdigit())) < 7:
            self.add_log("Введите корректный номер телефона.")
            return

        self.persist_form()
        self.set_status("вход...", False)

        asyncio.run_coroutine_threadsafe(
            self.do_login(phone, self.session_path(phone)),
            self.loop,
        )

    async def do_login(self, phone: str, sess: str):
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
                    "Код из Telegram",
                    "Введите код подтверждения",
                )

                if not code:
                    self.add_log("Вход отменён.")
                    self.set_status("не выполнен вход", False)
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
                            "Вход отменён: не введён пароль 2FA."
                        )
                        self.set_status("не выполнен вход", False)
                        return

                    await client.sign_in(password=pwd)

            self.client = client

            me = await client.get_me()
            tag = (
                f"@{me.username}"
                if me.username
                else (me.first_name or "Аккаунт")
            )

            self.set_status(tag, True)
            self.persist_form()
            self.add_log(f"Вход выполнен: {tag}.")

        except Exception as exc:
            self.set_status("ошибка входа", False)
            self.add_log(f"Ошибка входа: {exc}")

    def on_logout(self, _btn):
        phone = (self.phone_input.text or "").strip()

        asyncio.run_coroutine_threadsafe(
            self.do_logout(phone),
            self.loop,
        )

    async def do_logout(self, phone: str):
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

        for ext in (".session", ".session-journal"):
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

        self.set_status("не выполнен вход", False)
        self.add_log("Сессия удалена.")

    @staticmethod
    def parse_chat(raw: str):
        val = raw.strip()

        if val.lstrip("-").isdigit():
            return int(val)

        for prefix in (
            "https://t.me/",
            "http://t.me/",
        ):
            if val.startswith(prefix):
                slug = val.removeprefix(prefix).strip("/")

                if (
                    slug
                    and not slug.startswith("+")
                    and not slug.startswith("joinchat")
                ):
                    return slug

        return val.lstrip("@") if val.startswith("@") else val

    # ИСПРАВЛЕНО: переименован обработчик кнопки.
    # Kivy больше не будет вызывать его как событие запуска приложения.
    def start_sending(self, _btn):
        if not self.client:
            self.add_log("Сначала войдите в аккаунт.")
            return

        raw_chats = [
            (inp.text or "").strip()
            for inp in self.chat_inputs[:MAX_CHATS]
            if (inp.text or "").strip()
        ]

        text = (self.msg_input.text or "").strip()

        try:
            interval = int(
                (
                    self.interval_input.text
                    or str(MIN_INTERVAL_SEC)
                ).strip()
            )
        except ValueError:
            interval = MIN_INTERVAL_SEC

        if interval < MIN_INTERVAL_SEC:
            interval = MIN_INTERVAL_SEC
            self.interval_input.text = str(MIN_INTERVAL_SEC)

        if not raw_chats:
            self.add_log("Укажите хотя бы один чат (до 3).")
            return

        if not text:
            self.add_log("Введите текст сообщения.")
            return

        self.persist_form()
        self.sending = True
        self.sent_count = 0

        self.counter_lbl.text = "Отправлено: 0"
        self.start_btn.disabled = True
        self.stop_btn.disabled = False

        self.add_log(
            f"Старт в {len(raw_chats)} чат(а) (от {interval} сек)."
        )

        asyncio.run_coroutine_threadsafe(
            self.send_loop(
                raw_chats,
                text,
                interval,
                bool(self.jitter_switch.active),
            ),
            self.loop,
        )

    def on_stop(self, _btn):
        self.sending = False
        self.add_log("Останавливаю...")

    async def send_loop(
        self,
        raw_chats: list[str],
        text: str,
        interval: int,
        use_jitter: bool,
    ):
        try:
            entities = []

            for raw_c in raw_chats:
                try:
                    ent = await self.client.get_entity(
                        self.parse_chat(raw_c)
                    )
                    entities.append((raw_c, ent))

                except Exception as exc:
                    self.add_log(
                        f"Чат '{raw_c}' недоступен: {exc}"
                    )

            if not entities:
                self.add_log("Нет доступных чатов.")
                return

            while self.sending:
                for idx, (raw_c, entity) in enumerate(entities):
                    if not self.sending:
                        break

                    try:
                        await self.client.send_message(
                            entity,
                            message=text,
                        )

                        self.sent_count += 1
                        cnt = self.sent_count

                        Clock.schedule_once(
                            lambda _dt, c=cnt: setattr(
                                self.counter_lbl,
                                "text",
                                f"Отправлено: {c}",
                            ),
                            0,
                        )

                        self.add_log(
                            f"[{raw_c}] Отправлено (#{cnt})."
                        )

                    except FloodWaitError as e:
                        wait_sec = max(
                            e.seconds,
                            MIN_INTERVAL_SEC,
                        )

                        self.add_log(
                            f"[{raw_c}] FloodWait: {e.seconds} сек."
                        )

                        for r in range(wait_sec, 0, -1):
                            if not self.sending:
                                return

                            Clock.schedule_once(
                                lambda _dt, rem=r: setattr(
                                    self.timer_lbl,
                                    "text",
                                    f"FloodWait: {rem} сек",
                                ),
                                0,
                            )

                            await asyncio.sleep(1)

                    except Exception as exc:
                        self.add_log(
                            f"[{raw_c}] Ошибка: {exc}"
                        )

                    if idx < len(entities) - 1 and self.sending:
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

                for r in range(wait_total, 0, -1):
                    if not self.sending:
                        break

                    Clock.schedule_once(
                        lambda _dt, rem=r: setattr(
                            self.timer_lbl,
                            "text",
                            f"Следующая: {rem} сек",
                        ),
                        0,
                    )

                    await asyncio.sleep(1)

        except Exception as exc:
            self.add_log(f"Ошибка цикла: {exc}")

        finally:
            self.sending = False

            def _reset_ui(_dt):
                self.start_btn.disabled = self.client is None
                self.stop_btn.disabled = True
                self.timer_lbl.text = "Следующая: —"

            Clock.schedule_once(_reset_ui, 0)
            self.add_log("Отправка остановлена.")


if __name__ == "__main__":
    TGASApp().run()
