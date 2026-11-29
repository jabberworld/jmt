# SPEC.md — Jabber Mail Transport (детальная спецификация)

Полная спецификация транспорта JMT (версия `1.0.0`). По этому документу можно
воссоздать функционально эквивалентную реализацию: конфигурация, схема БД,
протоколы XMPP, ноды и формы, команды, алгоритмы почтовой проверки,
обработка паролей и локализация.

## 1. Общие сведения и термины

- **JMT (Jabber Mail Transport)** — внешний XMPP-компонент (XEP-0114), шлюз
  между Jabber и электронной почтой.
- **Аккаунт (account)** — почтовое подключение пользователя: IMAP, POP3 или
  SMTP. Плюс внутренний тип `globalsmtp` (общий SMTP без login/host-полей,
  используется уровнями администрирования; в диалоге/формах недоступен).
- **Сервисный JID** — JID транспорта (из `[jabber] jid`), обычно с ресурсом
  `contact_resource` (по умолчанию `jmt`). Все исходящие служебные сообщения
  идут с сервисного JID.
- **Контакт-аккаунт** — JID `name@transport`, представляющий конкретный
  аккаунт пользователя (присутствует в ростере).
- **Virtual / gateway contact** — JID `email@transport` с кодированием
  `@`→`%` в адресной части (XEP-0100), представляет конкретного
  отправителя письма.
- **Session password** — пароль, живущий только в памяти процесса.
- **Storage password** — пароль, хранимый в БД (возможно, зашифрованный).

### Реализуемые протоколы

| XEP | Название | Где |
|-----|----------|-----|
| XEP-0004 | Data Forms | формы в register, XEP-0050, `xmlhelpers` |
| XEP-0030 | Service Discovery | `jabber/disco.py` |
| XEP-0033 | Extended Stanza Addressing (reply-to) | `component._make_extended_addresses` |
| XEP-0050 | Ad-Hoc Commands | `jabber/commands.py` |
| XEP-0077 | In-Band Registration | `jabber/register.py` (без плагина) |
| XEP-0085 | Chat State Notifications | `send_chat_state` |
| XEP-0100 | Gateway Interaction | `jabber/gateway.py` |
| XEP-0114 | Jabber Component Protocol | компонент `slixmpp` |
| XEP-0184 | Message Delivery Receipts | `send_receipt`, `request_receipt` |
| XEP-0439 | Quick Response | `jabber/quick_response.py`, `dialog.py`, `message.py` |
| — | `jabber:iq:version` | `component.handle_version_iq` |
| — | `jabber:iq:last` | `component.handle_last_iq` |
| — | `vcard-temp` | `jabber/vcard.py` |

### Адресация

- Аккаунт: `name@transport` (в disco — нода `service/TYPE/name`).
- Типовые ноды disco/register: `service/IMAP`, `service/POP3`, `service/SMTP` и
  их вложенные варианты `service/IMAP/<account>[/<folder>...]`.
- Email-адрес в контакте: `user%domain@transport`
  (`gateway_contact_jid(address, service_jid, resource)`), обратное декодирование
  — `gateway_address(jid)` (распознаёт и `%`, и `@` в node).
- Пространства имён (`jabber/disco.py`):
  `jabber:iq:version`, `jabber:iq:register`, `jabber:iq:gateway`, `jabber:iq:last`,
  `vcard-temp`, `http://jabber.org/protocol/commands`,
  `http://jabber.org/protocol/address` (`jabber/gateway.py`).

## 2. Конфигурация

Классический INI-файл. Путь по умолчанию — `DEFAULT_CONFIG_FILE`
(`jmt.conf` рядом с `config.py`). Создаётся `Config(config_file)`; недочитанные
секции/ключи дополняются дефолтами и **пишутся обратно в файл** при каждом
`set`/`remove_option`. Относительные пути `db_path` и `master_key_file`
разрешаются относительно каталога конфиг-файла.

### `[jabber]`

| Ключ | Дефолт | Назначение |
|------|--------|-----------|
| `jid` | `jmt.@localhost` | JID сервиса |
| `secret` | `""` | секрет компонента (обязателен; без него process exits) |
| `host` | `localhost` | хост сервера для внешнего компонента |
| `port` | `5347` | порт компонента |
| `language` | `en` | язык по умолчанию (en/ru/uk) |

### `[component]`

| Ключ | Дефолт | Назначение |
|------|--------|-----------|
| `admins` | `""` | список admin JID через запятую |
| `db_path` | `jmt.db` | путь к SQLite (относительно каталога конфига) |
| `welcome_message` | `""` | сообщение при первом аккаунте |
| `contact_resource` | `jmt` | ресурс сервисного JID |
| `chat_markers` | `True` | XEP-0184/0085 вкл/выкл |

### `[imap]`, `[pop3]`, `[smtp]`

Дефолты форм регистрации: `<proto>_default_host`, `_port`, `_ssl`,
`_store_password`, `_interval`, `_mailbox` (имap), `_mail_processing`,
для `smtp`: `smtp_default_encryption` (off/tls/starttls), `smtp_default_from`.

| Ключ | Дефолт |
|------|--------|
| `imap_default_port` | `993`, `imap_default_ssl True`, `imap_default_interval 1`, `imap_default_mailbox INBOX`, `imap_default_mail_processing per_email`, `imap_idle True` |
| `pop3_default_port` | `995`, `pop3_default_ssl True`, `pop3_default_interval 1`, `pop3_default_mail_processing per_email` |
| `smtp_default_port` | `587`, `smtp_default_encryption starttls`, `smtp_default_store_password True`, `smtp_default_from ""` |

### `[log]`

Создаётся всегда (дефолтов нет). Включён в `_set_defaults`, но не используется
логикой (логирование настраивается в `jmt.py.setup_logging`).

### `[security]`

| Ключ | Дефолт | Назначение |
|------|--------|-----------|
| `encrypt_passwords` | `True` | шифровать хранимые пароли |
| `master_key_file` | `master.key` | файл ключа Fernet (относительный путь — от каталога конфига) |

### API класса `Config`

