# Live smoke test

Этот чеклист проверяет MVP на реальном Linux VPS, Linux-сервере или WSL2 с Docker. Он нужен после unit-тестов: unit-тесты проверяют логику команд, но не доказывают, что Mattermost, PostgreSQL, Caddy и admin panel реально поднимаются вместе.

## Требования

- Linux VPS, Linux-сервер или WSL2.
- Docker Engine.
- Docker Compose plugin.
- Домен, который указывает на IP сервера.
- Открытые входящие порты 80 и 443.
- Доступ администратора к серверу.

## Подготовка

Выберите домен и email администратора:

```bash
export CHAT_DOMAIN=chat.example.com
export ADMIN_EMAIL=admin@example.com
export INSTALL_DIR=/opt/company-chat
```

Для локальной проверки в Docker Desktop можно использовать:

```bash
export CHAT_DOMAIN=chat.localhost
export ADMIN_EMAIL=admin@example.com
export INSTALL_DIR=./local-install-smoke
```

Если вы повторяете локальный smoke test с новым install dir и новым `.env`, сначала очистите старый smoke-стек:

```bash
docker compose --project-name company-chat --project-directory "$INSTALL_DIR" --env-file "$INSTALL_DIR/.env" -f "$INSTALL_DIR/docker-compose.yml" down --volumes
```

Используйте `down --volumes` только для локального smoke/dev-стека. В production это удалит базу и файлы Mattermost; перед любыми destructive-командами нужен backup.

## Установка

```bash
python installer/mctl.py init --domain "$CHAT_DOMAIN" --admin-email "$ADMIN_EMAIL" --install-dir "$INSTALL_DIR"
python installer/mctl.py preflight --install-dir "$INSTALL_DIR"
python installer/mctl.py up --install-dir "$INSTALL_DIR"
```

Ожидаемый результат:

- `preflight` завершается успешно.
- Docker Compose запускает `postgres`, `mattermost`, `caddy` и `admin-panel`.
- `https://$CHAT_DOMAIN` открывает Mattermost.
- `https://admin.$CHAT_DOMAIN` открывает панель обслуживания.

Для локального `*.localhost` Caddy выпускает локальный сертификат. В некоторых Windows-клиентах HTTPS-проверка может падать на доверии к локальному CA; в этом случае HTTP должен возвращать redirect `308` на HTTPS, а доступность стека дополнительно проверяется через `docker ps` и `mctl status`.

## Проверка Mattermost

1. Откройте `https://$CHAT_DOMAIN`.
2. Завершите первичную настройку Mattermost.
3. Создайте команду и канал.
4. Отправьте тестовое сообщение.
5. Загрузите небольшой файл.

## Проверка CLI

```bash
python installer/mctl.py status --install-dir "$INSTALL_DIR"
python installer/mctl.py backup --install-dir "$INSTALL_DIR"
```

Ожидаемый результат:

- `status` показывает сервисы текущего стека.
- `backup` создает директорию в `$INSTALL_DIR/backups`.

Проверить, что admin panel управляет тем же стеком через Docker socket:

```bash
docker exec company-chat-admin-panel-1 python -c "import os; from admin_service.service_ops import run_mctl; code,out=run_mctl(os.environ['INSTALL_DIR'], 'status'); print(code); print(out)"
```

Ожидаемый результат: код `0`, в выводе видны `postgres`, `mattermost`, `caddy` и `admin-panel` того же проекта `company-chat`.

## Проверка restore

Выберите созданный backup ID:

```bash
ls "$INSTALL_DIR/backups"
```

Затем выполните restore:

```bash
python installer/mctl.py restore --install-dir "$INSTALL_DIR" --backup-id 2026-06-18T120000Z
```

Ожидаемый результат:

- Команда завершается успешно.
- Mattermost снова доступен.
- Тестовое сообщение и файл присутствуют после восстановления.

## Проверка update

```bash
python installer/mctl.py update --install-dir "$INSTALL_DIR"
```

Ожидаемый результат:

- Команда выполняет pull образов.
- Затем стек поднимается через `up -d`.
- Mattermost остается доступен.

## Проверка admin panel

Панель обслуживания использует Docker socket и поэтому должна быть доступна только администраторам.

Проверьте:

- Неавторизованный POST к admin panel возвращает 403.
- Авторизованные действия `status`, `backup`, `update` управляют тем же Compose-стеком.
- Ошибки операций не показывают Python traceback в браузере.

## Что записать по итогам

- ОС и версия Docker.
- Домен и способ DNS-настройки.
- Успешно ли выпустился TLS.
- Сколько заняла установка от `init` до открытого Mattermost.
- Работают ли backup и restore.
- Ошибки и вывод команд, если что-то не прошло.
