import hashlib
import io
import json
import os
import queue
import re
import shutil
import socket
import sqlite3
import sys
import threading
import time
import tkinter as tk
import zipfile
from tkinter import filedialog, messagebox

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

try:
    from PIL import Image
except Exception:
    Image = None

try:
    import pystray
except Exception:  # brak biblioteki albo brak obsługi zasobnika w systemie
    pystray = None

try:
    import winreg
except ImportError:  # inny system niż Windows
    winreg = None

WIN = sys.platform.startswith("win")
LINUX = sys.platform.startswith("linux")

if getattr(sys, "frozen", False):
    KAT = os.path.dirname(sys.executable)  # folder, w którym leży program
    ZASOBY = sys._MEIPASS  # tu PyInstaller trzyma logo i ikonę
else:
    KAT = os.path.dirname(os.path.abspath(__file__))
    ZASOBY = KAT


def folder_pobrane():
    """Folder Pobrane. Na Linuxie czyta ustawienia systemu (np. 'Pobrane')."""
    dom = os.path.expanduser("~")
    domyslny = os.path.join(dom, "Downloads")
    if LINUX:
        try:
            plik = os.path.join(dom, ".config", "user-dirs.dirs")
            with open(plik, encoding="utf-8") as f:
                for linia in f:
                    if linia.startswith("XDG_DOWNLOAD_DIR="):
                        sc = linia.split("=", 1)[1].strip().strip('"')
                        sc = sc.replace("$HOME", dom)
                        if sc:
                            return sc
        except OSError:
            pass
    return domyslny


DB = os.path.join(KAT, "baza.db")
LOGO = os.path.join(ZASOBY, "logo.png")
IKONA = os.path.join(ZASOBY, "kangur.ico")
KWAR = os.path.join(KAT, "kwarantanna")
INDEKS = os.path.join(KWAR, "indeks.txt")
USTAWIENIA = os.path.join(KAT, "ustawienia.json")
POBRANE = folder_pobrane()
POMIN = (".crdownload", ".part", ".tmp", ".partial")

KLUCZ_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAZWA_AUTOSTART = "Kangooblocker"
AUTOSTART_PLIK = os.path.join(os.path.expanduser("~"), ".config", "autostart",
                              "kangooblocker.desktop")
AUTOSTART_OBSLUGA = (winreg is not None) or LINUX
PORT_INSTANCJI = 48653

# czcionki: na Linuxie używamy tych, które są w większości systemów
SANS = "Segoe UI" if WIN else "DejaVu Sans"
SYM = "Segoe UI Symbol" if WIN else "DejaVu Sans"
MONO = "Consolas" if WIN else "DejaVu Sans Mono"

POMARANCZ = "#D9801F"
CIEMNY_POM = "#C06F15"
CZERWONY = "#C62828"

JASNY = {"tlo": "#EDEDED", "tekst": "#000000", "tekst2": "#444444",
         "pole": "#FFFFFF", "pole_tekst": "#000000",
         "ok": "#1B7F3B", "zagrozenie": "#C62828", "info": "#444444"}
CIEMNY = {"tlo": "#2B2B2B", "tekst": "#EDEDED", "tekst2": "#B8B8B8",
          "pole": "#1E1E1E", "pole_tekst": "#EDEDED",
          "ok": "#5CD68A", "zagrozenie": "#FF6B6B", "info": "#BBBBBB"}

AKCJE = ("pytaj", "kwarantanna", "ostrzegaj")
JEZYKI = (("en", "English"), ("pl", "Polski"), ("ru", "Русский"))
DOMYSLNE = {"foldery": [POBRANE], "akcja": "pytaj", "monitor_start": False,
            "ciemny": False, "wyjatki": [], "jezyk": "en"}

