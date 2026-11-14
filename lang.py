"""Localization.

Provides ``en``, ``ru`` and ``uk`` lang classes containing every
user-visible string used by the transport.
"""

LANG_CLASSES = ("en", "ru", "uk")


class Lang:

    def __init__(self, default_lang="en"):
        self.default_lang = default_lang.lower() if default_lang else "en"

    def get_lang_class(self, lang):
        """Return the lang class for a lang code, falling back to default."""
        if lang is not None:
            lang = lang[:2].lower()
        requested = lang or self.default_lang
        if requested not in LANG_CLASSES:
            requested = "en"
        return getattr(self, requested)

    def get_lang_class_from_node(self, node):
        """Read ``xml:lang`` from an XML node and return its lang class."""
        lang = node.get("{%s}lang" % "http://www.w3.org/XML/1998/namespace")
        return self.get_lang_class(lang)

    class en:
        component_name = "Jabber Mail Transport"
        register_title = "Jabber Mail connection registration"

        field_login = "Login"
        field_password = "Password"
        field_host = "Host"
        field_port = "Port"
        field_ssl = "Secure connection (SSL/TLS)"
        field_tls = "Secure connection (TLS)"
        field_encryption = "Encryption"
        encryption_none = "No encryption"
        encryption_ssl_tls = "SSL/TLS"
        encryption_starttls = "STARTTLS"
        field_store_password = "Store password on Jabber server?"
        field_live_email_only = "Reports only emails received while connected to Jabber"
        field_interval = "Mail check interval (in minutes)"
        field_mailbox = "Mailbox path"
        field_default_from = "Sender email address"
        field_default_account = "Default SMTP account"
        field_mail_processing = "Mail processing"
        mail_processing_all = "All in one"
        mail_processing_per_email = "JID for each address"

        field_action_0 = "Do nothing"
        field_action_1 = "Retrieve digest"
        field_action_2 = "Retrieve email"
        presence_actions_title = "Action for status:"
        field_chat_action = "Free for Chat"
        field_online_action = "Online"
        field_away_action = "Away"
        field_xa_action = "Extended Away"
        field_dnd_action = "Do Not Disturb"
        field_offline_action = "Offline"

        action_0 = "Do nothing"
        action_1 = "Retrieve digest"
        action_2 = "Retrieve email"

        mandatory_field = "required field"
        not_well_formed_field = "not well formed field"
        no_whitespace_field = "There must be no whitespace in field"
        port_range = "value must be between 1 and 65535"
        not_a_number = "value must be a number"
        account_name_invalid = "Invalid account name (no spaces, or '/', '@', '%' characters)"
        field_error = "Error with '%s' field: %s"
        error = "Error"

        help_message_1 = (
            "Welcome to the Jabber Mail Transport!\n"
            "To send an email, message "
            "'<user>%<domain>@<this_service_jid>' (an email address).\n"
            "Email headers may be included: To:/Bcc:/Cc:/Subject:.")
        help_message_2 = ""
        dialog_commands = (
            "Commands:\n"
            "1. reg - Register a new account\n"
            "2. mod - Modify an existing account\n"
            "3. del - Delete an account\n"
            "4. smtp - Select SMTP account for sending\n"
            "5. lang - Select interface language\n"
            "6. get - Force POP3/IMAP mail check\n"
            "7. pass - Set a session password for an account\n"
            "8. help or ? - Show this help")
        dialog_protocol = "Select protocol"
        dialog_account = "Select account"
        dialog_smtp = "Select SMTP account"
        dialog_get = "Select account to check"
        dialog_language = "Select language"
        dialog_delete_confirm = "Delete this account?"
        dialog_registration = "Account settings"
        dialog_confirm = "Confirm"
        dialog_exit = "Exit"
        dialog_exited = "Exited menu"
        dialog_canceled = "Canceled"
        dialog_invalid = "Invalid value"
        dialog_error = "Error: %s"
        dialog_password_unchanged = "(do not change)"
        no_account = "You must register an email account before using this service"
        send_mail_ok = "Email sent successfully"
        send_mail_error = "An error occurred while sending the email: %s"
        email_config_error = "Email configuration error: %s"
        invalid_sender = "Invalid sender email address"
        mail_account_no_send = "Error: POP3/IMAP accounts cannot send mail"

        account_created = "Account '%s' created"
        account_updated = "Account '%s' updated"
        account_removed = "Account '%s' removed"
        ask_password = "Enter your email password (for account %s):"
        error_message = "Account error: %s"
        account_error = "This account has an error"
        account_disabled = "This account is disabled"
        cmd_set_session_password = "Set account password for this session"
        dialog_pass = "Select account to set a session password"
        pass_password_prompt = "Enter password for account '%s':"
        password_saved_server = "Password for '%s' saved on the server"
        password_saved_session = "Password for '%s' set for this session"
        no_session_password = ("No password set for '%s'. Use 'pass' to set "
                               "a session password")
        no_session_passwords = ("No password set for: %s. Use 'pass' to set "
                                "a session password")
        no_session_password_none = "All accounts have a password set"

        new_email_subject = "New email from %s"
        new_email_summary_subject = "New emails summary"
        new_email_count = "You have received %s new email(s):"
        no_new_email = "You have no new email"

        disco_identity_name = "Jabber Mail Transport"
        disco_identity_type = "smtp"
        gateway_prompt = "Please enter your email address"
        gateway_description = "Send and receive emails through Jabber"

        cmd_force_check = "Force email check"
        cmd_new_account = "New account"
        cmd_manage_accounts = "Manage accounts"
        cmd_check_mail = "Check mail"
        cmd_select_smtp = "Select SMTP"
        cmd_administration = "Administration"
        cmd_get_email = "Get email"
        cmd_get_last_error = "Show last error"
        cmd_remove_account = "Remove an account"
        cmd_remove_all_accounts = "Remove all accounts"
        cmd_set_default_language = "Set default language"
        cmd_select_language = "Select language"
        command_completed = "Command completed"
        command_canceled = "Command canceled"
        command_error = "Command error"
        language_set = "Language set to %s"
        default_language_set = "Default language set to %s"
        no_accounts = "No accounts"
        no_emails = "No email messages"
        select_account = "Select an account"
        select_email = "Select an email message"
        select_user = "Select a user"
        select_action = "Select an action"
        select_account_type = "Select an account type"
        user_jid = "User JID"
        account_name = "Account name"
        account_jid = "Account JID"
        email_subject = "Subject"
        email_from = "From"
        email_date = "Date"
        email_body = "Email body"
        fetch_more = "Fetch more"
        force_check = "Force check"
        last_error = "Last error"
        last_error_none = "No error"
        password_hint = "Leave empty to keep the current password"
        enabled = "Enabled"
        disabled = "Disabled"
        online = "Online"
        offline = "Offline"
        users = "Users"
        accounts = "Accounts"
        admin = "Admin"
        add = "Add"
        remove = "Remove"
        yes = "Yes"
        no = "No"
        done = "Done"
        action = "Action"
        language = "Language"
        lang_en = "English"
        lang_ru = "Russian"
        lang_uk = "Ukrainian"
        confirm = "Confirmation"
        cancel = "Cancel"
        nothing_to_do = "Nothing to do"
        admin_only = "This command is restricted to administrators"
        restart_confirm = "Are you sure you want to restart the service?"
        shutdown_confirm = "Are you sure you want to shutdown the service?"
        cmd_restart = "Restart service"
        cmd_shutdown = "Shutdown service"
        cmd_set_welcome = "Set welcome message"
        cmd_announce = "Announce message"
        welcome_message = "Welcome message"
        message_announce = "Announcement"
        announced = "Message announced to %s user(s)"
        welcome_set = "Welcome message updated"
        restarting = "Restarting service..."
        shutting_down = "Shutting down service..."
        result_nb_users = "%s registered user(s)"
        result_nb_accounts = "%s account(s)"

        welcome_message_text = "Welcome to the Jabber Mail Transport!"
        announce_message = "Announcement: %s"

        # Short labels for XEP-0439 quick-response buttons (action -> label).
        quick_labels = {
            "reg": "New",
            "mod": "Edit",
            "del": "Delete",
            "smtp": "SMTP",
            "lang": "Lang",
            "get": "Check",
            "pass": "Pass",
            "help": "Help",
            "exit": "Exit",
            "confirm": "Done",
            "yes": "Yes",
            "no": "No",
            "proto.pop3": "POP3",
            "proto.imap": "IMAP",
            "proto.smtp": "SMTP",
            "lang.en": "Eng",
            "lang.ru": "Рус",
            "lang.uk": "Укр",
            "field.name": "Name",
            "field.enabled": "On",
            "field.login": "Login",
            "field.password": "Pass",
            "field.host": "Host",
            "field.port": "Port",
            "field.ssl": "SSL",
            "field.tls": "TLS",
            "field.encryption": "Enc.",
            "field.store_password": "Store",
            "field.live_email_only": "Live only",
            "field.interval": "Interval",
            "field.mailbox": "Mailbox",
            "field.default_from": "From",
            "field.default_account": "Default",
            "field.mail_processing": "Processing",
            "field.chat_action": "Chat",
            "field.online_action": "Online",
            "field.away_action": "Away",
            "field.xa_action": "XA",
            "field.dnd_action": "DND",
            "field.offline_action": "Offline",
            "opt.mail_processing.all": "All",
            "opt.mail_processing.per_email": "Per email",
            "opt.encryption.off": "None",
            "opt.encryption.tls": "SSL/TLS",
            "opt.encryption.starttls": "STARTTLS",
            "opt.action.0": "Nothing",
            "opt.action.1": "Digest",
            "opt.action.2": "Email",
        }

    class ru:
        component_name = "Jabber Mail Transport"
        register_title = "Регистрация Jabber-подключения к почте"

        field_login = "Логин"
        field_password = "Пароль"
        field_host = "Хост"
        field_port = "Порт"
        field_ssl = "Защищённое соединение (SSL/TLS)"
        field_tls = "Защищённое соединение (TLS)"
        field_encryption = "Шифрование"
        encryption_none = "Без шифрования"
        encryption_ssl_tls = "SSL/TLS"
        encryption_starttls = "STARTTLS"
        field_store_password = "Хранить пароль на Jabber-сервере?"
        field_live_email_only = "Сообщать только о письмах, полученных во время подключения к Jabber"
        field_interval = "Интервал проверки почты (в минутах)"
        field_mailbox = "Путь к почтовому ящику"
        field_default_from = "Адрес отправителя"
        field_default_account = "SMTP-аккаунт по умолчанию"
        field_mail_processing = "Обработка почты"
        mail_processing_all = "Все в одном"
        mail_processing_per_email = "JID для каждого адреса"

        field_action_0 = "Ничего не делать"
        field_action_1 = "Получить краткое содержание"
        field_action_2 = "Получить письмо"
        presence_actions_title = "Действие при статусе:"
        field_chat_action = "Свободен для чата"
        field_online_action = "В сети"
        field_away_action = "Отошел"
        field_xa_action = "Не доступен"
        field_dnd_action = "Не беспокоить"
        field_offline_action = "Не в сети"

        action_0 = "Ничего не делать"
        action_1 = "Получить краткое содержание"
        action_2 = "Получить письмо"

        mandatory_field = "обязательное поле"
        not_well_formed_field = "поле заполнено некорректно"
        no_whitespace_field = "В поле не должно быть пробелов"
        port_range = "значение должно быть от 1 до 65535"
        not_a_number = "значение должно быть числом"
        account_name_invalid = "Недопустимое имя аккаунта (без пробелов и символов '/', '@', '%')"
        field_error = "Ошибка в поле '%s': %s"
        error = "Ошибка"

        help_message_1 = (
            "Добро пожаловать в Jabber Mail Transport!\n"
            "Чтобы отправить письмо, пошлите сообщение на "
            "'<пользователь>%<домен>@<jid_сервиса>' (email-адрес).\n"
            "В сообщении можно указать заголовки письма: To:/Bcc:/Cc:/Subject:.")
        help_message_2 = ""
        dialog_commands = (
            "Доступные команды:\n"
            "1. reg - Зарегистрировать новый аккаунт\n"
            "2. mod - Изменить существующий аккаунт\n"
            "3. del - Удалить аккаунт\n"
            "4. smtp - Выбор SMTP-аккаунта для отправки почты\n"
            "5. lang - Выбор языка интерфейса\n"
            "6. get - Форсировать проверку почты для POP3/IMAP\n"
            "7. pass - Задать пароль аккаунта для этой сессии\n"
            "8. help или ? - Вывести справку")
        dialog_protocol = "Выберите протокол"
        dialog_account = "Выберите аккаунт"
        dialog_smtp = "Выберите SMTP-аккаунт"
        dialog_get = "Выберите аккаунт для проверки"
        dialog_language = "Выберите язык"
        dialog_delete_confirm = "Удалить этот аккаунт?"
        dialog_registration = "Настройки аккаунта"
        dialog_confirm = "Подтвердить"
        dialog_exit = "Выйти"
        dialog_exited = "Вышел из меню"
        dialog_canceled = "Отменено"
        dialog_invalid = "Недопустимое значение"
        dialog_error = "Ошибка: %s"
        dialog_password_unchanged = "(не менять)"
        no_account = "Вы должны зарегистрировать почтовый аккаунт, прежде чем использовать этот сервис"
        send_mail_ok = "Письмо отправлено успешно"
        send_mail_error = "Произошла ошибка при отправке письма: %s"
        email_config_error = "Ошибка в конфигурации почты: %s"
        invalid_sender = "Некорректный адрес отправителя"
        mail_account_no_send = "Ошибка: учетные записи POP3/IMAP не отправляют почту"

        account_created = "Аккаунт '%s' создан"
        account_updated = "Аккаунт '%s' обновлён"
        account_removed = "Аккаунт '%s' удалён"
        ask_password = "Введите пароль вашей почты (для аккаунта %s):"
        error_message = "Ошибка аккаунта: %s"
        account_error = "У этого аккаунта ошибка"
        account_disabled = "Этот аккаунт отключён"
        cmd_set_session_password = "Задать пароль аккаунта для этой сессии"
        dialog_pass = "Выберите аккаунт для задания сессионного пароля"
        pass_password_prompt = "Введите пароль для аккаунта '%s':"
        password_saved_server = "Пароль для '%s' сохранён на сервере"
        password_saved_session = "Пароль для '%s' задан для этой сессии"
        no_session_password = ("Пароль для '%s' не задан. Используйте 'pass', "
                               "чтобы задать сессионный пароль")
        no_session_passwords = ("Пароль не задан для: %s. Используйте 'pass', "
                                "чтобы задать сессионный пароль")
        no_session_password_none = "Для всех аккаунтов задан пароль"

        new_email_subject = "Новое письмо от %s"
        new_email_summary_subject = "Сводка новых писем"
        new_email_count = "Вы получили %s новых писем:"
        no_new_email = "У вас нет новых писем"

        disco_identity_name = "Jabber Mail Transport"
        disco_identity_type = "smtp"
        gateway_prompt = "Пожалуйста, введите ваш email-адрес"
        gateway_description = "Отправка и получение писем через Jabber"

        cmd_force_check = "Принудительная проверка почты"
        cmd_new_account = "Новый аккаунт"
        cmd_manage_accounts = "Управление аккаунтами"
        cmd_check_mail = "Проверить почту"
        cmd_select_smtp = "Выбор SMTP"
        cmd_administration = "Администрирование"
        cmd_get_email = "Получить письма"
        cmd_get_last_error = "Показать последнюю ошибку"
        cmd_remove_account = "Удалить аккаунт"
        cmd_remove_all_accounts = "Удалить все аккаунты"
        cmd_set_default_language = "Установить язык по умолчанию"
        cmd_select_language = "Выбрать язык"
        command_completed = "Команда выполнена"
        command_canceled = "Команда отменена"
        command_error = "Ошибка команды"
        language_set = "Язык установлен: %s"
        default_language_set = "Язык по умолчанию установлен: %s"
        no_accounts = "Нет аккаунтов"
        no_emails = "Нет писем"
        select_account = "Выберите аккаунт"
        select_email = "Выберите письмо"
        select_user = "Выберите пользователя"
        select_action = "Выберите действие"
        select_account_type = "Выберите тип аккаунта"
        user_jid = "JID пользователя"
        account_name = "Имя аккаунта"
        account_jid = "JID аккаунта"
        email_subject = "Тема"
        email_from = "От"
        email_date = "Дата"
        email_body = "Текст письма"
        fetch_more = "Загрузить ещё"
        force_check = "Проверить сейчас"
        last_error = "Последняя ошибка"
        last_error_none = "Ошибок нет"
        password_hint = "Оставьте пустым, чтобы не менять текущий пароль"
        enabled = "Включён"
        disabled = "Отключён"
        online = "В сети"
        offline = "Не в сети"
        users = "Пользователи"
        accounts = "Аккаунты"
        admin = "Администратор"
        add = "Добавить"
        remove = "Удалить"
        yes = "Да"
        no = "Нет"
        done = "Готово"
        action = "Действие"
        language = "Язык"
        lang_en = "Английский"
        lang_ru = "Русский"
        lang_uk = "Украинский"
        confirm = "Подтверждение"
        cancel = "Отмена"
        nothing_to_do = "Нечего делать"
        admin_only = "Эта команда доступна только администраторам"
        restart_confirm = "Вы уверены, что хотите перезапустить сервис?"
        shutdown_confirm = "Вы уверены, что хотите остановить сервис?"
        cmd_restart = "Перезапустить сервис"
        cmd_shutdown = "Остановить сервис"
        cmd_set_welcome = "Установить приветственное сообщение"
        cmd_announce = "Объявление"
        welcome_message = "Приветственное сообщение"
        message_announce = "Объявление"
        announced = "Объявление отправлено %s пользователям"
        welcome_set = "Приветственное сообщение обновлено"
        restarting = "Перезапуск сервиса..."
        shutting_down = "Остановка сервиса..."
        result_nb_users = "Зарегистрировано пользователей: %s"
        result_nb_accounts = "Аккаунтов: %s"

        welcome_message_text = "Добро пожаловать в Jabber Mail Transport!"
        announce_message = "Объявление: %s"

        # Short labels for XEP-0439 quick-response buttons (action -> label).
        quick_labels = {
            "reg": "Нов.",
            "mod": "Изм.",
            "del": "Удал.",
            "smtp": "SMTP",
            "lang": "Язык",
            "get": "Пров.",
            "pass": "Пароль",
            "help": "Справ.",
            "exit": "Выход",
            "confirm": "Готово",
            "yes": "Да",
            "no": "Нет",
            "proto.pop3": "POP3",
            "proto.imap": "IMAP",
            "proto.smtp": "SMTP",
            "lang.en": "Eng",
            "lang.ru": "Рус",
            "lang.uk": "Укр",
            "field.name": "Имя",
            "field.enabled": "Вкл.",
            "field.login": "Логин",
            "field.password": "Пароль",
            "field.host": "Хост",
            "field.port": "Порт",
            "field.ssl": "SSL",
            "field.tls": "TLS",
            "field.encryption": "Шифр.",
            "field.store_password": "Хранить",
            "field.live_email_only": "Только live",
            "field.interval": "Интервал",
            "field.mailbox": "Ящик",
            "field.default_from": "От адр.",
            "field.default_account": "По умолч.",
            "field.mail_processing": "Обработка",
            "field.chat_action": "Чат",
            "field.online_action": "В сети",
            "field.away_action": "Отошёл",
            "field.xa_action": "Недост.",
            "field.dnd_action": "Не бесп.",
            "field.offline_action": "Офлайн",
            "opt.mail_processing.all": "Все",
            "opt.mail_processing.per_email": "По письмам",
            "opt.encryption.off": "Нет",
            "opt.encryption.tls": "SSL/TLS",
            "opt.encryption.starttls": "STARTTLS",
            "opt.action.0": "Ничего",
            "opt.action.1": "Дайджест",
            "opt.action.2": "Письмо",
        }

    class uk:
        component_name = "Jabber Mail Transport"
        register_title = "Реєстрація Jabber-підключення до пошти"

        field_login = "Логін"
        field_password = "Пароль"
        field_host = "Хост"
        field_port = "Порт"
        field_ssl = "Захищене з'єднання (SSL/TLS)"
        field_tls = "Захищене з'єднання (TLS)"
        field_encryption = "Шифрування"
        encryption_none = "Без шифрування"
        encryption_ssl_tls = "SSL/TLS"
        encryption_starttls = "STARTTLS"
        field_store_password = "Зберігати пароль на Jabber-сервері?"
        field_live_email_only = "Сповіщати лише про листи, отримані під час підключення до Jabber"
        field_interval = "Інтервал перевірки пошти (у хвилинах)"
        field_mailbox = "Шлях до поштової скриньки"
        field_default_from = "Адреса відправника"
        field_default_account = "SMTP-акаунт за замовчуванням"
        field_mail_processing = "Обробка пошти"
        mail_processing_all = "Все в одному"
        mail_processing_per_email = "JID для кожної адреси"

        field_action_0 = "Нічого не робити"
        field_action_1 = "Отримати короткий зміст"
        field_action_2 = "Отримати лист"
        presence_actions_title = "Дія при статусі:"
        field_chat_action = "Вільний для чату"
        field_online_action = "Онлайн"
        field_away_action = "Відійшов"
        field_xa_action = "Недоступний"
        field_dnd_action = "Не турбувати"
        field_offline_action = "Не в мережі"

        action_0 = "Нічого не робити"
        action_1 = "Отримати короткий зміст"
        action_2 = "Отримати лист"

        mandatory_field = "обов'язкове поле"
        not_well_formed_field = "поле заповнено некоректно"
        no_whitespace_field = "У полі не повинно бути пробілів"
        port_range = "значення має бути від 1 до 65535"
        not_a_number = "значення має бути числом"
        account_name_invalid = "Неприпустима назва акаунта (без пробілів та символів '/', '@', '%')"
        field_error = "Помилка в полі '%s': %s"
        error = "Помилка"

        help_message_1 = (
            "Ласкаво просимо до Jabber Mail Transport!\n"
            "Щоб надіслати лист, надішліть повідомлення на "
            "'<користувач>%<домен>@<jid_сервісу>' (email-адреса).\n"
            "У повідомленні можна вказати заголовки листа: To:/Bcc:/Cc:/Subject:.")
        help_message_2 = ""
        dialog_commands = (
            "Доступні команди:\n"
            "1. reg - Зареєструвати новий акаунт\n"
            "2. mod - Змінити існуючий акаунт\n"
            "3. del - Видалити акаунт\n"
            "4. smtp - Вибір SMTP-акаунта для надсилання пошти\n"
            "5. lang - Вибір мови інтерфейсу\n"
            "6. get - Примусова перевірка пошти для POP3/IMAP\n"
            "7. pass - Задати пароль акаунта для цієї сесії\n"
            "8. help або ? - Вивести довідку")
        dialog_protocol = "Оберіть протокол"
        dialog_account = "Оберіть акаунт"
        dialog_smtp = "Оберіть SMTP-акаунт"
        dialog_get = "Оберіть акаунт для перевірки"
        dialog_language = "Оберіть мову"
        dialog_delete_confirm = "Видалити цей акаунт?"
        dialog_registration = "Налаштування акаунта"
        dialog_confirm = "Підтвердити"
        dialog_exit = "Вийти"
        dialog_exited = "Вийшов з меню"
        dialog_canceled = "Скасовано"
        dialog_invalid = "Неприпустиме значення"
        dialog_error = "Помилка: %s"
        dialog_password_unchanged = "(не змінювати)"
        no_account = "Ви повинні зареєструвати поштовий акаунт, перш ніж використовувати цей сервіс"
        send_mail_ok = "Лист надіслано успішно"
        send_mail_error = "Сталася помилка під час надсилання листа: %s"
        email_config_error = "Помилка у конфігурації пошти: %s"
        invalid_sender = "Некоректна адреса відправника"
        mail_account_no_send = "Помилка: акаунти POP3/IMAP не надсилають пошту"

        account_created = "Акаунт '%s' створено"
        account_updated = "Акаунт '%s' оновлено"
        account_removed = "Акаунт '%s' видалено"
        ask_password = "Введіть пароль вашої пошти (для акаунта %s):"
        error_message = "Помилка акаунта: %s"
        account_error = "У цього акаунта помилка"
        account_disabled = "Цей акаунт вимкнено"
        cmd_set_session_password = "Задати пароль акаунта для цієї сесії"
        dialog_pass = "Оберіть акаунт для задання сесійного пароля"
        pass_password_prompt = "Введіть пароль для акаунта '%s':"
        password_saved_server = "Пароль для '%s' збережено на сервері"
        password_saved_session = "Пароль для '%s' задано для цієї сесії"
        no_session_password = ("Пароль для '%s' не задано. Використовуйте "
                               "'pass', щоб задати сесійний пароль")
        no_session_passwords = ("Пароль не задано для: %s. Використовуйте "
                                "'pass', щоб задати сесійний пароль")
        no_session_password_none = "Для всіх акаунтів задано пароль"

        new_email_subject = "Новий лист від %s"
        new_email_summary_subject = "Зведення нових листів"
        new_email_count = "Ви отримали %s нових листів:"
        no_new_email = "У вас немає нових листів"

        disco_identity_name = "Jabber Mail Transport"
        disco_identity_type = "smtp"
        gateway_prompt = "Будь ласка, введіть вашу email-адресу"
        gateway_description = "Надсилання та отримання листів через Jabber"

        cmd_force_check = "Примусова перевірка пошти"
        cmd_new_account = "Новий акаунт"
        cmd_manage_accounts = "Керування акаунтами"
        cmd_check_mail = "Перевірити пошту"
        cmd_select_smtp = "Вибір SMTP"
        cmd_administration = "Адміністрування"
        cmd_get_email = "Отримати листи"
        cmd_get_last_error = "Показати останню помилку"
        cmd_remove_account = "Видалити акаунт"
        cmd_remove_all_accounts = "Видалити всі акаунти"
        cmd_set_default_language = "Встановити мову за замовчуванням"
        cmd_select_language = "Обрати мову"
        command_completed = "Команду виконано"
        command_canceled = "Команду скасовано"
        command_error = "Помилка команди"
        language_set = "Мову встановлено: %s"
        default_language_set = "Мову за замовчуванням встановлено: %s"
        no_accounts = "Немає акаунтів"
        no_emails = "Немає листів"
        select_account = "Оберіть акаунт"
        select_email = "Оберіть лист"
        select_user = "Оберіть користувача"
        select_action = "Оберіть дію"
        select_account_type = "Оберіть тип акаунта"
        user_jid = "JID користувача"
        account_name = "Ім'я акаунта"
        account_jid = "JID акаунта"
        email_subject = "Тема"
        email_from = "Від"
        email_date = "Дата"
        email_body = "Текст листа"
        fetch_more = "Завантажити ще"
        force_check = "Перевірити зараз"
        last_error = "Остання помилка"
        last_error_none = "Помилок немає"
        password_hint = "Залиште порожнім, щоб не змінювати поточний пароль"
        enabled = "Увімкнено"
        disabled = "Вимкнено"
        online = "Онлайн"
        offline = "Не в мережі"
        users = "Користувачі"
        accounts = "Акаунти"
        admin = "Адміністратор"
        add = "Додати"
        remove = "Видалити"
        yes = "Так"
        no = "Ні"
        done = "Готово"
        action = "Дія"
        language = "Мова"
        lang_en = "Англійська"
        lang_ru = "Російська"
        lang_uk = "Українська"
        confirm = "Підтвердження"
        cancel = "Скасувати"
        nothing_to_do = "Нічого робити"
        admin_only = "Ця команда доступна лише адміністраторам"
        restart_confirm = "Ви впевнені, що хочете перезапустити сервіс?"
        shutdown_confirm = "Ви впевнені, що хочете зупинити сервіс?"
        cmd_restart = "Перезапустити сервіс"
        cmd_shutdown = "Зупинити сервіс"
        cmd_set_welcome = "Встановити вітальне повідомлення"
        cmd_announce = "Оголошення"
        welcome_message = "Вітальне повідомлення"
        message_announce = "Оголошення"
        announced = "Оголошення надіслано %s користувачам"
        welcome_set = "Вітальне повідомлення оновлено"
        restarting = "Перезапуск сервісу..."
        shutting_down = "Зупинка сервісу..."
        result_nb_users = "Зареєстровано користувачів: %s"
        result_nb_accounts = "Акаунтів: %s"

        welcome_message_text = "Ласкаво просимо до Jabber Mail Transport!"
        announce_message = "Оголошення: %s"

        # Short labels for XEP-0439 quick-response buttons (action -> label).
        quick_labels = {
            "reg": "Нов.",
            "mod": "Змін.",
            "del": "Вид.",
            "smtp": "SMTP",
            "lang": "Мова",
            "get": "Перев.",
            "pass": "Пароль",
            "help": "Дов.",
            "exit": "Вихід",
            "confirm": "Готово",
            "yes": "Так",
            "no": "Ні",
            "proto.pop3": "POP3",
            "proto.imap": "IMAP",
            "proto.smtp": "SMTP",
            "lang.en": "Eng",
            "lang.ru": "Рус",
            "lang.uk": "Укр",
            "field.name": "Ім'я",
            "field.enabled": "Увімк.",
            "field.login": "Логін",
            "field.password": "Пароль",
            "field.host": "Хост",
            "field.port": "Порт",
            "field.ssl": "SSL",
            "field.tls": "TLS",
            "field.encryption": "Шифр.",
            "field.store_password": "Збер.",
            "field.live_email_only": "Лише live",
            "field.interval": "Інтервал",
            "field.mailbox": "Скринька",
            "field.default_from": "Від адр.",
            "field.default_account": "За замовч.",
            "field.mail_processing": "Обробка",
            "field.chat_action": "Чат",
            "field.online_action": "У мережі",
            "field.away_action": "Відійшов",
            "field.xa_action": "Недост.",
            "field.dnd_action": "Не турб.",
            "field.offline_action": "Офлайн",
            "opt.mail_processing.all": "Усі",
            "opt.mail_processing.per_email": "За листами",
            "opt.encryption.off": "Немає",
            "opt.encryption.tls": "SSL/TLS",
            "opt.encryption.starttls": "STARTTLS",
            "opt.action.0": "Нічого",
            "opt.action.1": "Дайджест",
            "opt.action.2": "Лист",
        }


class LangError(Exception):
    pass
