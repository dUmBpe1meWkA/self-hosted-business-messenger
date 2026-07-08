# Установка

## Требования

- Linux VPS или Linux-сервер.
- Docker Engine.
- Docker Compose plugin.
- Домен, который указывает на IP сервера.
- Открытые входящие порты 80 и 443.

## Быстрый старт

```bash
python installer/mctl.py init --domain chat.example.com --admin-email admin@example.com --install-dir /opt/company-chat
python installer/mctl.py preflight --install-dir /opt/company-chat
python installer/mctl.py render --install-dir /opt/company-chat
python installer/mctl.py up --install-dir /opt/company-chat
```

После запуска откройте `https://chat.example.com` и завершите первичную настройку Mattermost.