# --- tłumaczenia: klucz -> (polski, angielski, rosyjski) ---
LANG = "en"
INDEKS_JEZYKA = {"pl": 0, "en": 1, "ru": 2}
TEKSTY = {
    "gotowy": ("Gotowy.", "Ready.", "Готово."),
    "btn_skanuj_plik": ("Skanuj plik", "Scan file", "Проверить файл"),
    "btn_skanuj_folder": ("Skanuj folder", "Scan folder", "Проверить папку"),
    "btn_importuj": ("Importuj bazę", "Import database", "Импорт базы"),
    "btn_monitor_wl": ("Włącz monitor", "Start monitor", "Включить монитор"),
    "btn_monitor_wyl": ("Wyłącz monitor", "Stop monitor", "Выключить монитор"),
    "btn_kwar": ("Kwarantanna", "Quarantine", "Карантин"),
    "info_baza": ("Hashy w bazie: {n}", "Hashes in database: {n}", "Хэшей в базе: {n}"),
    "monitor_label": ("Monitor: {stan}", "Monitor: {stan}", "Монитор: {stan}"),
    "stan_on": ("włączony", "on", "включён"),
    "stan_off": ("wyłączony", "off", "выключен"),
    "tray_pokaz": ("Pokaż okno", "Show window", "Показать окно"),
    "tray_monitor": ("Monitor folderów", "Folder monitor", "Монитор папок"),
    "tray_zamknij": ("Zamknij Kangooblocker", "Quit Kangooblocker",
                     "Выйти из Kangooblocker"),
    "tray_tlo": ("Działam w tle. Prawy klik na ikonie, aby zamknąć.",
                 "Running in the background. Right-click the icon to quit.",
                 "Работаю в фоне. Щёлкните значок правой кнопкой, чтобы выйти."),
    "tray_zagr_kwar": ("Zagrożenie: {nazwa}. Plik przeniesiono do kwarantanny.",
                       "Threat: {nazwa}. The file was moved to quarantine.",
                       "Угроза: {nazwa}. Файл перемещён в карантин."),
    "tray_zagr_zostaw": ("Wykryto zagrożenie: {nazwa}. Plik został zostawiony.",
                         "Threat detected: {nazwa}. The file was left in place.",
                         "Обнаружена угроза: {nazwa}. Файл оставлен на месте."),
    "log_monitor_zagr": ("[monitor] ZAGROŻENIE: {nazwa}  [{zr}]",
                         "[monitor] THREAT: {nazwa}  [{zr}]",
                         "[монитор] УГРОЗА: {nazwa}  [{zr}]"),
    "log_monitor_ok": ("[monitor] {nazwa}: nie ma w bazie znanych zagrożeń.",
                       "[monitor] {nazwa}: not found in the database of known threats.",
                       "[монитор] {nazwa}: нет в базе известных угроз."),
    "log_auto_kwar": ("Automatycznie przeniesiono do kwarantanny: {sciezka}",
                      "Automatically moved to quarantine: {sciezka}",
                      "Автоматически перемещено в карантин: {sciezka}"),
    "log_blad_przeniesienia": ("Nie udało się przenieść pliku: {e}",
                               "Could not move the file: {e}",
                               "Не удалось переместить файл: {e}"),
    "log_ostrzegaj": ("Plik zostawiony (tryb: tylko ostrzegaj): {sciezka}",
                      "File left in place (mode: warn only): {sciezka}",
                      "Файл оставлен (режим: только предупреждать): {sciezka}"),
    "alarm_tytul": ("Kangooblocker - UWAGA", "Kangooblocker - WARNING",
                    "Kangooblocker - ВНИМАНИЕ"),
    "alarm_naglowek": ("⚠ Wykryto znane zagrożenie", "⚠ Known threat detected",
                       "⚠ Обнаружена известная угроза"),
    "alarm_zrodlo": ("Źródło: {zr}", "Source: {zr}", "Источник: {zr}"),
    "alarm_nieotwieraj": ("Nie otwieraj tego pliku.", "Do not open this file.",
                          "Не открывайте этот файл."),
    "btn_usun_plik": ("Usuń plik", "Delete file", "Удалить файл"),
    "btn_zostaw": ("Zostaw", "Keep", "Оставить"),
    "log_usunieto": ("Usunięto plik: {sciezka}", "File deleted: {sciezka}",
                     "Файл удалён: {sciezka}"),
    "log_brak_pliku": ("Pliku już nie ma: {sciezka}",
                       "The file no longer exists: {sciezka}",
                       "Файла больше нет: {sciezka}"),
    "log_blad_usuniecia": ("Nie udało się usunąć pliku: {e}",
                           "Could not delete the file: {e}",
                           "Не удалось удалить файл: {e}"),
    "log_do_kwar": ("Przeniesiono do kwarantanny: {sciezka}",
                    "Moved to quarantine: {sciezka}",
                    "Перемещено в карантин: {sciezka}"),
    "log_zostawiony": ("Plik zostawiony (decyzja użytkownika): {sciezka}",
                       "File kept (user's decision): {sciezka}",
                       "Файл оставлен (решение пользователя): {sciezka}"),
    "kw_tytul": ("Kangooblocker - Kwarantanna", "Kangooblocker - Quarantine",
                 "Kangooblocker - Карантин"),
    "kw_naglowek": ("Pliki w kwarantannie", "Files in quarantine",
                    "Файлы в карантине"),
    "kw_podpowiedz": ("Zaznacz plik i wybierz, co z nim zrobić.",
                      "Select a file and choose what to do with it.",
                      "Выберите файл и действие."),
    "kw_z": ("(z: {folder})", "(from: {folder})", "(из: {folder})"),
    "kw_pusta": ("Kwarantanna jest pusta.", "Quarantine is empty.", "Карантин пуст."),
    "kw_zaznacz": ("Najpierw zaznacz plik na liście.",
                   "Select a file in the list first.",
                   "Сначала выберите файл в списке."),
    "kw_potwierdz_przywroc": (
        "Ten plik został uznany za znane zagrożenie:\n\n{nazwa}\n\nCzy na pewno go przywrócić?",
        "This file was flagged as a known threat:\n\n{nazwa}\n\nAre you sure you want to restore it?",
        "Этот файл признан известной угрозой:\n\n{nazwa}\n\nВы уверены, что хотите его восстановить?"),
    "kw_przywrocono": ("Przywrócono z kwarantanny: {cel}",
                       "Restored from quarantine: {cel}",
                       "Восстановлено из карантина: {cel}"),
    "kw_blad_przywracania": ("Nie udało się przywrócić pliku: {e}",
                             "Could not restore the file: {e}",
                             "Не удалось восстановить файл: {e}"),
    "kw_potwierdz_usun": (
        "Usunąć na stałe?\n\n{nazwa}\n\nTej operacji nie można cofnąć.",
        "Delete permanently?\n\n{nazwa}\n\nThis cannot be undone.",
        "Удалить навсегда?\n\n{nazwa}\n\nЭто действие нельзя отменить."),
    "kw_usunieto": ("Usunięto z kwarantanny: {nazwa}",
                    "Deleted from quarantine: {nazwa}",
                    "Удалено из карантина: {nazwa}"),
    "btn_przywroc": ("Przywróć", "Restore", "Восстановить"),
    "btn_usun_stale": ("Usuń na stałe", "Delete permanently", "Удалить навсегда"),
    "btn_zamknij": ("Zamknij", "Close", "Закрыть"),
    "ust_tytul": ("Kangooblocker - Ustawienia", "Kangooblocker - Settings",
                  "Kangooblocker - Настройки"),
    "ust_jezyk": ("Język", "Language", "Язык"),
    "ust_foldery": ("Foldery pod ochroną", "Protected folders", "Защищаемые папки"),
    "ust_foldery_opis": ("Monitor skanuje każdy nowy plik w tych folderach.",
                         "The monitor scans every new file in these folders.",
                         "Монитор проверяет каждый новый файл в этих папках."),
    "btn_dodaj_folder": ("Dodaj folder", "Add folder", "Добавить папку"),
    "btn_dodaj_plik": ("Dodaj plik", "Add file", "Добавить файл"),
    "btn_usun_zazn": ("Usuń zaznaczony", "Remove selected", "Удалить выбранное"),
    "ust_akcja": ("Co robić po wykryciu zagrożenia przez monitor",
                  "What to do when the monitor finds a threat",
                  "Что делать, когда монитор находит угрозу"),
    "akcja_pytaj": ("Zawsze pytać (usuń / kwarantanna / zostaw)",
                    "Always ask (delete / quarantine / keep)",
                    "Всегда спрашивать (удалить / карантин / оставить)"),
    "akcja_kwar": ("Od razu przenieść do kwarantanny",
                   "Move to quarantine immediately",
                   "Сразу перемещать в карантин"),
    "akcja_ostrzegaj": ("Tylko ostrzec, plik zostaje",
                        "Only warn, keep the file",
                        "Только предупреждать, файл остаётся"),
    "ust_uruchamianie": ("Uruchamianie", "Startup", "Запуск"),
    "ust_monitor_start": ("Włącz monitor od razu po starcie programu",
                          "Start the monitor when the program starts",
                          "Включать монитор при запуске программы"),
    "ust_autostart": ("Autostart: uruchamiaj z systemem (w zasobniku, z monitorem)",
                      "Autostart: run at login (in the tray, with the monitor)",
                      "Автозапуск: запускать при входе в систему (в трее, с монитором)"),
    "ust_wyjatki": ("Wyjątki", "Exceptions", "Исключения"),
    "ust_wyjatki_opis": (
        "Tych plików i folderów monitor oraz „Skanuj folder” nie sprawdzają. Przydatne przy fałszywych alarmach.",
        "The monitor and “Scan folder” skip these files and folders. Useful for false alarms.",
        "Монитор и «Проверить папку» пропускают эти файлы и папки. Полезно при ложных срабатываниях."),
    "btn_zapisz": ("Zapisz", "Save", "Сохранить"),
    "btn_anuluj": ("Anuluj", "Cancel", "Отмена"),
    "ust_min_folder": ("Dodaj przynajmniej jeden folder do pilnowania.",
                       "Add at least one folder to protect.",
                       "Добавьте хотя бы одну папку для защиты."),
    "log_ust_zapisane": ("Ustawienia zapisane.", "Settings saved.",
                         "Настройки сохранены."),
    "log_ust_blad": ("Nie udało się zapisać pliku ustawienia.json.",
                     "Could not save ustawienia.json.",
                     "Не удалось сохранить ustawienia.json."),
    "log_autostart_on": ("Autostart włączony.", "Autostart enabled.",
                         "Автозапуск включён."),
    "log_autostart_off": ("Autostart wyłączony.", "Autostart disabled.",
                          "Автозапуск выключен."),
    "log_autostart_blad": ("Nie udało się zmienić autostartu: {e}",
                           "Could not change autostart: {e}",
                           "Не удалось изменить автозапуск: {e}"),
    "log_brak_folderow": (
        "Nie znaleziono żadnego z folderów do pilnowania. Sprawdź Ustawienia.",
        "None of the protected folders were found. Check Settings.",
        "Ни одна из защищаемых папок не найдена. Проверьте настройки."),
    "log_monitor_on": ("Monitor włączony. Pilnuję: {foldery}",
                       "Monitor started. Watching: {foldery}",
                       "Монитор включён. Слежу за: {foldery}"),
    "log_monitor_off": ("Monitor wyłączony.", "Monitor stopped.", "Монитор выключен."),
    "status_skanuje": ("Skanuję...", "Scanning...", "Проверяю..."),
    "log_blad": ("Błąd: {e}", "Error: {e}", "Ошибка: {e}"),
    "log_zagr": ("ZAGROŻENIE: {nazwa}  [{zr}]", "THREAT: {nazwa}  [{zr}]",
                 "УГРОЗА: {nazwa}  [{zr}]"),
    "log_plik_ok": (
        "{nazwa}: nie znaleziono w bazie znanych zagrożeń (to nie gwarantuje, że plik jest bezpieczny).",
        "{nazwa}: not found in the database of known threats (this does not guarantee the file is safe).",
        "{nazwa}: не найден в базе известных угроз (это не гарантирует, что файл безопасен)."),
    "status_sprawdzono": ("Sprawdzono plików: {ile}...", "Files checked: {ile}...",
                          "Проверено файлов: {ile}..."),
    "log_blad_bazy": ("Błąd bazy: {e}", "Database error: {e}", "Ошибка базы: {e}"),
    "log_folder_ok": ("Sprawdzono plików: {ile}. Nie znaleziono znanych zagrożeń.",
                      "Files checked: {ile}. No known threats found.",
                      "Проверено файлов: {ile}. Известных угроз не найдено."),
    "log_folder_zagr": ("Sprawdzono plików: {ile}. Zagrożeń: {n}.",
                        "Files checked: {ile}. Threats: {n}.",
                        "Проверено файлов: {ile}. Угроз: {n}."),
    "imp_tytul": ("Wybierz plik z hashami (ZIP lub TXT)",
                  "Choose a hash file (ZIP or TXT)",
                  "Выберите файл с хэшами (ZIP или TXT)"),
    "imp_typ": ("Hashe", "Hashes", "Хэши"),
    "imp_wszystkie": ("Wszystkie", "All files", "Все файлы"),
    "status_import": ("Wczytuję bazę (to może potrwać minutę lub dwie)...",
                      "Loading the database (this may take a minute or two)...",
                      "Загружаю базу (это может занять минуту-две)..."),
    "log_import_ok": ("Wczytano hashy z pliku: {n}.", "Hashes loaded from file: {n}.",
                      "Загружено хэшей из файла: {n}."),
    "log_import_blad": ("Błąd importu: {e}", "Import error: {e}",
                        "Ошибка импорта: {e}"),
}


