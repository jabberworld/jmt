# Project agent instructions
<!-- CODE_BRAIN_MANDATORY -->
## Code Brain MCP - Mandatory when loaded

Use Code Brain MCP first for substantive tasks in this project.

- Start with `start_task(runIntake=true)` or `neural_sync`.
- Use `agent_plan` before `agent_code` for chunk and deep work.
- Use `memory_retrieve` at intake and `memory_store` at task end.
- Use `uncertainty_guard` before storing conclusions.
- Disable duplicate MCPs with `get_superseded_mcps`.
<!-- CODE_BRAIN_MANDATORY -->

# Jabber Mail Transport (архитектура)

Этот документ описывает архитектуру проекта Jabber Mail Transport (JMT) —
XMPP-компонента-шлюза между Jabber и электронной почтой. Он предназначен для
последующих агентов, работающих с этим кодом: обзор, структура, модель
исполнения, ключевые потоки и договорённости. Подробные протоколы, данные и
сигнатуры см. в `SPEC.md`.

## Обзор

JMT — это внешний XMPP-компонент (XEP-0114), который:

- принимает регистрацию почтовых аккаунтов (IMAP, POP3, SMTP) через формы
  `jabber:iq:register` и ad-hoc команды XEP-0050;
- периодически (или через IMAP IDLE) проверяет почтовые ящики и уведомляет
  пользователя о новых письмах в чат, создавая виртуальные контакты
  «отправитель@домен@транспорт»;
- позволяет отправлять электронную почту прямо из окна чата;
- управляется как через чат-меню, так и через ad-hoc команды (включая
  админ-команды: рестарт, выключение, объявления).

Реализация — современный rewrite оригинального транспорта JMC/JCL 2019 года.
Версия — `1.0.0` (`config.__version__`).

## Стек и зависимости

- **Python 3** (asyncio; внешний компонент на `slixmpp.ComponentXMPP`).
- **slixmpp** — единственная внешняя библиотека, обязательная для XMPP.
  Используются плагины: `xep_0004`, `xep_0030`, `xep_0050`, `xep_0085`, `xep_0184`
  (список `PLUGIN_WHITELIST` в `jabber/component.py`). XEP-0439 (Quick Response)
  реализован вручную (`jabber/quick_response.py`), отдельного плагина нет.
- **cryptography** (Fernet) — опционально, только для шифрования хранимых
  паролей (`[security] encrypt_passwords`). Без неё транспорт работает в
  pass-through режиме.
- **sqlite3** (stdlib), **imaplib/poplib/smtplib** (stdlib) — хранилище и почта.

Стиль кода: PEP8, отступ 4 пробела, строковые литералы в двойных кавычках,
без аннотаций типов, docstring-модули со «смысловыми» комментариями. Логирование
через `logging.getLogger("jmt.<module>")`.

## Структура каталогов

```
jmt/
├── jmt.py                  # Entry point: CLI, logging, сигналы, цикл запуска/рестарта
├── config.py               # Чтение/запись INI-конфигурации (Config), секции и дефолты
├── jmt.conf                # Пример конфигурации (живой файл)
├── jmt.conf.example        # Обезличенный образец конфигурации для развёртывания
├── jmt.service             # systemd unit (User/Group=jmt, WorkingDirectory=/service/jmt)
├── crypto.py               # Шифрование паролей (Fernet, префикс "#1:", master key)
├── xmlhelpers.py           # Вспомогательные функции для XML деревьев (x:data)
├── lang.py                 # Локализация: классы en/ru/uk со всеми строками
├── model/
│   ├── db.py               # SQLite: схема, Database, set_db/conn(), миграции
│   └── account.py          # Модели User/Account/LegacyJID, валидация, метаданные форм
├── jabber/
│   ├── component.py        # MailComponent(ComponentXMPP): сборка, обработчики, API отправки
│   ├── account_manager.py  # Формы регистрации, CRUD аккаунтов, работа с паролями
│   ├── commands.py         # XEP-0050 ad-hoc команды (пользователь + админ)
│   ├── dialog.py           # Текстовое чат-меню (команды reg/mod/del/smtp/lang/get/pass/help)
│   ├── quick_response.py  # XEP-0439 Quick Response (генерация <response/>)
│   ├── message.py          # Маршрутизация входящих сообщений, отправка почты, пароли
│   ├── presence.py         # Presence: online-трекинг, авто-подписка, статусы
│   ├── feeder.py           # Периодическая проверка почты + IMAP IDLE + генерация писем
│   ├── register.py         # jabber:iq:register (get/set, формы, remove)
│   ├── gateway.py          # jabber:iq:gateway (XEP-0100), кодирование адресов
│   ├── disco.py            # XEP-0030 service discovery (глобальные обработчики)
│   └── vcard.py            # vcard-temp для транспорта и контактов-аккаунтов
└── mail/
    ├── imap.py             # IMAPAccountDriver (блокирующий, через executor)
    ├── pop3.py             # POP3AccountDriver (блокирующий, через executor)
    └── smtp.py             # SMTPAccountDriver (отправка)
```