`get/get_boolean/get_int(section, option, **kwargs)`, `set`, `remove_option`
(с сохранением), `has_option`, `has_section`, `sections`, `options`,
`__getitem__` (сырой `parser[section]`), `make_dict()`,
`jabber_jid()`, `jabber_secret()`, `jabber_host()`, `jabber_port()`,
`language()`, `admins()` (list), `db_path()` (абсолютный),
`security_encrypt_passwords()`, `master_key_file()` (абсолютный или `None`).
Ошибки обработки: исключение `ConfigError`.

## 3. База данных (SQLite)

Движок: `sqlite3`, соединения через `db.conn()` (процессно-глобальный
`Database`). На каждое обращение — новое соединение, `row_factory = Row`,
`PRAGMA foreign_keys = ON`, `journal_mode = WAL`.

### Схема

```sql
CREATE TABLE users (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    jid              TEXT NOT NULL UNIQUE,
    has_received_motd INTEGER NOT NULL DEFAULT 0,
    language         TEXT
);

CREATE TABLE accounts (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id              INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type                 TEXT NOT NULL,          -- imap|pop3|smtp|globalsmtp
    name                 TEXT NOT NULL,          -- имя аккаунта (уникально на user)
    jid                  TEXT NOT NULL,          -- name@transport
    status               TEXT NOT NULL DEFAULT 'offline',
    error                TEXT,
    enabled              INTEGER NOT NULL DEFAULT 1,
    lastlogin            TEXT,
    chat_action          INTEGER NOT NULL DEFAULT 0,
    online_action        INTEGER NOT NULL DEFAULT 0,
    away_action          INTEGER NOT NULL DEFAULT 0,
    xa_action            INTEGER NOT NULL DEFAULT 0,
    dnd_action           INTEGER NOT NULL DEFAULT 0,
    offline_action       INTEGER NOT NULL DEFAULT 0,
    login                TEXT NOT NULL DEFAULT '',
    password             TEXT,                    -- '#1:'+Fernet или plaintext/None
    host                 TEXT NOT NULL DEFAULT 'localhost',
    port                 INTEGER NOT NULL DEFAULT 110,
    ssl                  INTEGER NOT NULL DEFAULT 0,
    interval             INTEGER NOT NULL DEFAULT 5,   -- минуты
    store_password       INTEGER NOT NULL DEFAULT 1,
    live_email_only      INTEGER NOT NULL DEFAULT 0,
    mail_processing      TEXT NOT NULL DEFAULT 'per_email', -- all|per_email
    lastcheck            INTEGER NOT NULL DEFAULT 0,  -- unix time
    waiting_password_reply INTEGER NOT NULL DEFAULT 0,
    first_check          INTEGER NOT NULL DEFAULT 1,
    mailbox              TEXT NOT NULL DEFAULT 'INBOX',   -- IMAP
    delimiter            TEXT NOT NULL DEFAULT '.',        -- IMAP
    nb_mail              INTEGER NOT NULL DEFAULT 0,       -- POP3
    lastmail             INTEGER NOT NULL DEFAULT 0,       -- POP3
    tls                  INTEGER NOT NULL DEFAULT 0,       -- SMTP
    default_from         TEXT NOT NULL DEFAULT 'nobody@localhost',
    default_account      INTEGER NOT NULL DEFAULT 0,
    UNIQUE(user_id, name)
);
CREATE INDEX idx_accounts_user ON accounts(user_id);

CREATE TABLE pop3_seen (
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    uidl       TEXT NOT NULL,
    seen_at    INTEGER NOT NULL,
    PRIMARY KEY (account_id, uidl)
);

CREATE TABLE legacy_jids (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    legacy_address TEXT,
    jid            TEXT,
    account_id     INTEGER REFERENCES accounts(id) ON DELETE CASCADE
);
CREATE INDEX idx_legacy_jid ON legacy_jids(jid);
```

### Инициализация и миграции (`Database.init()`)

- Создание каталога, `executescript(SCHEMA)` (идемпотентно).
- `ALTER TABLE accounts ADD COLUMN mail_processing ...` если колонки нет
  (добавлена позже основной схемы).
- `ALTER TABLE users ADD COLUMN language TEXT` если колонки нет.
- `model.columns()` кэширует имена колонок `accounts` для mapping строки на
  объект.

## 4. Модель аккаунта (`model/account.py`)

### Константы

- Статусы: `offline`, `online`, `chat`, `away`, `xa`, `dnd`.
- Действия: `DO_NOTHING=0`, `DIGEST=1`, `RETRIEVE=2`.
- Типы: `TYPE_IMAP="imap"`, `TYPE_POP3="pop3"`, `TYPE_SMTP="smtp"`,
  `TYPE_GLOBAL_SMTP="globalsmtp"`.
- `MAIL_TYPES=(imap,pop3)`, `SMTP_TYPES=(smtp,globalsmtp)`,
  `ALL_TYPES=(imap,pop3,smtp,globalsmtp)`.

### Строка аккаунта → объект

`Account` хранит снимок строки в `_data` (ключи = колонки + `user_jid`).
`__getattr__` читает из `_data`, `__setattr__` для полей из `FIELDS` пишет в
`_data` (без БД). Инты из `INT_FIELDS`, булевы из `BOOL_FIELDS` приводятся при
создании.

| Поле-группы | Члены |
|-------------|-------|
| `INT_FIELDS` | `chat_action online_action away_action xa_action dnd_action offline_action port interval lastcheck nb_mail lastmail` |
| `BOOL_FIELDS` | `enabled ssl store_password live_email_only waiting_password_reply first_check tls default_account` |

Ключевые методы:
- `password` (property): session-пароль (`_SESSION_PASSWORDS[id]`) важнее;
  иначе `crypto.decrypt(raw)` (raw = `_data["password"]`). Идемпотентно —
  никогда не перезаписывается на открытый текст.