def ustaw_jezyk(kod):
    global LANG
    LANG = kod if kod in INDEKS_JEZYKA else "en"


def t(klucz, **kw):
    tekst = TEKSTY[klucz][INDEKS_JEZYKA[LANG]]
    return tekst.format(**kw) if kw else tekst


# --- ikona okna (Windows: .ico, Linux: obraz PNG z pliku .ico) ---
_IKONY = []


def ustaw_ikone(okno):
    try:
        if WIN:
            okno.iconbitmap(IKONA)
        elif Image is not None:
            from PIL import ImageTk
            obraz = ImageTk.PhotoImage(Image.open(IKONA))
            _IKONY.append(obraz)
            okno.iconphoto(True, obraz)
    except Exception:
        pass


# --- ustawienia ---
def wczytaj_ustawienia():
    u = {k: (list(v) if isinstance(v, list) else v) for k, v in DOMYSLNE.items()}
    try:
        with open(USTAWIENIA, encoding="utf-8") as f:
            dane = json.load(f)
        if isinstance(dane, dict):
            for k in u:
                if k in dane and type(dane[k]) == type(u[k]):
                    u[k] = dane[k]
    except (OSError, ValueError):
        pass
    if u["akcja"] not in AKCJE:
        u["akcja"] = "pytaj"
    if u["jezyk"] not in INDEKS_JEZYKA:
        u["jezyk"] = "en"
    if not u["foldery"]:
        u["foldery"] = [POBRANE]
    return u


def zapisz_ustawienia(u):
    try:
        with open(USTAWIENIA, "w", encoding="utf-8") as f:
            json.dump(u, f, indent=2, ensure_ascii=False)
        return True
    except OSError:
        return False


# --- skanowanie ---
def sha256_pliku(sciezka):
    h = hashlib.sha256()
    with open(sciezka, "rb") as f:
        for blok in iter(lambda: f.read(65536), b""):
            h.update(blok)
    return h.hexdigest()


def sprawdz(db, h):
    w = db.execute("SELECT zrodlo FROM hashe WHERE h = ?", (h,)).fetchone()
    return w[0] if w else None


def przygotuj_baze():
    db = sqlite3.connect(DB)
    db.execute("CREATE TABLE IF NOT EXISTS hashe (h TEXT PRIMARY KEY, zrodlo TEXT)")
    db.commit()
    db.close()


def liczba_hashy():
    try:
        db = sqlite3.connect(DB)
        n = db.execute("SELECT COUNT(*) FROM hashe").fetchone()[0]
        db.close()
        return n
    except sqlite3.Error:
        return 0


def norm(sciezka):
    return os.path.normcase(os.path.abspath(sciezka))


def czy_wyjatek(sciezka, wyjatki):
    """Prawda, jeśli ścieżka jest wyjątkiem (lub leży w folderze-wyjątku)."""
    n = norm(sciezka)
    for w in list(wyjatki) + [KWAR]:
        nw = norm(w)
        if n == nw or n.startswith(nw + os.sep):
            return True
    return False


# --- kwarantanna ---
def do_kwarantanny(sciezka):
    os.makedirs(KWAR, exist_ok=True)
    nowa = f"{int(time.time())}_{os.path.basename(sciezka)}.kang"
    cel = os.path.join(KWAR, nowa)
    shutil.move(sciezka, cel)
    try:
        os.chmod(cel, 0o600)  # na Linuxie zdejmuje prawo do uruchamiania
    except OSError:
        pass
    with open(INDEKS, "a", encoding="utf-8") as f:
        f.write(f"{nowa}|{sciezka}\n")


def wczytaj_indeks():
    """Zwraca listę (nazwa_w_kwarantannie, oryginalna_sciezka) dla istniejących plików."""
    wpisy = []
    try:
        with open(INDEKS, encoding="utf-8") as f:
            for linia in f:
                linia = linia.rstrip("\n")
                if "|" not in linia:
                    continue
                nazwa, oryg = linia.split("|", 1)
                if os.path.exists(os.path.join(KWAR, nazwa)):
                    wpisy.append((nazwa, oryg))
    except OSError:
        pass
    return wpisy


