# Диагностика

Проверить статус:

```bash
python installer/mctl.py status --install-dir /opt/company-chat
```

Частые проблемы:

- Домен не указывает на сервер: проверьте DNS A/AAAA records.
- Порты 80 или 443 заняты: остановите другой web server.
- Docker не установлен: установите Docker Engine и Compose plugin.
- TLS не выпускается: проверьте DNS, firewall и доступность портов 80/443 извне.