- `save()` — пишет изменённые поля `FIELDS` (кроме `id, user_id, user_jid`).
- `refresh()` — перечитывает строку из БД; `destroy()` — DELETE.
- `set_status(status)` — валидация и `save()`.
- `get_type_name()` → «IMAP»/«POP3»/«SMTP»/«GlobalSMTP».
- `get_label()` = `"{name} ({Type}): {login}"`.
- `get_type()` → `imap/imaps|pop3/pop3s|smtp/smtps` по `ssl`.
- `type_name_lower()` → протокол без «s»-суффикса.
- `get_default_status_msg()` = `"{proto}://{login}@{host}:{port}"`.
- `get_status_msg(lang_class)` — текст статуса для presence (для `xa` —
  «account disabled», для `dnd` — «account has an error»).
- `get_action()` — действие (0/1/2) по текущему статусу.
- `is_mail_account()`, `is_smtp_account()`, `get_long_name()`.

Вспомогательные:
- `with_smtp_marker(account, accounts)` — префикс `"* "` для аккаунта,
  используемого для отправки (`get_sending_smtp`: `default_account`, иначе
  первый SMTP).
- `get_service_jid()`/`set_service_jid(jid)` — глобальный сервисный JID.

### Валидация и post-функции полей

Сигнатура post-функции: `(field_value, default_func, bare_from_jid[, lang_class])`.

- `default_post_func` — пусто → `default_func(jid)`.
- `email_post_func` — валидный одиночный email (regex
  `^[^@\s<>"']+@[^@\s<>"']+$`), иначе `""`.
- `boolean_post_func` — true/1/on/yes/y.
- `int_post_func` — `FieldError("port", "field must be a number")`.
- `port_post_func` — 1..65535 (`FieldError "port_range"`).
- `mandatory_field(name, v)` — `MandatoryFieldError`.
- `no_whitespace_field(name, v)`.
- `validate_account_name(name, lang_class)` — непустое, regex запрет
  `[\s/@%:\\"'<>&\x00-\x1f\x7f]` → `FieldError("name", "account_name_invalid")`.
- Ошибки: `FieldError` (поле, lang_class, message, detailed_message),
  наследники `MandatoryFieldError`, `NotWellFormedFieldError`.

### Регистрационные поля (`get_register_fields(account_type, defaults)`)

Формат кортежа: `(name, ftype, options, post_func, default_func)`.

**Общие для IMAP/POP3** (`MAIL_COMMON_FIELDS`): `login` (text-single, обязателен,
без пробелов), `password` (text-private, пусто → None), `host` (text-single,
обязателен, без пробелов), `port` (порт-валидация; дефолты 993/995),
`ssl` (boolean, True), `store_password` (boolean, True), `live_email_only`
(boolean, False), `interval` (int, 1), `enabled` (boolean, True); для IMAP ещё
`mailbox` (по умолчанию `INBOX`); `mail_processing` (list-single
`["all","per_email"]`, дефолт `per_email`); 6 полей действий (`*_action`,
list-single `["0","1","2"]`; дефолты: chat/online→`2` (RETRIEVE),
away/xa/dnd→`1` (DIGEST), offline→`0`).

**SMTP** (`_get_smtp_register_fields`): `default_account` (boolean, первый SMTP
становится дефолтом; `_default_account_post_func` сбрасывает конкурентов),
`default_from` (email-валидация), `login` (необязателен), `password`,
`host` (обязателен), `port`, `tls` (boolean), `ssl` (boolean),
`store_password`. Дефолты зависят от `encryption`: `off`→порт 25,
`tls`→ssl=True порт 465, `starttls`→tls=True порт 587.

**GlobalSMTP**: `default_account`, `default_from` (mandatory).

### Применение формы (`apply_form_to_account`)

Параметры: `(account_type, name, from_jid, values, lang_class=None, defaults=None, account=None)`.
`values` — dict `var → list`. Для старого аккаунта `name` берётся у `existing`;
новый создаётся с JID `name@service`. Далее политика паролей:

- `store_password=True` + введён пароль → `data["password"] = crypto.encrypt(v)`;
- `store_password=True` + пусто + уже есть `_data["password"]` (ciphertext) →
  сохраняется как есть (никогда двойное шифрование);
- `store_password=False` → `data["password"]=None`; введённый пароль
  уходит в session (`set_session_password`).
- Для SMTP: если `default_from` пуст, берётся предыдущий (или `login`),
  «nobody@localhost» трактуется как пустой.

Возвращает `Account`. Бросает `FieldError`.

### Пользователи, legacy-контакты, POP3

- `User`: `id, jid, has_received_motd, language`; методы `set_language`,
  `set_has_received_motd`, `destroy`.
- Запросы: `get_user`, `get_or_create_user`, `get_all_users`,
  `get_account(s)`, `get_account_by_id`, `get_account_by_jid(jid, [user])`,
  `get_all_accounts(type|enabled|online)`, счётчики, `create_account`,
  `delete_user`.
- `LegacyJID` + `add_legacy_jid(account_id, legacy_address, jid)`,
  `get_legacy_jid`, `get_legacy_jids_for_account`, `get_legacy_jids(bare_jid)`.
- POP3-дедуп: `get_pop3_seen_uidls(account_id)`, `add_pop3_seen_uidls(...)`.

## 5. Пароли и шифрование (`crypto.py`, session)

### Хранимые пароли

- Формат: `PREFIX="#1:" + Fernet.token` (base64-urlsafe).
- `configure(enable, key_path)` — грузит master key (фернет-ключ из файла);
  `is_enabled()`; без ключа `encrypt/decrypt` работают pass-through.
- `load_master_key(path)` — читает ключ; авто-генерация нового файла с
  chmod `0600` при отсутствии; ошибка — `CryptoError` (через `jmt.py` → exit).
- `encrypt(plaintext)` — пустой/None/нет ключа → вернуть как есть.
- `decrypt(stored)` — без префикса → как есть; нет ключа → `None` + error-лог;
  неверный токен → `None` + error-лог (аккаунт пропускается до смены пароля).

### Сессионные пароли (in-memory)

Глобальный `_SESSION_PASSWORDS: {account_id: password}` с функциями
`set_session_password`, `get_session_password`, `clear_session_password`.

- `needs_session_password(account)` — True, если `store_password=False`, либо
  `store_password=True` и хранимого пароля нет (пусто/None).