def zapisz_indeks(wpisy):
    os.makedirs(KWAR, exist_ok=True)
    with open(INDEKS, "w", encoding="utf-8") as f:
        for nazwa, oryg in wpisy:
            f.write(f"{nazwa}|{oryg}\n")


# --- autostart (Windows: rejestr, Linux: plik .desktop) ---
def polecenie_autostartu():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --tray'
    if WIN:
        pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        return f'"{pythonw}" "{os.path.abspath(__file__)}" --tray'
    return f'"{sys.executable}" "{os.path.abspath(__file__)}" --tray'


def autostart_wlaczony():
    if winreg is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KLUCZ_RUN) as k:
                winreg.QueryValueEx(k, NAZWA_AUTOSTART)
            return True
        except OSError:
            return False
    if LINUX:
        return os.path.exists(AUTOSTART_PLIK)
    return False


def ustaw_autostart(wlacz):
    if winreg is not None:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KLUCZ_RUN, 0,
                            winreg.KEY_SET_VALUE) as k:
            if wlacz:
                winreg.SetValueEx(k, NAZWA_AUTOSTART, 0, winreg.REG_SZ,
                                  polecenie_autostartu())
            else:
                try:
                    winreg.DeleteValue(k, NAZWA_AUTOSTART)
                except FileNotFoundError:
                    pass
    elif LINUX:
        if wlacz:
            os.makedirs(os.path.dirname(AUTOSTART_PLIK), exist_ok=True)
            with open(AUTOSTART_PLIK, "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\n"
                        "Type=Application\n"
                        "Name=Kangooblocker\n"
                        f"Exec={polecenie_autostartu()}\n"
                        "X-GNOME-Autostart-enabled=true\n")
        else:
            try:
                os.remove(AUTOSTART_PLIK)
            except FileNotFoundError:
                pass


def jedna_instancja():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", PORT_INSTANCJI))
    except OSError:
        return None
    return s


class Straznik(FileSystemEventHandler):
    """Skanuje każdy nowy plik w pilnowanych folderach."""

    def __init__(self, q, pomijaj, wyjatek):
        self.q = q
        self.pomijaj = pomijaj
        self.wyjatek = wyjatek

    def on_created(self, event):
        if not event.is_directory:
            self.uruchom(event.src_path)

    def on_moved(self, event):
        # przeglądarki zmieniają nazwę pliku tymczasowego na docelową
        if not event.is_directory:
            self.uruchom(event.dest_path)

    def uruchom(self, sciezka):
        threading.Thread(target=self.skanuj, args=(sciezka,), daemon=True).start()

    def poczekaj(self, sciezka):
        ostatni = -1
        for _ in range(120):
            try:
                rozmiar = os.path.getsize(sciezka)
            except OSError:
                return False
            if rozmiar == ostatni:
                return True
            ostatni = rozmiar
            time.sleep(1)
        return False

    def skanuj(self, sciezka):
        if norm(sciezka) in self.pomijaj:  # plik przywrócony przez użytkownika
            self.pomijaj.discard(norm(sciezka))
            return
        if self.wyjatek(sciezka):
            return
        if sciezka.lower().endswith(POMIN) or not self.poczekaj(sciezka):
            return
        try:
            h = sha256_pliku(sciezka)
            db = sqlite3.connect(DB)
            zr = sprawdz(db, h)
            db.close()
        except (OSError, sqlite3.Error):
            return
        nazwa = os.path.basename(sciezka)
        if zr:
            self.q.put(("zagrozenie", t("log_monitor_zagr", nazwa=nazwa, zr=zr)))
            self.q.put(("alarm_monitor", (sciezka, zr)))
        else:
            self.q.put(("ok", t("log_monitor_ok", nazwa=nazwa)))


