# Обновление

Перед обновлением создайте backup:

```bash
python installer/mctl.py backup --install-dir /opt/company-chat
```

Затем запустите обновление:

```bash
python installer/mctl.py update --install-dir /opt/company-chat
```

Если update завершился ошибкой, не удаляйте backup. Сначала соберите вывод команды `status`, затем восстановитесь из последнего успешного backup.

Update подтягивает новые container images и перезапускает стек через Docker Compose.