- `accounts_needing_session_password(bare_jid)` — список для меню «pass».
- `accounts_without_password(bare_jid)` — аккаунты без текущего пароля
  (`not account.password`).

### Применение пароля (`MailAccountManager.set_account_password`)

Всегда ставит session-пароль; если `store_password=True`, дополнительно
шифрует в БД; сбрасывает `waiting_password_reply=False`.

### Запрос пароля

- `ask_password(account)` (не используется активным потоком, но совместимо):
  сообщение с `Subject: "JMC: request for password"`, ставит
  `waiting_password_reply=True`.
- Ответ пользователя обрабатывает `PasswordHandler.handle_password`
  (см. §11): пишет пароль через `set_account_password`, отвечает
  `"Password for '<name>' saved."`. Распознаёт аккаунт по JID получателя; в
  простых ответах на сервисный JID — по единственному `waiting_password_reply`
  аккаунту без пароля.

### Миграция при старте (`jmt._encrypt_plaintext_passwords`)

- Если шифрование выключено — no-op.
- `count_plaintext_passwords()` > 0 → копия БД `jmt.db.<ts>.bak`, затем
  `migrate_passwords()` (шифрует только не-`#1:` поля).

## 6. Компонент (`jabber/component.py`, `jmt.py`)

### Запуск

`main(argv)` → `parse_args` (`-c/--config`, `-d/--debug`) →
`setup_logging(debug)` → `run()`.

`run()`:
- `Config`, `_configure_encryption` (ошибка → `SystemExit`),
  требуемый `secret` из `[jabber]` (без него — `SystemExit` с подсказкой).
- Установка обработчиков SIGINT/SIGTERM → бесконечный цикл:
  `MailComponent(...)` → миграция паролей → `connect()` → `run_forever()`.
  При `KeyboardInterrupt`/ошибке — `shutdown`, при аварии — пауза 60 с, рестарт.
  `_drain_loop` отменяет оставшиеся задачи после остановки.
- `component._restart_flag` решает: выход процесса или рестарт.

### Инициализация `MailComponent(jid, secret, server, port, config, config_file)`

- `ComponentXMPP(..., plugin_whitelist=[xep_0004, xep_0030, xep_0050, xep_0085, xep_0184])`;
  `plugin["xep_0184"].auto_ack = False` (ответы генерируем сами).
- Константы: `component_name`, `component_version=__version__`,
  `component_short_name="JMC"`, `time_unit=60` (период тика feeder).
- `Lang(default_lang=config...)`; `db.Database(db_path)` + `db.set_db` + `init()`.
- `set_service_jid(str(jid))` — до создания аккаунтов.
- Менеджеры: `account_manager`, `disco_manager`, `register_handler_obj`,
  `vcard_handler_obj`, `gateway_handler`, `message_router`, `presence_router`,
  `feeder`, `commands`.
- `register_handlers()`: coroutine-обработчики IQ по XPath для
  register/gateway/version/last/vCard; событий `session_start`, `message`,
  `presence_*`, `disconnected`.
- `disco_manager.setup()`.

### Ключевые методы

- `handle_version_iq` — name/version/os (+ slixmpp версия).
- `handle_last_iq` — `seconds`: для сервисного JID аптайм
  (`now - last_activity`), иначе `now - lastcheck` аккаунта по JID.
- `_on_session_start` — `commands.setup()`, `feeder.start()`, сброс статусов
  аккаунтов в offline, `send_probe(user)` для всех с аккаунтами.
- `send_offline_presence` — withdraw транспорта + всех legacy-контактов
  (с/без ресурса) перед shutdown.
- `send_probe/send_presence(sfrom, to, ptype, show, status)/send_message(to,from,body,type,subject,addresses,responses)`.
  `addresses` → XEP-0033 `<addresses type="replyto">`; `responses` — список пар
  `(value, label)` для XEP-0439 `<response/>`, дописываемых в сообщение.
- `send_chat_state(to, state, from)` (тип chat),
  `send_receipt(to, from, id, type)` (XEP-0184 `<received/>`).
- Config accessors: `get_admins`, `is_admin(bare)`, `get_lang_class_for(bare)`
  (per-user language → default), `get_welcome`, `get_contact_resource`,
  `get_service_jid()` (сервисный + ресурс), `set_welcome`.
- `shutdown(restart=False)` — `feeder.stop()`, offline presence, `disconnect()`.
- `_on_disconnected` — при intentional: стоп цикла через 1 с; при потере
  соединения: `_restart_flag=True` + стоп через 60 с.

## 7. Service Discovery (`jabber/disco.py`)

`DiscoManager.setup()`:
- идентичность `category="gateway"`, `itype="smtp"`, `name` из локали;
- глобальные node-обработчики `get_info`/`get_items` для корневого узла.

