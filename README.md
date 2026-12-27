# Paperless Backup

Sichert Paperless-ngx auf einem Synology-NAS und prüft das Backup. / Backs up Paperless-ngx on a Synology NAS and verifies the backup.

[Deutsch](#deutsch) · [English](#english)

## Deutsch

### Programm herunterladen

Bei jedem Push baut GitHub Actions das Programm für Windows, Mac (Apple-Chip und Intel) und Linux. Unter "Actions" den neuesten Lauf "Build" öffnen, die Dateien stehen unten bei "Artifacts" und werden nach 90 Tagen gelöscht.

Die Programme sind nicht signiert. macOS blockiert deshalb den ersten Start: danach unter Systemeinstellungen > Datenschutz & Sicherheit "Dennoch öffnen" wählen.

Unter Windows baut ein Doppelklick auf `build.bat` das Programm lokal und ersetzt die alte `Paperless-Backup.exe`. Dafür muss Python installiert sein.

### Backup machen

1. In DSM unter Systemsteuerung > Terminal & SNMP den SSH-Dienst aktivieren.
2. Das Programm starten und IP, DSM-Benutzer (Gruppe administrators) und Passwort eingeben.
3. Auswählen, was gesichert wird, und "Backup starten" klicken.

Paperless ist während des Kopierens kurz nicht erreichbar und startet von selbst wieder. Danach wird die Datenbank testweise in einem eigenen Container wiederhergestellt, und jede Dokumentdatei wird mit ihrer Prüfsumme verglichen.

Das Passwort wird nicht gespeichert. Backups sind unverschlüsselt und enthalten alle Dokumente und die Passwörter aus der Compose-Datei. Alte Backups werden nie gelöscht.

### Was gehört in das Backup?

| Teil | Datei | Ohne diesen Teil |
| --- | --- | --- |
| Datenbank | `database.dump` | Kein Rückweg nach einem Update |
| Dokumente | `media/` | Rückweg nach einem Update nur, solange die Dokumente auf dem NAS unverändert bleiben. Kein Schutz bei gelöschten Dateien oder Ausfall des NAS |
| Paperless-Daten | `data/` | Suchindex nach der Wiederherstellung neu aufbauen |
| Konfiguration | `compose.yaml` | Einstellungen und Passwörter selbst aufbewahren |

### Ohne das Programm

`paperless-backup.sh` auf das NAS kopieren und als root ausführen, zum Beispiel über den Aufgabenplaner:

    bash /volume2/docker/paperless-backup/paperless-backup.sh --parts database,documents,data,config --lang de

Das Ergebnis steht in `STATUS.txt` neben dem Skript, die Backups liegen im Unterordner `backups`.

### Wiederherstellen

Als root per SSH. `B` ist der Ordner des Backups. Es wird nichts gelöscht, der bisherige Stand bleibt mit der Endung `old` erhalten. Schritte für Teile, die nicht im Backup sind, weglassen. `MEDIA` und `DATA` sind die Ordner aus der Compose-Datei.

    docker stop paperless
    docker exec paperless-db sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "ALTER DATABASE \"$POSTGRES_DB\" RENAME TO paperless_old" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
    docker exec -i paperless-db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --exit-on-error' < $B/database.dump
    mv $MEDIA $MEDIA-old && cp -a $B/media $MEDIA
    mv $DATA $DATA-old && cp -a $B/data $DATA

Container, die sonst noch auf die Datenbank zugreifen, vorher ebenfalls stoppen. Danach die gesicherte Compose-Datei eintragen, beim Image die Version aus `backup-info.txt` statt `latest` angeben und das Projekt neu erstellen. Ohne den Teil "Paperless-Daten" anschließend den Suchindex neu aufbauen:

    docker exec paperless document_index reindex

Diese Schritte sind noch nicht auf einem echten NAS erprobt. Backups der ersten Programmversion liegen in `_sicherung/paperless` und haben deutsche Namen: `datenbank.dump` statt `database.dump`, `version.txt` statt `backup-info.txt`.

## English

### Download the program

On every push, GitHub Actions builds the program for Windows, Mac (Apple silicon and Intel) and Linux. Open the latest "Build" run under "Actions". The files are at the bottom under "Artifacts" and are deleted after 90 days.

The programs are not signed, so macOS blocks the first start: afterwards choose "Open Anyway" under System Settings > Privacy & Security.

On Windows, double-click `build.bat` to build the program locally and replace the old `Paperless-Backup.exe`. This needs Python.

### Make a backup

1. In DSM, enable SSH under Control Panel > Terminal & SNMP.
2. Start the program and enter IP, DSM user (administrators group) and password.
3. Select what to back up and click "Start backup".

Paperless is briefly unavailable while files are copied and starts again on its own. The database is then test-restored in a separate container, and every document file is compared with its checksum.

The password is not saved. Backups are not encrypted and contain all documents and the passwords from the compose file. Old backups are never deleted.

### What belongs in the backup?

| Part | File | Without it |
| --- | --- | --- |
| Database | `database.dump` | No way back after an update |
| Documents | `media/` | Way back after an update only while the documents on the NAS stay unchanged. No protection against deleted files or a NAS failure |
| Paperless data | `data/` | Rebuild the search index after a restore |
| Configuration | `compose.yaml` | Keep settings and passwords yourself |

### Without the program

Copy `paperless-backup.sh` to the NAS and run it as root, for example with Task Scheduler:

    bash /volume2/docker/paperless-backup/paperless-backup.sh --parts database,documents,data,config --lang en

The result is in `STATUS.txt` next to the script, backups are in the `backups` subfolder.

### Restore

Use the commands from the German section above, as root over SSH. `B` is the backup folder, `MEDIA` and `DATA` are the folders from the compose file. Nothing is deleted, the previous state is kept with the suffix `old`. Skip the steps for parts that are not in the backup, and stop any other container that uses the database first. Then put the saved compose file back, replace `latest` with the version from `backup-info.txt` and rebuild the project. These steps have not been tried on a real NAS yet.

## Tests

    python tests/test_simulated_nas.py

Starts a local SSH server with stand-ins for `sudo` and `docker`. Needs bash.

## Lizenz / License

[MIT](LICENSE)