class App:
    def __init__(self):
        przygotuj_baze()
        self.ust = wczytaj_ustawienia()
        ustaw_jezyk(self.ust["jezyk"])
        self.kol = CIEMNY if self.ust["ciemny"] else JASNY
        self.rejestr = []
        self.historia = []
        self.root = tk.Tk()
        ustaw_ikone(self.root)
        self.root.title("Kangooblocker - 1.0.0")
        self.root.geometry("1000x650")
        self.r(self.root, bg="tlo")
        self.root.protocol("WM_DELETE_WINDOW", self.zamknij)
        self.q = queue.Queue()
        self.obserwator = None
        self.tray = None
        self.powiadomiono = False
        self.pomijaj = set()
        self.okno_ust = None
        self.buduj_naglowek()
        self.buduj_srodek()
        self.buduj_tray()
        self.odswiez_info()
        self.root.after(100, self.pompa)

    # --- motyw ---
    def r(self, widget, **opcje):
        """Rejestruje widżet, żeby zmieniał kolory razem z motywem."""
        self.rejestr.append((widget, opcje))
        widget.config(**{o: self.kol[k] for o, k in opcje.items()})
        return widget

    def ustaw_tagi(self):
        k = self.kol
        self.wynik.tag_config("ok", foreground=k["ok"])
        self.wynik.tag_config("zagrozenie", foreground=k["zagrozenie"],
                              font=(MONO, 11, "bold"))
        self.wynik.tag_config("info", foreground=k["info"])

    def zastosuj_motyw(self):
        self.kol = CIEMNY if self.ust["ciemny"] else JASNY
        for widget, opcje in self.rejestr:
            try:
                widget.config(**{o: self.kol[k] for o, k in opcje.items()})
            except tk.TclError:
                pass
        self.ustaw_tagi()
        self.btn_motyw.config(text="☀" if self.ust["ciemny"] else "☾")

    def przelacz_motyw(self):
        self.ust["ciemny"] = not self.ust["ciemny"]
        zapisz_ustawienia(self.ust)
        self.zastosuj_motyw()

    # --- zmiana języka: odbudowa interfejsu ---
    def przebuduj_ui(self):
        for w in self.root.winfo_children():
            w.destroy()
        self.rejestr = []
        self.rejestr.append((self.root, {"bg": "tlo"}))
        self.okno_ust = None
        self.buduj_naglowek()
        self.buduj_srodek()
        self.wynik.config(state="normal")
        for tekst, tag in self.historia:
            self.wynik.insert("end", tekst + "\n", tag)
        self.wynik.see("end")
        self.wynik.config(state="disabled")
        if self.obserwator is not None:
            self.przycisk_monitor.config(text=t("btn_monitor_wyl"))
        self.odswiez_info()
        self.przebuduj_tray()

    # --- zasobnik systemowy ---
    def buduj_tray(self):
        if pystray is None or Image is None:
            return
        try:
            try:
                obraz = Image.open(IKONA)
            except (OSError, ValueError):
                obraz = Image.new("RGB", (64, 64), (217, 128, 31))
            menu = pystray.Menu(
                pystray.MenuItem(t("tray_pokaz"),
                                 lambda i, it: self.q.put(("cmd", "pokaz")),
                                 default=True),
                pystray.MenuItem(t("tray_monitor"),
                                 lambda i, it: self.q.put(("cmd", "monitor")),
                                 checked=lambda it: self.obserwator is not None),
                pystray.MenuItem(t("tray_zamknij"),
                                 lambda i, it: self.q.put(("cmd", "zamknij"))))
            self.tray = pystray.Icon("Kangooblocker", obraz, "Kangooblocker", menu)
            self.tray.run_detached()
        except Exception:
            self.tray = None  # brak zasobnika: okno zamyka się normalnie

    def przebuduj_tray(self):
        if self.tray is None:
            return
        try:
            self.tray.stop()
        except Exception:
            pass
        self.tray = None
        self.buduj_tray()

    def powiadom(self, tekst):
        if self.tray is not None:
            try:
                self.tray.notify(tekst, "Kangooblocker")
            except Exception:
                pass

    def pokaz_okno(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def zamknij(self):
        """Krzyżyk: chowa okno do zasobnika (jeśli jest), inaczej zamyka."""
        if self.tray is not None:
            self.root.withdraw()
            if not self.powiadomiono:
                self.powiadomiono = True
                self.powiadom(t("tray_tlo"))
        else:
            self.zamknij_calkiem()

    def zamknij_calkiem(self):
        self.zatrzymaj_monitor()
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.root.destroy()

    # --- interfejs ---
    def buduj_naglowek(self):
        g = tk.Frame(self.root, bg=POMARANCZ, height=130)
        g.pack(fill="x")
        g.pack_propagate(False)
        if os.path.exists(LOGO):
            try:
                img = tk.PhotoImage(file=LOGO)
                img = img.subsample(max(1, img.height() // 100))
                self.logo = img
                tk.Label(g, image=img, bg=POMARANCZ).pack(side="left", padx=15)
            except tk.TclError:
                pass
        tk.Label(g, text="KangooBlocker", font=(SANS, 24),
                 bg=POMARANCZ, fg="white").pack(side="left", padx=5)
        self.btn_motyw = tk.Button(
            g, text="☀" if self.ust["ciemny"] else "☾", font=(SYM, 20),
            bg=POMARANCZ, fg="white", activebackground=CIEMNY_POM,
            activeforeground="white", bd=0, command=self.przelacz_motyw)
        self.btn_motyw.pack(side="right", padx=8)
        tk.Button(g, text="⚙", font=(SYM, 20), bg=POMARANCZ,
                  fg="white", activebackground=CIEMNY_POM, activeforeground="white",
                  bd=0, command=self.okno_ustawien).pack(side="right", padx=8)
        self.info = tk.StringVar()
        tk.Label(g, textvariable=self.info, font=(SANS, 12),
                 bg=POMARANCZ, fg="white", justify="right").pack(side="right", padx=20)

    def przycisk(self, rodzic, tekst, cmd):
        b = tk.Button(rodzic, text=tekst, command=cmd, font=(SANS, 13),
                      bg=POMARANCZ, fg="white", activebackground=CIEMNY_POM,
                      activeforeground="white", bd=0, padx=20, pady=12)
        b.pack(side="left", padx=(0, 12))
        return b

    def buduj_srodek(self):
        s = self.r(tk.Frame(self.root), bg="tlo")
        s.pack(fill="both", expand=True, padx=30, pady=20)
        rzad = self.r(tk.Frame(s), bg="tlo")
        rzad.pack(fill="x")
        self.przycisk(rzad, t("btn_skanuj_plik"), self.skanuj_plik)
        self.przycisk(rzad, t("btn_skanuj_folder"), self.skanuj_folder)
        self.przycisk(rzad, t("btn_importuj"), self.importuj)
        self.przycisk_monitor = self.przycisk(rzad, t("btn_monitor_wl"),
                                              self.przelacz_monitor)
        rzad2 = self.r(tk.Frame(s), bg="tlo")
        rzad2.pack(fill="x", pady=(10, 0))
        self.przycisk(rzad2, t("btn_kwar"), self.okno_kwarantanny)
        self.status = tk.StringVar(value=t("gotowy"))
        self.r(tk.Label(s, textvariable=self.status, font=(SANS, 11)),
               bg="tlo", fg="tekst2").pack(anchor="w", pady=(15, 5))
        ramka = self.r(tk.Frame(s), bg="tlo")
        ramka.pack(fill="both", expand=True)
        pasek = tk.Scrollbar(ramka)
        pasek.pack(side="right", fill="y")
        self.wynik = self.r(
            tk.Text(ramka, state="disabled", font=(MONO, 11), bd=0, wrap="word",
                    yscrollcommand=pasek.set),
            bg="pole", fg="pole_tekst", insertbackground="pole_tekst")
        self.wynik.pack(side="left", fill="both", expand=True)
        pasek.config(command=self.wynik.yview)
        self.ustaw_tagi()

    def pisz(self, tekst, tag):
        self.historia.append((tekst, tag))
        self.historia = self.historia[-500:]
        self.wynik.config(state="normal")
        self.wynik.insert("end", tekst + "\n", tag)
        self.wynik.see("end")
        self.wynik.config(state="disabled")

    def odswiez_info(self):
        n = f"{liczba_hashy():,}".replace(",", " ")
        stan = t("stan_on") if self.obserwator else t("stan_off")
        self.info.set(t("info_baza", n=n) + "\n" + t("monitor_label", stan=stan))

    def pompa(self):
        try:
            while True:
                typ, tekst = self.q.get_nowait()
                if typ == "status":
                    self.status.set(tekst)
                elif typ == "baza":
                    self.odswiez_info()
                elif typ == "alarm":
                    self.okno_alarmu(*tekst)
                elif typ == "alarm_monitor":
                    self.obsluz_alarm_monitor(*tekst)
                elif typ == "cmd":
                    if tekst == "pokaz":
                        self.pokaz_okno()
                    elif tekst == "monitor":
                        self.przelacz_monitor()
                    elif tekst == "zamknij":
                        self.zamknij_calkiem()
                        return
                else:
                    self.pisz(tekst, typ)
        except queue.Empty:
            pass
        self.root.after(100, self.pompa)

    def start(self, cel, *args):
        threading.Thread(target=cel, args=args, daemon=True).start()

    # --- reakcja monitora zależna od ustawień ---
    def obsluz_alarm_monitor(self, sciezka, zr):
        akcja = self.ust["akcja"]
        nazwa = os.path.basename(sciezka)
        if akcja == "kwarantanna":
            try:
                do_kwarantanny(sciezka)
                self.pisz(t("log_auto_kwar", sciezka=sciezka), "ok")
                self.powiadom(t("tray_zagr_kwar", nazwa=nazwa))
            except OSError as e:
                self.pisz(t("log_blad_przeniesienia", e=e), "zagrozenie")
                self.okno_alarmu(sciezka, zr)
        elif akcja == "ostrzegaj":
            self.pisz(t("log_ostrzegaj", sciezka=sciezka), "info")
            self.powiadom(t("tray_zagr_zostaw", nazwa=nazwa))
        else:
            self.okno_alarmu(sciezka, zr)

    # --- okno alarmu: usuń / kwarantanna / zostaw ---
    def okno_alarmu(self, sciezka, zrodlo):
        k = self.kol
        okno = tk.Toplevel(self.root)
        okno.title(t("alarm_tytul"))
        okno.configure(bg=k["tlo"])
        okno.geometry("680x270")
        okno.attributes("-topmost", True)
        okno.resizable(False, False)
        ustaw_ikone(okno)
        okno.deiconify()
        okno.lift()
        okno.focus_force()

        tk.Label(okno, text=t("alarm_naglowek"), font=(SANS, 16, "bold"),
                 bg=k["tlo"], fg=k["zagrozenie"]).pack(pady=(20, 8))
        tk.Label(okno, text=os.path.basename(sciezka), font=(SANS, 12, "bold"),
                 bg=k["tlo"], fg=k["tekst"]).pack()
        tk.Label(okno, text=t("alarm_zrodlo", zr=zrodlo), font=(SANS, 10),
                 bg=k["tlo"], fg=k["tekst2"]).pack()
        tk.Label(okno, text=sciezka, font=(SANS, 9), bg=k["tlo"],
                 fg=k["tekst2"], wraplength=640).pack(pady=(4, 0))
        tk.Label(okno, text=t("alarm_nieotwieraj"), font=(SANS, 10),
                 bg=k["tlo"], fg=k["tekst"]).pack(pady=(8, 12))

        rzad = tk.Frame(okno, bg=k["tlo"])
        rzad.pack()

        def usun():
            try:
                os.remove(sciezka)
                self.pisz(t("log_usunieto", sciezka=sciezka), "ok")
            except FileNotFoundError:
                self.pisz(t("log_brak_pliku", sciezka=sciezka), "info")
            except OSError as e:
                self.pisz(t("log_blad_usuniecia", e=e), "zagrozenie")
            okno.destroy()

        def kwarantanna():
            try:
                do_kwarantanny(sciezka)
                self.pisz(t("log_do_kwar", sciezka=sciezka), "ok")
            except FileNotFoundError:
                self.pisz(t("log_brak_pliku", sciezka=sciezka), "info")
            except OSError as e:
                self.pisz(t("log_blad_przeniesienia", e=e), "zagrozenie")
            okno.destroy()

        def zostaw():
            self.pisz(t("log_zostawiony", sciezka=sciezka), "info")
            okno.destroy()

        def przycisk(tekst, cmd, kolor, ciemny, pogrubiony=False):
            tk.Button(rzad, text=tekst, command=cmd,
                      font=(SANS, 12, "bold" if pogrubiony else "normal"),
                      bg=kolor, fg="white", activebackground=ciemny,
                      activeforeground="white", bd=0, padx=20,
                      pady=10).pack(side="left", padx=6)

        przycisk(t("btn_usun_plik"), usun, CZERWONY, "#9E1F1F", True)
        przycisk(t("btn_kwar"), kwarantanna, POMARANCZ, CIEMNY_POM)
        przycisk(t("btn_zostaw"), zostaw, "#9E9E9E", "#7E7E7E")
        okno.protocol("WM_DELETE_WINDOW", zostaw)

    # --- okno kwarantanny: przywróć / usuń na stałe ---
    def okno_kwarantanny(self):
        k = self.kol
        okno = tk.Toplevel(self.root)
        okno.title(t("kw_tytul"))
        okno.configure(bg=k["tlo"])
        okno.geometry("800x420")
        ustaw_ikone(okno)
        okno.lift()

        tk.Label(okno, text=t("kw_naglowek"), font=(SANS, 15, "bold"),
                 bg=k["tlo"], fg=k["tekst"]).pack(anchor="w", padx=20, pady=(15, 5))
        tk.Label(okno, text=t("kw_podpowiedz"),
                 font=(SANS, 10), bg=k["tlo"], fg=k["tekst2"]).pack(anchor="w", padx=20)

        ramka = tk.Frame(okno, bg=k["tlo"])
        ramka.pack(fill="both", expand=True, padx=20, pady=10)
        pasek = tk.Scrollbar(ramka)
        pasek.pack(side="right", fill="y")
        lista = tk.Listbox(ramka, font=(SANS, 11), bd=0, activestyle="none",
                           bg=k["pole"], fg=k["pole_tekst"],
                           selectbackground=POMARANCZ, selectforeground="white",
                           yscrollcommand=pasek.set)
        lista.pack(side="left", fill="both", expand=True)
        pasek.config(command=lista.yview)

        wpisy = []

        def odswiez():
            wpisy[:] = wczytaj_indeks()
            lista.delete(0, "end")
            for _, oryg in wpisy:
                lista.insert("end", f"{os.path.basename(oryg)}     "
                                    f"{t('kw_z', folder=os.path.dirname(oryg))}")
            if not wpisy:
                lista.insert("end", t("kw_pusta"))

        def wybrany():
            zaznaczone = lista.curselection()
            if not zaznaczone or not wpisy:
                messagebox.showinfo("Kangooblocker", t("kw_zaznacz"), parent=okno)
                return None
            return wpisy[zaznaczone[0]]

        def usun_z_indeksu(nazwa):
            zapisz_indeks([w for w in wpisy if w[0] != nazwa])

        def przywroc():
            wpis = wybrany()
            if wpis is None:
                return
            nazwa, oryg = wpis
            if not messagebox.askyesno(
                    "Kangooblocker",
                    t("kw_potwierdz_przywroc", nazwa=os.path.basename(oryg)),
                    icon="warning", parent=okno):
                return
            cel = oryg
            if os.path.exists(cel):
                baza, rozszerzenie = os.path.splitext(oryg)
                licznik = 1
                cel = f"{baza} (restored){rozszerzenie}"
                while os.path.exists(cel):
                    licznik += 1
                    cel = f"{baza} (restored {licznik}){rozszerzenie}"
            try:
                os.makedirs(os.path.dirname(cel), exist_ok=True)
                self.pomijaj.add(norm(cel))  # monitor nie podniesie alarmu drugi raz
                shutil.move(os.path.join(KWAR, nazwa), cel)
                usun_z_indeksu(nazwa)
                self.pisz(t("kw_przywrocono", cel=cel), "info")
            except OSError as e:
                self.pomijaj.discard(norm(cel))
                self.pisz(t("kw_blad_przywracania", e=e), "zagrozenie")
            odswiez()

        def usun_na_stale():
            wpis = wybrany()
            if wpis is None:
                return
            nazwa, oryg = wpis
            if not messagebox.askyesno(
                    "Kangooblocker",
                    t("kw_potwierdz_usun", nazwa=os.path.basename(oryg)),
                    icon="warning", parent=okno):
                return
            try:
                os.remove(os.path.join(KWAR, nazwa))
                usun_z_indeksu(nazwa)
                self.pisz(t("kw_usunieto", nazwa=os.path.basename(oryg)), "ok")
            except OSError as e:
                self.pisz(t("log_blad_usuniecia", e=e), "zagrozenie")
            odswiez()

        rzad = tk.Frame(okno, bg=k["tlo"])
        rzad.pack(pady=(0, 15))

        def przycisk(tekst, cmd, kolor, ciemny):
            tk.Button(rzad, text=tekst, command=cmd, font=(SANS, 11),
                      bg=kolor, fg="white", activebackground=ciemny,
                      activeforeground="white", bd=0, padx=18,
                      pady=8).pack(side="left", padx=6)

        przycisk(t("btn_przywroc"), przywroc, POMARANCZ, CIEMNY_POM)
        przycisk(t("btn_usun_stale"), usun_na_stale, CZERWONY, "#9E1F1F")
        przycisk(t("btn_zamknij"), okno.destroy, "#9E9E9E", "#7E7E7E")
        odswiez()

    # --- okno ustawień ---
    def okno_ustawien(self):
        if self.okno_ust is not None and self.okno_ust.winfo_exists():
            self.okno_ust.deiconify()
            self.okno_ust.lift()
            return
        k = self.kol
        okno = tk.Toplevel(self.root)
        self.okno_ust = okno
        okno.title(t("ust_tytul"))
        okno.configure(bg=k["tlo"])
        okno.geometry("760x740")
        ustaw_ikone(okno)
        okno.lift()

        foldery = list(self.ust["foldery"])
        wyjatki = list(self.ust["wyjatki"])
        akcja = tk.StringVar(value=self.ust["akcja"])
        jezyk = tk.StringVar(value=self.ust["jezyk"])
        monitor_start = tk.BooleanVar(value=self.ust["monitor_start"])
        autostart = tk.BooleanVar(value=autostart_wlaczony())

        def naglowek(tekst, opis=None):
            tk.Label(okno, text=tekst, font=(SANS, 12, "bold"), bg=k["tlo"],
                     fg=k["tekst"]).pack(anchor="w", padx=20, pady=(12, 0))
            if opis:
                tk.Label(okno, text=opis, font=(SANS, 9), bg=k["tlo"],
                         fg=k["tekst2"], wraplength=700, justify="left").pack(
                    anchor="w", padx=20)

        def lista_z_przyciskami(przyciski):
            ramka = tk.Frame(okno, bg=k["tlo"])
            ramka.pack(fill="x", padx=20, pady=(4, 0))
            lb = tk.Listbox(ramka, height=3, font=(SANS, 10), bd=0,
                            activestyle="none", bg=k["pole"], fg=k["pole_tekst"],
                            selectbackground=POMARANCZ, selectforeground="white",
                            exportselection=False)
            lb.pack(side="left", fill="x", expand=True)
            kolumna = tk.Frame(ramka, bg=k["tlo"])
            kolumna.pack(side="left", padx=(10, 0))
            for tekst, cmd in przyciski:
                tk.Button(kolumna, text=tekst, command=cmd, font=(SANS, 9),
                          bg=POMARANCZ, fg="white", activebackground=CIEMNY_POM,
                          activeforeground="white", bd=0, padx=10, pady=4).pack(
                    fill="x", pady=2)
            return lb

        def odswiez(lb, dane):
            lb.delete(0, "end")
            for d in dane:
                lb.insert("end", d)

        def opcja(tekst, zmienna, wartosc, rodzic=None, **pack):
            tk.Radiobutton(rodzic or okno, text=tekst,
                           variable=zmienna, value=wartosc, font=(SANS, 10),
                           bg=k["tlo"], fg=k["tekst"], activebackground=k["tlo"],
                           activeforeground=k["tekst"], selectcolor=k["pole"]).pack(**pack)

        # język
        naglowek(t("ust_jezyk"))
        rzad_jezyk = tk.Frame(okno, bg=k["tlo"])
        rzad_jezyk.pack(anchor="w", padx=30)
        for kod, nazwa in JEZYKI:
            opcja(nazwa, jezyk, kod, rodzic=rzad_jezyk, side="left", padx=(0, 18))

        # foldery pod ochroną
        def dodaj_folder():
            sc = filedialog.askdirectory(parent=okno)
            if sc:
                sc = os.path.normpath(sc)
                if sc not in foldery:
                    foldery.append(sc)
                odswiez(lb_foldery, foldery)

        def usun_folder():
            zaznaczone = lb_foldery.curselection()
            if zaznaczone:
                del foldery[zaznaczone[0]]
                odswiez(lb_foldery, foldery)

        naglowek(t("ust_foldery"), t("ust_foldery_opis"))
        lb_foldery = lista_z_przyciskami([(t("btn_dodaj_folder"), dodaj_folder),
                                          (t("btn_usun_zazn"), usun_folder)])
        odswiez(lb_foldery, foldery)

        # akcja przy zagrożeniu
        naglowek(t("ust_akcja"))
        for klucz, wartosc in (("akcja_pytaj", "pytaj"),
                               ("akcja_kwar", "kwarantanna"),
                               ("akcja_ostrzegaj", "ostrzegaj")):
            opcja(t(klucz), akcja, wartosc, anchor="w", padx=30)

        # start programu
        naglowek(t("ust_uruchamianie"))
        tk.Checkbutton(okno, text=t("ust_monitor_start"),
                       variable=monitor_start, font=(SANS, 10), bg=k["tlo"],
                       fg=k["tekst"], activebackground=k["tlo"],
                       activeforeground=k["tekst"], selectcolor=k["pole"]).pack(
            anchor="w", padx=30)
        cb_auto = tk.Checkbutton(
            okno, text=t("ust_autostart"),
            variable=autostart, font=(SANS, 10), bg=k["tlo"], fg=k["tekst"],
            activebackground=k["tlo"], activeforeground=k["tekst"], selectcolor=k["pole"])
        cb_auto.pack(anchor="w", padx=30)
        if not AUTOSTART_OBSLUGA:
            cb_auto.config(state="disabled")

        # wyjątki
        def dodaj_wyjatek_plik():
            sc = filedialog.askopenfilename(parent=okno)
            if sc:
                sc = os.path.normpath(sc)
                if sc not in wyjatki:
                    wyjatki.append(sc)
                odswiez(lb_wyjatki, wyjatki)

        def dodaj_wyjatek_folder():
            sc = filedialog.askdirectory(parent=okno)
            if sc:
                sc = os.path.normpath(sc)
                if sc not in wyjatki:
                    wyjatki.append(sc)
                odswiez(lb_wyjatki, wyjatki)

        def usun_wyjatek():
            zaznaczone = lb_wyjatki.curselection()
            if zaznaczone:
                del wyjatki[zaznaczone[0]]
                odswiez(lb_wyjatki, wyjatki)

        naglowek(t("ust_wyjatki"), t("ust_wyjatki_opis"))
        lb_wyjatki = lista_z_przyciskami([(t("btn_dodaj_plik"), dodaj_wyjatek_plik),
                                          (t("btn_dodaj_folder"), dodaj_wyjatek_folder),
                                          (t("btn_usun_zazn"), usun_wyjatek)])
        odswiez(lb_wyjatki, wyjatki)

        # zapis
        def zapisz():
            if not foldery:
                messagebox.showinfo("Kangooblocker", t("ust_min_folder"), parent=okno)
                return
            stare_foldery = list(self.ust["foldery"])
            stary_jezyk = self.ust["jezyk"]
            self.ust["foldery"] = list(foldery)
            self.ust["wyjatki"] = list(wyjatki)
            self.ust["akcja"] = akcja.get()
            self.ust["monitor_start"] = monitor_start.get()
            self.ust["jezyk"] = jezyk.get()
            ustaw_jezyk(self.ust["jezyk"])
            if not zapisz_ustawienia(self.ust):
                self.pisz(t("log_ust_blad"), "zagrozenie")
            if AUTOSTART_OBSLUGA and autostart.get() != autostart_wlaczony():
                try:
                    ustaw_autostart(autostart.get())
                    self.pisz(t("log_autostart_on") if autostart.get()
                              else t("log_autostart_off"), "info")
                except OSError as e:
                    self.pisz(t("log_autostart_blad", e=e), "zagrozenie")
            if self.obserwator is not None and stare_foldery != foldery:
                self.restartuj_monitor()
            okno.destroy()
            if self.ust["jezyk"] != stary_jezyk:
                self.przebuduj_ui()
            self.pisz(t("log_ust_zapisane"), "ok")

        rzad = tk.Frame(okno, bg=k["tlo"])
        rzad.pack(pady=16)
        tk.Button(rzad, text=t("btn_zapisz"), command=zapisz, font=(SANS, 11, "bold"),
                  bg=POMARANCZ, fg="white", activebackground=CIEMNY_POM,
                  activeforeground="white", bd=0, padx=26, pady=8).pack(side="left", padx=6)
        tk.Button(rzad, text=t("btn_anuluj"), command=okno.destroy, font=(SANS, 11),
                  bg="#9E9E9E", fg="white", activebackground="#7E7E7E",
                  activeforeground="white", bd=0, padx=26, pady=8).pack(side="left", padx=6)

    # --- monitor ---
    def uruchom_monitor(self):
        istniejace = [f for f in self.ust["foldery"] if os.path.isdir(f)]
        if not istniejace:
            self.pisz(t("log_brak_folderow"), "info")
            return False
        straznik = Straznik(self.q, self.pomijaj,
                            lambda p: czy_wyjatek(p, self.ust["wyjatki"]))
        obserwator = Observer()
        for f in istniejace:
            obserwator.schedule(straznik, f, recursive=False)
        obserwator.start()
        self.obserwator = obserwator
        self.przycisk_monitor.config(text=t("btn_monitor_wyl"))
        self.pisz(t("log_monitor_on", foldery=", ".join(istniejace)), "info")
        return True

    def przelacz_monitor(self):
        if self.obserwator is None:
            self.uruchom_monitor()
        else:
            self.zatrzymaj_monitor()
            self.przycisk_monitor.config(text=t("btn_monitor_wl"))
            self.pisz(t("log_monitor_off"), "info")
        self.odswiez_info()
        if self.tray is not None:
            try:
                self.tray.update_menu()
            except Exception:
                pass

    def restartuj_monitor(self):
        self.zatrzymaj_monitor()
        self.przycisk_monitor.config(text=t("btn_monitor_wl"))
        self.uruchom_monitor()
        self.odswiez_info()
        if self.tray is not None:
            try:
                self.tray.update_menu()
            except Exception:
                pass

    def zatrzymaj_monitor(self):
        if self.obserwator is not None:
            self.obserwator.stop()
            self.obserwator.join(timeout=3)
            self.obserwator = None

    # --- skanowanie pliku ---
    def skanuj_plik(self):
        sciezka = filedialog.askopenfilename()
        if sciezka:
            self.start(self.praca_plik, sciezka)

    def praca_plik(self, sciezka):
        self.q.put(("status", t("status_skanuje")))
        try:
            h = sha256_pliku(sciezka)
            db = sqlite3.connect(DB)
            zr = sprawdz(db, h)
            db.close()
        except (OSError, sqlite3.Error) as e:
            self.q.put(("info", t("log_blad", e=e)))
            self.q.put(("status", t("gotowy")))
            return
        nazwa = os.path.basename(sciezka)
        if zr:
            self.q.put(("zagrozenie", t("log_zagr", nazwa=nazwa, zr=zr)))
            self.q.put(("alarm", (sciezka, zr)))
        else:
            self.q.put(("ok", t("log_plik_ok", nazwa=nazwa)))
        self.q.put(("status", t("gotowy")))

    # --- skanowanie folderu ---
    def skanuj_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.start(self.praca_folder, folder, list(self.ust["wyjatki"]))

    def praca_folder(self, folder, wyjatki):
        ile, znalezione = 0, 0
        try:
            db = sqlite3.connect(DB)
            for katalog, podkatalogi, pliki in os.walk(folder):
                podkatalogi[:] = [d for d in podkatalogi
                                  if not czy_wyjatek(os.path.join(katalog, d), wyjatki)]
                for nazwa in pliki:
                    sciezka = os.path.join(katalog, nazwa)
                    if czy_wyjatek(sciezka, wyjatki):
                        continue
                    try:
                        zr = sprawdz(db, sha256_pliku(sciezka))
                    except OSError:
                        continue
                    ile += 1
                    if zr:
                        znalezione += 1
                        self.q.put(("zagrozenie",
                                    t("log_zagr", nazwa=sciezka, zr=zr)))
                        self.q.put(("alarm", (sciezka, zr)))
                    if ile % 25 == 0:
                        self.q.put(("status", t("status_sprawdzono", ile=ile)))
            db.close()
        except sqlite3.Error as e:
            self.q.put(("info", t("log_blad_bazy", e=e)))
        if znalezione == 0:
            self.q.put(("ok", t("log_folder_ok", ile=ile)))
        else:
            self.q.put(("info", t("log_folder_zagr", ile=ile, n=znalezione)))
        self.q.put(("status", t("gotowy")))

    # --- import bazy ---
    def importuj(self):
        sciezka = filedialog.askopenfilename(
            title=t("imp_tytul"),
            filetypes=[(t("imp_typ"), "*.zip *.txt *.csv"), (t("imp_wszystkie"), "*.*")])
        if sciezka:
            self.start(self.praca_import, sciezka)

    def praca_import(self, sciezka):
        self.q.put(("status", t("status_import")))
        try:
            with open(sciezka, "rb") as f:
                dane = f.read()
            if dane[:2] == b"PK":
                z = zipfile.ZipFile(io.BytesIO(dane))
                dane = z.read(z.namelist()[0])
            tekst = dane.decode("utf-8", errors="ignore").lower()
            hashe = [(h, "MalwareBazaar")
                     for h in set(re.findall(r"\b[a-f0-9]{64}\b", tekst))]
            db = sqlite3.connect(DB)
            db.executemany("INSERT OR IGNORE INTO hashe VALUES (?, ?)", hashe)
            db.commit()
            db.close()
            self.q.put(("ok", t("log_import_ok", n=len(hashe))))
            self.q.put(("baza", ""))
        except (OSError, zipfile.BadZipFile, sqlite3.Error) as e:
            self.q.put(("info", t("log_import_blad", e=e)))
        self.q.put(("status", t("gotowy")))


if __name__ == "__main__":
    blokada = jedna_instancja()
    if blokada is None:
        sys.exit()  # program już działa (sprawdź zasobnik przy zegarze)
    app = App()
    tryb_tray = "--tray" in sys.argv and app.tray is not None
    if tryb_tray:
        app.root.withdraw()  # start w tle (autostart)
    if tryb_tray or app.ust["monitor_start"]:
        app.przelacz_monitor()
    app.root.mainloop()