Обработчики (node = resource или явный node):
- Корень (`node==""`): `_root_info()` (идентичность + фичи: gateway, version,
  last, commands, disco#info/items, vcard, register) /
  `_root_items()` (ноды `service/IMAP|POP3|SMTP` с именами из `TYPE_NODE_NAMES`).
- `service/TYPE`: info с фичами register+vcard; items — аккаунты пользователя
  (`service/TYPE/name`, `name=acc.name`).
- `service/TYPE/name`: `_account_info` (идентичность gateway с
  `itype=acc.type_name_lower()`, фичи register/version/last/vcard);
  для IMAP items — список подпапок через `IMAPAccountDriver.get_mailbox_folders`
  (в executor), ноды `service/IMAP/<account>/<folder...>`.
- `http://jabber.org/protocol/commands`: делегируется
  `commands.command_items(ifrom)` (для get_items) / статике xep_0050.
- Прочее — делегация `xep.static.*`, при `XMPPError` → ошибка
  `cancel/item-not-found`.

## 8. Registration (`jabber/register.py`)

IQ `jabber:iq:register`:

- **get**:
  - корневой запрос (bare сервис, без node/resource) → `result` + stanzas
    подписки сервисного контакта (`service_contact_stanzas`);
  - `service/TYPE/name` → форма редактирования существующего;
  - нода `IMAP/...` → форма новогo IMAP;
  - `service/TYPE` (node) → форма нового аккаунта типа;
  - `name@transport` (node, без ресурса) → форма редактирования;
  - иначе пустой `result`.
- **set**:
  - `<remove/>` → `remove_all_accounts` (удаляет аккаунты + пользователя),
    ответ `cmd_remove_all_accounts`;
  - корневой запрос → подписка;
  - x:data `type="submit"` → `parse_form_values` →
    `manager.handle_set_register(iq, lang, values)`; `FieldError` и прочие
    ошибки → `cancel/not-acceptable` с текстом.
- Ответы: `<query>` c формой, либо result c side-stanzas
  (`_send_result`), ошибки — `_send_error`.

`MailAccountManager.handle_set_register` — определение типа:
1. ресурс `TYPE/name` (обновление);
2. node `TYPE`/`IMAP/...`/имя существующего;
3. `get_account_type(iq)` (ресурс или node из `TYPE_BY_NODE`);
4. единственный существующий тип пользователя.
Затем имя (пустое для existing → старое), (`validate_account_name` для нового),
`apply_registration_values`, сообщение `account_created`/`account_updated`,
при первом аккаунте — welcome и `has_received_motd`, плюс
`service_contact_stanzas` (`subscribe`/`subscribed` — от bare JID транспорта,
`available` — от `get_service_jid()` с ресурсом).

`MailAccountManager.generate_registration_form(lang, account_type, bare, existing=None)`:
форма title = `register_title`; hidden `type` (новый) или `name` (существующий);
`enabled` (boolean, для IMAP/POP3); `name` (новый); `encryption` (list-single
off/tls/starttls, для SMTP, значение через `_smtp_encryption`); `mail_processing`;
заголовок «Action for status:» + 6 action-полей (list-single 0/1/2,
текущие значения из existing/default); остальные поля по метаданным;
для password у existing: value=None + desc-подсказка. Каждый value проходит
`formatted()` (bool→"1"/"0", прочее→str).

## 9. Ad-hoc команды XEP-0050 (`jabber/commands.py`)

`CommandManager.setup()` регистрирует (`node`, имени из локали `cmd_*`):

| node | admin | обработчик | шаги (form fields) |
|------|-------|-----------|--------------------|
| `new-account` | — | `_new_account` | шаг 1: `account_type` (list-single POP3/IMAP/SMTP); шаг 2: форма регистрации для типа; результат `account_created` |
| `manage-accounts` | — | `_manage_accounts` | шаг 1: `account` (list-single, метки); шаг 2: форма регистрации (existing); результат `account_updated` |
| `remove-account` | — | `_remove_account` | шаг 1: `account`; результат `account_removed` |
| `check-mail` | — | `_force_check` | шаг 1: `account` (только IMAP/POP3); запуск `feeder.check_account(acc, user, manual=True)`; результат `command_completed` или `no_accounts` |
| `select-smtp` | — | `_select_smtp` | шаг 1: `account` (SMTP, метки с `*`); установка `default_account`; результат `command_completed` |
| `get-last-error` | — | `_get_last_error` | шаг 1: `account`; результат `last_error: <text>` или `last_error_none` |
| `select-language` | — | `_select_language` | шаг 1: `language` (list-single из `LANG_CLASSES`, значение текущее); `user.set_language`; результат `language_set` |
| `set-session-password` | — | `_set_session_password` | шаг 1: `account` (из `accounts_needing_session_password`; если нет — `no_session_password_none`); шаг 2: `password` (text-private, required); результат `password_saved_server`/`password_saved_session` |
| `administration` | + | `_administration` | шаг 1: `admin_action` (list-single: set-language / restart / shutdown / set-welcome / announce) |

`command_items(ifrom)` — отфильтрованный по правам список для disco.

Контракт session (обязателен для совместимости):
- `_form_reply(session, form[, next_handler])` → `payload=form`, `next=cont` (или
  None), `has_next`, `allow_complete=(next is None)`, `allow_prev=False`,
  `notes=None`, `form_answers={}`.
- `_complete(session, text, note_type="complete")` → form-результат
  (`type=result` c fixed-полем), `next=None`, `has_next=False`,
  `allow_complete=True`, `notes=[(note_type, text)]`, `form_answers={}`.
- `_val(values, key, default)` — скаляр из списка значений.
- `_from(session, iq)` — bare JID запрашивающего с любого шага.
- `_check_admin` → `XMPPError(forbidden, _lang(requester).admin_only)`.

Обработчики форм — одношаговые/многошаговые через повторный вызов себя
как `next` (см. таблицу). Состояние хранится в `session["..."]`.

Админ-подкоманды:
- `set-language` → `_set_default_language`: пишет `config.set("jabber","language",code)`,
  меняет `lang.default_lang`; результат `default_language_set`.
- `restart` → confirm (choice=1) → `_do_restart` (sleep 1, `shutdown(restart=True)`).
- `shutdown` → аналогично c `restart=False`.
- `set-welcome` → `welcome` (text-multi, value=текущее) → `set_welcome`;
  результат `welcome_set`.
- `announce` → `announcement` (required) → сообщение
  `announce_message % text` всем пользователям с аккаунтами; результат
  `announced % count`.

## 10. Чат-диалог (`jabber/dialog.py`)

Команды (позиция = номер в меню):

```
COMMANDS = ("reg", "mod", "del", "smtp", "lang", "get", "pass", "help", "?")
```

Ввод числа `n` (без активного prompt) → `COMMANDS[n-1]` (8→help, 9→?);
ввод текста без числа — по совпадению с командой; `help`/`?` — справка.
Состояние — `self.states[bare_user]` с ключами: `kind` (`protocol|account|
delete|delete_confirm|smtp|lang|get|pass|pass_prompt|form`), `mode` (`reg|mod`),
`choices`, `account`, `account_type`, `fields`, `values`, `prompt`.

Меню нумеруются через `_numbered(title, labels, lang)` (завершаются
`0. <dialog_exit>`).

Потоки:
- **reg**: выбор протокола (POP3/IMAP/SMTP) → форма; submit → publish контакта,
  `account_created`.
- **mod**: выбор аккаунта → форма (existing); «name» скрыто.
- **del**: выбор аккаунта → подтверждение (`dialog_delete_confirm`,
  choices Yes/No) → `account_removed` / `dialog_canceled`.
- **smtp**: выбор → все `default_account` сбрасываются, у выбранного `True`.
- **lang**: выбор кода → `get_or_create_user(user).set_language(code)`,
  `language_set`.
- **get**: выбор IMAP/POP3 аккаунта → `feeder.check_account(..., manual=True)`,
  `command_completed`.
- **pass**: выбор аккаунта из `accounts_needing_session_password` (нет —
  `no_session_password_none`) → prompt «Enter password for account '<name>':»
  (kind `pass_prompt`) → `set_account_password` → `password_saved_server`/`session`.
  Пустой ввод → повторный prompt.

Форма: поля из `get_register_fields` (encryption сжимается в list-single
off/tls/starttls; значение current через `_smtp_encryption`). Выводится список
`n. <Label>: <value>` (+ `n+1. Confirm`, `0. Exit`). Взаимодействие:
- `boolean` — ввод номера «переключает» значение;
- `list-single` — подменю вариантов (prompt), выбор номером;
- text — prompt `Label: `, значение применяется через post-функцию
  (`name` через `validate_account_name`, `port` с lang_class); пусто
  (`""`-строка) не ставится; Enter/пусто на password → сохранить без изменений.
- ошибки (`FieldError`, некорректное значение) → текст + повторная форма.
- последний номер → `_apply_form` (`apply_registration_values`), для `reg` —
  publish контакта; сообщение `account_created`/`account_updated`.

### Быстрые ответы (XEP-0439)

Меню и справка дополняются элементами `<response>` из пространства имён
`urn:xmpp:tmp:quick-response` (`jabber/quick_response.py`,
`make_responses(options)`). `value` — текст, который клиент пришлёт как
`<body>`; `label` — короткая подпись кнопки. В одном сообщении значения и
подписи уникальны; текст сообщения по-прежнему перечисляет варианты (для
клиентов без поддержки XEP-0439).

Подписи не зависят от структуры меню и берутся из словаря `quick_labels`
языковых классов (`en`/`ru`/`uk` в `lang.py`) через
`quick_label(lang_class, key, fallback)`. Ключи: команды (`reg`, `mod`, …),
`exit`, `confirm`, `yes`, `no`, `proto.*`, `lang.*`, `field.<name>`,
`opt.<field>.<value>` (для действий — `opt.action.<n>`). Если смысловой
подписи нет (например, список аккаунтов), label = номер пункта.

- **Справка** (`HelpHandler.send_help`): `value` = токен команды
  (`reg`, `mod`, `del`, `smtp`, `lang`, `get`, `pass`, `help` из
  `HELP_COMMANDS`, без `?`), `label` = `quick_label` команды
  («Нов.»/«New», «Изм.»/«Edit», …).
- **Выбор протокола**: `value` = номер, `label` = `POP3`/`IMAP`/`SMTP`.
- **Выбор языка**: `value` = номер, `label` = `Eng`/`Рус`/`Укр`.
- **Списки аккаунтов / SMTP**: `value` = `label` = номер пункта.
- **Подтверждение удаления**: `value` = `1`/`2`, `label` = «Да»/«Нет».
- **Форма** (`_render_form`): `value` = номер поля/`len(fields)+1`,
  `label` = короткий `field.<name>` (`Имя`, `Логин`, `Пароль`, …),
  для подтверждения — `confirm` («Готово»/«Done»).
- **Подменю list-single** в `_menu`: `value` = номер варианта,
  `label` = `opt.*` («Все»/«По письмам», «Ничего»/«Дайджест»/«Письмо», …).
- **Выход** во всех меню: `value = "0"`, `label` = «Выход»/«Exit»/«Вихід».
- **Свободный ввод** (имя, пароль, host/port и прочие text-поля) кнопок не
  получает — дискретного значения там нет.

Выбор кнопки приходит обычным текстом и обрабатывается существующей логикой
(`COMMANDS` и числа), поэтому отдельный обработчик входящих не требуется.

## 11. Маршрутизация сообщений (`jabber/message.py`)

`MessageRouter.handle(msg)` → `_route`:

1. Если включены `chat_markers` и `msg["request_receipt"]` и тип normal/chat и
   есть body → `send_receipt(from, to, msg.id, type)` (XEP-0184).
2. `subject == PASSWORD_SUBJECT` → `PasswordHandler`.
3. `to == service.bare` → chat-маркеры `composing`/`active`, диалог.
4. `get_account_by_jid(to, bare_from)`:
   - SMTP → `_send_email_from_account`;
   - IMAP/POP3 → error `mail_account_no_send`.
5. `gateway_address(to)` → `_send_email_to_address`.
6. иначе → `HelpHandler.send_help`.

Отправка почты:
- `_send_email_from_account`: адреса = node JID (если email) +
  заголовки `to`; при отсутствии получателя → `email_config_error % "No recipient found"`.
- `_send_email_to_address`: используется `_get_outgoing_account`
  (default_account → первый SMTP); нет аккаунта → `send_no_account`.
- `extract_headers(body)`: строки `To:|Cc:|Bcc:|Subject:` вырезаются из тела;
  получатели разбиваются `[;,]`, фильтруются `@`; возвращает
  `(subject, {"to":[...]}, clean_body)`.
- `_async_send`: вычисление `from_addr` = `default_from` (≠`nobody@localhost`)
  или `login`; override заголовком `From:`; обязательный валидный email —
  иначе `invalid_sender`; дедуп получателей; пусто → `email_config_error`;
  `SMTPAccountDriver(account).send_mail(from_addr, unique, subject or "Jabber message", body or "")`
  в executor; результат — сообщение `send_mail_ok` от контакта-получателя
  (`msg["to"].bare`) к пользователю; ошибка → `send_mail_error % "SMTP server rejected the message"`.
  Включены chat-маркеры composing/active от контакта.

`PasswordHandler.handle_password` — см. §5. `HelpHandler.send_help` —
`help_message_1` + `dialog_commands` (+ `missing_password_notice` если есть) и
кнопки XEP-0439 с командами `HELP_COMMANDS`.

## 12. Presence (`jabber/presence.py`)

- `online_resources` (dict `bare JID → set(resource)`); `is_online(bare)` —
  пользователь онлайн, пока в наборе есть хотя бы один ресурс.
- `handle_available`: добавляет ресурс в набор; если пользователь уже онлайн —
  выходит без повторных действий. Первое availability: online аккаунтов
  (`_set_accounts_presence(user, "online")`), `notify_missing_passwords`,
  `feeder.refresh_idle_watchers()`, `feeder.check_user_now(bare)`; если
  presence шёл на сервисный JID — ответный available c `_accounts_status`
  (список аккаунтов с `*`-маркером для default SMTP).
- `handle_unavailable`: удаляет ресурс; если остались другие ресурсы — выходит
  (транспорт остаётся online). Offline (статусы аккаунтов, `unavailable`, лог)
  наступает только при уходе последнего ресурса; для неотслеживаемого
  пользователя — no-op.
- `_set_accounts_presence`: при переходе в online у IMAP/POP3 сбрасывается
  `first_check=1`; offline → статусы аккаунтов в `offline`; legacy-контакты
  получают available/unavailable (общий контакт одной адресации — одно
  presence).
- Подписки: `handle_subscribe` авто-одобряет: сервис → `subscribed`+`subscribe`
  от bare JID и `available` от `get_service_jid()` (с ресурсом); аккаунт
  (`get_account_by_jid`) → `subscribed`; gateway-контакт →
  `_remember_gateway_contact` (легаси-контакт на SMTP-аккаунт) + триплет.
- `handle_probe`: недоступный → available show=xa (`account_disabled`); с
  ошибкой → show=dnd (`account_error`); иначе available c `get_status_msg`.

## 13. Получение почты (`jabber/feeder.py`)

`MAX_RETRIEVE_BODY = 15000`.

**tick** (каждые `time_unit`=60 с, первый — `force=True`): для каждого
пользователя с аккаунтами `enabled` типа IMAP/POP3 с паролем и действием ≠
DO_NOTHING, если `now - lastcheck >= interval*60` — `_schedule_check`.
Защита от двойного запуска через `_checking`/`_scheduled_checks`.

**IMAP IDLE**: `_idle_supervisor` (30 с) → `_reconcile_idle_tasks`. Цели —
включённые IMAP аккаунты с паролем (если `live_email_only`, только для online
пользователя). `_watch_idle`: `IMAPAccountDriver.idle_wait(1740)` в executor;
результаты: `"unsupported"` → в `idle_unsupported` (перевод на таймер);
`"mail"` → `check_account`; `timeout` → переподключение; ошибки → backoff
×2 до 300 с. Уведомление о поддержке IDLE — один раз на аккаунт.

**check_account(account, user, manual=False)**:
- тип не IMAP/POP3 → return; `not enabled and not manual` → return;
  уже в `_checking` → return.
- без пароля → `notify_missing_passwords` и return (без повторного спама).
- `_check_account_sync` в executor →
  - исключение: у `Account.error` записывается текст; уведомление
    `error_message` — только при смене текста (one-shot);
  - успех: `lastcheck=now`, `first_check=0`, `error=None`; для POP3 —
    `nb_mail=len(entries)`, `lastmail=max(id_num)`; затем `_notify_new_mail`.

**`_check_account_sync`** (блокирующая):
- `first_check and live_email_only` → пометить всё прочитанным (IMAP
  `mark_all_as_read`) / занести UIDL (POP3) и вернуть `[]`.
- Список новых: IMAP — `search(None,"UNSEEN")`; POP3 — `uidl()` (+ fallback
  stat), фильтр по `seen_uidls`/`lastmail` (используются `pop3_seen`).
- Ограничение `mails[:20]`.
- Для каждого: `get_mail_summary` (заголовки From/Subject/Date/To/Cc для
  IMAP, top 20 для POP3) → `_parse_mail` (парсер `email.policy.default`;
  from нормализуется до «name@host»); `get_mail` (полное RFC822, IMAP —
  `BODY.PEEK[]`) если action=RETRIEVE (или IMAP и не DIGEST); тело —
  `_parse_body` (plaintext части, лимит 15000); `mark_as_read` — только если
  НЕ `live_email_only`.

**Уведомления** (`_notify_new_mail`), используется актуальная строка из БД:
- `per_email`: для каждого письма — если у sender нет `@`, служебное
  сообщение от сервисного JID (`new_email_subject % sender`), иначе создание
  контакта `gateway_contact_jid(sender, service, resource=None)` в
  `legacy_jids` (+subscribe), available и сообщение от контакта с
  `addresses=[contact]`.
- `all`: 1 письмо — от сервисного JID c subject `new_email_subject % sender`
  и XEP-0033 replyto адресом контакта; несколько — сводка
  (`new_email_summary_subject`, `new_email_count % n`, затем тела каждые
  разделены `--`).

Формат одного письма (`_format_one`): subject + `From:`/`Date:` + тело,
пусто → `"(empty)"`.

`check_user_now` — немедленная проверка аккаунтов при входе пользователя.

## 14. Драйверы (`mail/*.py`)

**IMAP (`IMAPAccountDriver`)**: `connect(readonly=False)` (SSL по `acc.ssl`,
login, select `acc.mailbox or "INBOX"`), `disconnect`, `abort` (raw socket
закрытие), `get_new_mail_list()` (UNSEEN → `[{id}]`), `get_mail(id)` /
`get_mail_summary(id)` через `BODY.PEEK`, `mark_as_read(id)` (+FLAGS \Seen),
`mark_all_as_read()`, `idle_wait(timeout=1740, on_capability)` — RFC 2177 IDLE,
возвращает `"mail"|"timeout"|"unsupported"`, `get_mailbox_delimiter`,
`get_mailbox_folders(mailbox)` (прямые подпапки). Модульные помощники:
`_parse_list_line`, `_has_idle_capability`.

**POP3 (`POP3AccountDriver`)**: `connect` (SSL по `acc.ssl`, USER/PASS),
`disconnect` (QUIT), `get_new_mail_list` (UIDL, fallback stat →
`[{id, uidl}]`), `get_mail(id)` (RETR, `\r\n`-join), `get_mail_summary(id)`
(TOP 20), `mark_as_read`/`mark_all_as_read` — no-op, `delete(id)` (DELE).

**SMTP (`SMTPAccountDriver`)**: `connect` (логин, если есть; ошибка auth →
`SMTPAuthenticationError`), `_open` (SSL/starttls с флажками `ssl`/`tls`,
таймаут 30; сервер без STARTTLS → `IOError`), `disconnect` (QUIT),
`send_mail(from_addr, to_addrs, subject, body)` — plain/utf-8 MIME, поля
Subject/From/To/Date/Message-ID; возвращает True.

## 15. Gateway и vCard

**`jabber/gateway.py`**: `gateway_address(jid)` и `gateway_contact_jid(address,
service, resource)` (описаны в §1). `GatewayHandler`: get → `<query>` с
`<desc>` (`gateway_description`) и `<prompt>` (`gateway_prompt`); set → из
`<prompt>` значение → JID контакта, ответ с `<jid>` и `<prompt>` (Psi+).
Пустое значение → `modify/bad-request`.

**`jabber/vcard.py`**: `VCardHandler.handle(iq)` — только get. Для сервисного
JID — `TRANSPORT_NICKNAME`; для контакта-аккаунта — `acc.get_label()`; для
gateway-адреса — `gateway_address`; нет → `cancel/item-not-found`. Ответ:
`<vCard xmlns="vcard-temp">` с FN, NICKNAME, PHOTO (PNG, зашитый
`TRANSPORT_PNG`).

## 16. Локализация (`lang.py`)

- `LANG_CLASSES = ("en", "ru", "uk")`.
- `Lang(default_lang)`; `get_lang_class(lang)` — срез до 2 символов нижнего
  регистра, неизвестный → дефолт → en. `get_lang_class_from_node(node)` —
  из `xml:lang`.
- Классы `en`/`ru`/`uk`: класс-атрибуты со строками (см. §17). Новые строки
  добавляются во все три класса.
- Выбор языка пользователя: `users.language` (per-user), иначе
  `[jabber] language`. `MailComponent.get_lang_class_for(bare)` учитывает это.

## 17. Состав строк

Группы:
- поля форм и подписи: `field_*`, `action_*`, `mail_processing_*`,
  `encryption_*`, `presence_actions_title`;
- ошибки форм: `mandatory_field`, `not_well_formed_field`,
  `no_whitespace_field`, `port_range`, `not_a_number`, `account_name_invalid`,
  `field_error`, `error`;
- help/dialog: `help_message_1/2`, `dialog_commands` (нумерованное меню),
  `dialog_*`, команды и результаты (`reg/mod/del/smtp/lang/get/pass`),
  `account_created/updated/removed`, `no_account`, почтовые отчёты
  (`send_mail_ok/error`, `email_config_error`, `invalid_sender`,
  `mail_account_no_send`);
- пароль: `ask_password`, поле `field_password`, `no_session_password(es)`,
  `no_session_password_none`, `pass_password_prompt`, `password_saved_server/session`;
- почта: `new_email_subject % sender`, `new_email_summary_subject`,
  `new_email_count % n`, `no_new_email`;
- disco/gateway: `disco_identity_name/type`, `gateway_prompt/description`;
- команды XEP-0050: `cmd_*`, подписи `select_*`, `language_set`,
  `default_language_set`, `last_error`, `last_error_none`, `password_hint`;
- админ: `admin_only`, `restart_confirm`, `shutdown_confirm`, `cmd_restart`,
  `cmd_shutdown`, `cmd_set_welcome`, `cmd_announce`, `announced % n`,
  `welcome_set`, `restarting`, `shutting_down`, `result_nb_users`,
  `result_nb_accounts`;
- общие: `yes/no/confirm/cancel/done/action/language/lang_<code>/...`,
  `announce_message % text`.

## 18. Административные помощники

- **Объявление (announce)**: сообщение всем пользователям, у которых есть
  аккаунты; отчётом — число получателей.
- **welcome**: при создании первого аккаунта — одно сообщение. Флаг
  `users.has_received_motd`. Сохраняется в конфиг `set_welcome`.

## 19. Проверка работы

- Запуск: `python3 jmt.py -c jmt.conf`.
- Логирование: `jmt.*` (INFO/DEBUG); при `-d` — WARNING для
  `slixmpp`, `aiodns`, `dnspython`.
- Автотест фичи session-password: `python3 /tmp/jmt-smoke/smoke.py` (45
  проверок: контракт форм, нуждающиеся в пароле аккаунты, числовое меню,
  строки локалей).
- После правок: `python3 -m compileall -q .` в корне проекта и smoke-тест.

## 20. Развёртывание (systemd)

- Unit-файл `jmt.service` в корне репозитория; устанавливается в
  `/etc/systemd/system/jmt.service`.
- `Type=simple`, `User=jmt`, `Group=jmt`, `WorkingDirectory=/service/jmt`,
  `ExecStart=/usr/bin/python3 -u /service/jmt/jmt.py -c jmt.conf`.
- Конфиг задаётся относительным путём от рабочего каталога
  (`/service/jmt/jmt.conf`); `db_path` (`jmt.db`) и `master_key_file`
  (`master.key`) разрешаются от каталога конфига, т.е. тоже в `/service/jmt`.
- `Restart=on-failure`, `RestartSec=10`, `TimeoutStopSec=30`; `SIGTERM`
  обрабатывается `jmt.py` (offline-presence + disconnect).
- `MemoryAccounting=true`, `MemoryMax=200M` — жёсткий лимит памяти 200 МиБ
  (при превышении процесс завершается OOM-killer'ом).
- `UMask=0077`, `NoNewPrivileges=true`, `PrivateTmp=true`,
  `ProtectSystem=strict`, `ProtectHome=true`, `ReadWritePaths=/service/jmt`.
- Логи — в journald (`SyslogIdentifier=jmt`).