## Модель исполнения

- **Процесс**: `jmt.py` создаёт `Config`, настраивает шифрование
  (`_configure_encryption`), в бесконечном цикле создаёт `MailComponent`,
  вызывает `component.connect()` и `run_forever()`. При неожиданной ошибке —
  пауза 60 с и рестарт; при `restart=True` — перезапуск сразу. SIGINT/SIGTERM
  обрабатываются вручную.
- **Событийный цикл**: все обработчики slixmpp асинхронные. Один компонент —
  один event loop (`component.loop`). После дисконнекта точку входного цикла
  перекидывают через `loop.call_later(1|60, loop.stop)`.
- **Блокирующая работа**: почтовые драйверы (IMAP/POP3/SMTP) синхронные и
  «долгие», поэтому вызываются только через
  `asyncio.get_event_loop().run_in_executor(None, func, ...)` (см. `feeder.py`,
  `message.py`, `disco.py`).
- **SQLite**: каждое обращение открывает собственное соединение через
  `model.db.conn()` (процессно-глобальный `Database`). Включены
  `PRAGMA foreign_keys = ON` и `journal_mode = WAL`.
- **Фоновая работа**: `Feeder` — один периодический тик каждые
  `component.time_unit` (60 с) и supervisor для IMAP IDLE (каждые 30 с).
  Между проверками одного счёта нет двойного запуска
  (`_checking`/`_scheduled_checks`).

## Ключевые потоки данных

1. **Регистрация аккаунта**
   `jabber:iq:register` get → форма `x:data`; set → `MailAccountManager.handle_set_register`
   → `apply_registration_values` → `model.apply_form_to_account` (создание/обновление,
   политика паролей) → сообщения об успехе, welcome-сообщение (для первого аккаунта),
   stanzas подписки на сервисный контакт. Эквивалентный путь — chat-диалог (`reg`)
   и команда XEP-0050 `new-account`.

2. **Новая почта → уведомление**
   Тик `Feeder` (или IDLE-событие, или ручной «get») → `check_account` →
   `_check_account_sync` в executor → список новых писем → `_notify_new_mail`:
   - `mail_processing = per_email`: на каждый адрес отправителя создаётся
     контакт `sender%domain@transport` (XEP-0100-кодирование), вносится в
     `legacy_jids`, отсылается subscribe/available + сообщение;
   - `mail_processing = all`: одно итоговое сообщение (или сводка) от сервисного JID.
   Контакты получают presence в зависимости от статуса пользователя.

3. **Отправка почты**
   Входящее сообщение адресуется либо конкретному SMTP-аккаунту
   (`name@transport`), либо email-адресу (`user@domain@transport`), либо с
   явными заголовками `To:/Cc:/Bcc:/Subject:`. Асинхронно уходит
   `SMTPAccountDriver.send_mail`; пользователю возвращается отчёт
   (`send_mail_ok`/`send_mail_error`). Используется SMTP-аккаунт, отмеченный
   `default_account`, иначе первый из списка.

4. **Пароли (session vs stored)**
   Пароль аккаунта доступен через `Account.password` (сессионный приоритетнее
   хранимого; хранимый прозрачно расшифровывается). Установка: чат-команда
   `pass`, ad-hoc команда `set-session-password`, ответ на запрос
   (`Subject: JMC: request for password`). Если `store_password` выключен —
   пароль только в памяти процесса (`_SESSION_PASSWORDS`).

