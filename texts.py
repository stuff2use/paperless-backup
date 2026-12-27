"""All user-visible texts in German and English."""
import locale

LANGUAGES = {"de": "Deutsch", "en": "English"}

TEXTS = {
    "title": ("Paperless-Backup", "Paperless Backup"),
    "language": ("Sprache", "Language"),
    "ip": ("IP-Adresse", "IP address"),
    "port": ("SSH-Port", "SSH port"),
    "user": ("DSM-Benutzer", "DSM user"),
    "password": ("Passwort", "Password"),
    "account_hint": ("Ein DSM-Konto mit Administratorrechten, nicht das Paperless-Konto. Das Passwort wird nicht gespeichert.",
                     "A DSM account with administrator rights, not the Paperless account. The password is not saved."),
    "parts": ("Was soll gesichert werden?", "What should be backed up?"),
    "part_database": ("Datenbank (Tags, Titel, Benutzer, Einstellungen)", "Database (tags, titles, users, settings)"),
    "part_documents": ("Dokumente (Originale, Archiv, Vorschaubilder)", "Documents (originals, archive, thumbnails)"),
    "part_data": ("Paperless-Daten (Suchindex, Protokolle)", "Paperless data (search index, logs)"),
    "part_config": ("Konfiguration (Compose-Datei, enthält Passwörter)", "Configuration (compose file, contains passwords)"),
    "without_database": ("Ohne Datenbank: kein Rückweg nach einem Paperless-Update. Tags, Titel und Benutzer fehlen im Backup.",
                         "Without database: no way back after a Paperless update. Tags, titles and users are missing from the backup."),
    "without_documents": ("Ohne Dokumente: Als Rückweg nach einem Update reicht das, solange die Dokumente auf dem NAS unverändert bleiben. "
                          "Gegen gelöschte Dateien oder einen Ausfall des NAS hilft es nicht.",
                          "Without documents: enough to go back after an update as long as the documents on the NAS stay unchanged. "
                          "It does not protect against deleted files or a failure of the NAS."),
    "without_documents_and_database": ("Ohne Dokumente: Gelöschte Dateien oder ein Ausfall des NAS sind nicht abgesichert.",
                                       "Without documents: no protection against deleted files or a failure of the NAS."),
    "without_data": ("Ohne Paperless-Daten: Nach einer Wiederherstellung musst du den Suchindex neu aufbauen.",
                     "Without Paperless data: you have to rebuild the search index after a restore."),
    "without_config": ("Ohne Konfiguration: Bewahre deine Compose-Datei selbst auf, sonst fehlen Einstellungen und Passwörter.",
                       "Without configuration: keep your compose file yourself, otherwise settings and passwords are missing."),
    "copy": ("Zusätzlich auf diesen Computer kopieren", "Also copy to this computer"),
    "choose": ("Ordner wählen", "Choose folder"),
    "test": ("Verbindung testen", "Test connection"),
    "start": ("Backup starten", "Start backup"),
    "close_running": ("Es läuft noch ein Vorgang. Ein Backup läuft auf dem NAS weiter, die Kopie auf den Computer bricht ab. Trotzdem schließen?",
                      "A task is still running. A backup continues on the NAS, the copy to this computer is cancelled. Close anyway?"),
    "first_title": ("Erste Verbindung", "First connection"),
    "first_connect": ("Erste Verbindung zu {host}.\n\nFingerabdruck:\n{fingerprint}\n\nIst das dein NAS im eigenen Netz?",
                      "First connection to {host}.\n\nFingerprint:\n{fingerprint}\n\nIs this your NAS in your own network?"),
    "missing_input": ("Bitte IP, Port, Benutzer und Passwort ausfüllen.", "Please fill in IP, port, user and password."),
    "missing_parts": ("Bitte mindestens einen Teil auswählen.", "Please select at least one part."),
    "connecting": ("Verbinde mit {host} ...", "Connecting to {host} ..."),
    "connected": ("Verbindung und Administratorrechte sind in Ordnung.", "Connection and administrator rights are fine."),
    "backup_done": ("Das Backup auf dem NAS ist erstellt und geprüft.", "The backup on the NAS has been created and checked."),
    "partial_done": ("Es ist ein Teil-Backup:", "It is a partial backup:"),
    "copying": ("Kopie auf den Computer wird erstellt und geprüft ...", "Creating and checking the copy on this computer ..."),
    "copy_done": ("Kopie auf dem Computer geprüft ({count} Dokumentdateien):\n{file}", "Copy on this computer checked ({count} document files):\n{file}"),
    "unexpected": ("Unerwarteter Fehler: {error}", "Unexpected error: {error}"),
    # errors
    "key_declined": ("Verbindung abgebrochen, der Schlüssel wurde nicht bestätigt.", "Connection cancelled, the key was not confirmed."),
    "key_changed": ("Der Schlüssel des NAS hat sich seit dem letzten Mal geändert. Aus Sicherheitsgründen wurde nichts gesendet. "
                    "Falls das erwartet ist, lösche die Datei {file}.",
                    "The key of the NAS has changed since last time. For safety, nothing was sent. If you expected this, delete the file {file}."),
    "login_failed": ("Anmeldung abgelehnt. Bitte Benutzer und Passwort prüfen. Der Benutzer muss zur Gruppe administrators gehören.",
                     "Login refused. Please check user and password. The user must be in the administrators group."),
    "not_ssh": ("Unter diesem Port antwortet kein SSH. Gemeint ist der SSH-Port (normal 22), nicht 5000 oder 5001.",
                "No SSH service answers on this port. Use the SSH port (usually 22), not 5000 or 5001."),
    "no_connection": ("Keine Verbindung. Ist SSH in DSM eingeschaltet (Systemsteuerung > Terminal & SNMP) und stimmen IP und Port?",
                      "No connection. Is SSH enabled in DSM (Control Panel > Terminal & SNMP), and are IP and port correct?"),
    "no_admin": ("Angemeldet, aber ohne Administratorrechte. Bitte ein Konto aus der Gruppe administrators verwenden.",
                 "Logged in, but without administrator rights. Please use an account from the administrators group."),
    "install_failed": ("Das Backup-Skript konnte nicht auf das NAS kopiert werden: {error}", "The backup script could not be copied to the NAS: {error}"),
    "disconnected": ("Die Verbindung ist abgerissen. Das Backup läuft auf dem NAS weiter, das Ergebnis steht dort in {file}.",
                     "The connection was lost. The backup continues on the NAS, the result will be in {file} there."),
    "backup_failed": ("Das Backup ist fehlgeschlagen. Details stehen im Protokoll.", "The backup failed. See the log for details."),
    "pc_space": ("Auf dem Computer ist zu wenig Platz für die Kopie. Das Backup auf dem NAS ist in Ordnung.",
                 "Not enough space for the copy on this computer. The backup on the NAS is fine."),
    "copy_incomplete": ("Die Kopie auf dem Computer ist unvollständig. Das Backup auf dem NAS ist in Ordnung.",
                        "The copy on this computer is incomplete. The backup on the NAS is fine."),
    "copy_damaged": ("Die Kopie auf dem Computer ist beschädigt. Das Backup auf dem NAS ist in Ordnung.",
                     "The copy on this computer is damaged. The backup on the NAS is fine."),
}


def text(lang, key, **values):
    return TEXTS[key][0 if lang == "de" else 1].format(**values)


def partial_hints(lang, parts):
    """What a backup with only these parts does not cover, one line per missing part."""
    keys = []
    for part in ("database", "documents", "data", "config"):
        if part not in parts:
            keys.append("without_documents_and_database" if part == "documents" and "database" not in parts else "without_" + part)
    return "\n".join(text(lang, k) for k in keys)


def system_language():
    try:
        name = locale.getlocale()[0] or ""
    except ValueError:
        name = ""
    return "de" if name.lower().startswith(("de", "german")) else "en"
