# Backup и restore

Backup содержит базу PostgreSQL и загруженные файлы Mattermost. Считайте backup чувствительными данными и храните его в защищенном месте.

Создать backup:

```bash
python installer/mctl.py backup --install-dir /opt/company-chat
```

Восстановить backup:

```bash
python installer/mctl.py restore --install-dir /opt/company-chat --backup-id 2026-06-18T120000Z
```

Перед restore убедитесь, что выбран правильный backup ID. Restore перезаписывает текущие данные Mattermost.

Restore останавливает сервисы, восстанавливает базу и файлы, затем запускает стек заново.