5. **Presence**
   Пользователь считается online, пока онлайн хотя бы один его ресурс:
   `online_resources` хранит `bare JID → набор ресурсов`. Первое availability →
   online-действия (статусы контактов, уведомление о недостающих паролях,
   немедленная проверка почты, ответный presence сервиса со списком аккаунтов);
   availability с других ресурсов только добавляет ресурс. Offline-переход —
   только при уходе последнего ресурса (`handle_unavailable`), промежуточные
   unavailable игнорируются. Подписки на аккаунты и gateway-контакты
   авто-одобряются.

   При подписке на сам транспорт роли JID разделены: `subscribe`/`subscribed`
   отправляются от bare JID транспорта (в ростере один bare-контакт), а
   `available` — от `get_service_jid()` (с ресурсом `jmt`), чтобы клиент видел
   ресурс и мог адресовать ему команды. Так же поступает
   `service_contact_stanzas()`.

6. **Диалоговые меню (XEP-0439 Quick Response)**
   Сообщения чат-меню и справка дополняются элементами
   `<response xmlns="urn:xmpp:tmp:quick-response" value="..." label="..."/>`;
   выбор клиента приходит как обычный текст `<body>` и разбирается текущим
   диалогом. `value` — то, что уйдёт в тело (токен команды или номер пункта),
   а `label` — короткая локализованная подпись из `quick_labels` языковых
   классов (`lang.py`), которую возвращает `quick_label()`. Подписи не зависят
   от структуры меню: команды (`mod`→«Изм.»/«Edit»), языки (`Eng`/`Рус`/`Укр`),
   поля формы, опции list-single, `Да`/`Нет`, `Выход`/`Exit`. Где смысловой
   подписи нет (список аккаунтов), label = номер пункта. Свободный текстовый
   ввод (имя, пароль, host) кнопок не получает.

## Паттерны и инварианты

- **Все пользовательские строки** — только через lang-классы (`en`, `ru`, `uk`).
  Никаких хардкод-строк в логике.
- **Аккаунт адресуется** как ноды `service/TYPE/name` (disco/register) и как
  JID `name@transport`; email-адреса кодируются `@`→`%` (и обратно).
- **Валидация формы** — через post-функции из `model.account` (бросают
  `FieldError` с именем поля); применяются одинаково для register, команд и диалога.
- **XEP-0050 контракт**: обработчик возвращает `session` со словарными полями
  `payload` (Form), `next` (continuation), `has_next`, `allow_complete`,
  `notes = [(note_type, text)]`, `form_answers`.
- **Session в XEP-0050** — словарь, не объект; состояние сохраняется вручную
  (например, `session["account_type"]`, `session["manage_account"]`,
  `session["pass_account"]`).
- **Обращения к БД** — только через `model.*`; модули не строят SQL вне `model/`.
- **Пароли в БД**: префикс `#1:` + Fernet-токен; `""`/`None` = нет пароля.
  Сессионные пароли никогда не персистятся.

## Как запускать и проверять

```sh
# запуск компонента
python3 jmt.py -c jmt.conf          # или без -c (берётся jmt.conf рядом)
python3 jmt.py -d -c jmt.conf       # debug-логи

# после изменений проверить компиляцию
python3 -m compileall -q jmt.py config.py crypto.py xmlhelpers.py lang.py \
  model jabber mail

# сквозной smoke-тест фичи (45 проверок)
python3 /tmp/jmt-smoke/smoke.py
```

Требование при работе: всегда запускать `compileall` и smoke-тест после
изменений кода и не ломать контракт session-объекта XEP-0050.

## Коммиты

- Автор коммита включает агента и модель, создавшую изменение, в формате
  `opencode (<модель>)`; для текущей модели — `opencode (deepseek-v4.1-flash)`.
- Email автора — `opencode@localhost`, если не задан иной.
- Identity задаётся только для конкретного коммита, без изменения конфигурации
  Git:

  ```sh
  git -c user.name="opencode (deepseek-v4.1-flash)" \
      -c user.email=opencode@localhost commit -m "…"
  ```

- Опубликованные коммиты не переписываются (`amend`/force-push) без явного
  запроса.
