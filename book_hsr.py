"""Help a person book a Taiwan High Speed Rail ticket.

What the script does, in order:
1. Asks in a window where from, where to, which day, what time and how many tickets.
2. Opens the booking page in the person's own browser, the same as clicking a bookmark.
3. Shows a cheat sheet: what to choose on the page, and buttons that copy the ID
   number, phone and e-mail so they can be pasted instead of typed.

The person does everything on the page. The script does not control the browser.

With --auto the script drives a Chrome window and fills the pages in by itself. On
2026-12-02 the site did not answer queries sent from such a window, so this is no
longer the default. The script does not try to hide that the window is automated.
"""
import argparse
import configparser
import logging
import os
import re
import sys
import time
import webbrowser
from datetime import date, datetime, timedelta

from selenium import webdriver
from selenium.common.exceptions import (
    InvalidSessionIdException,
    NoSuchWindowException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

# ---- What to look for (the defaults; the window replaces them) ----------------
START_STATION = "南港"
END_STATION = "桃園"
RIDE_WEEKDAY = 5            # Monday is 0, so 5 is Saturday
DEPARTURE_TIME = "09:00"    # the earliest departure
TICKETS = 1                 # full-fare tickets

STATIONS = ["南港", "台北", "板橋", "桃園", "新竹", "苗栗", "台中", "彰化", "雲林", "嘉義", "台南", "左營"]
# The times the site offers. It runs no trains between 00:30 and 05:00.
TIMES = ["00:00", "00:30"] + ["%02d:%02d" % (hour, minute) for hour in range(5, 24) for minute in (0, 30)]
MAX_TICKETS = 10
BOOKING_DAYS_AHEAD = 28     # the site sells today and the 28 days after it

BOOKING_URL = "https://irs.thsrc.com.tw/IMINT/?locale=tw"

# ---- How patient to be -------------------------------------------------------
PAGE_WAIT_SECONDS = 15      # how long to wait for a field or button to show up
CODE_WAIT_SECONDS = 180     # how long to wait for a person to type the code and press 開始查詢
ANSWER_WAIT_SECONDS = 45    # how long the site gets to answer before the script gives up

# The folder that holds .env/, settings.ini and logs/. Packaged as an .exe (PyInstaller),
# __file__ points into a temporary folder, so use the folder of the .exe instead.
FROZEN = getattr(sys, "frozen", False)
APP_DIR = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(APP_DIR, "settings.ini")
# ID number, phone and e-mail. Git ignores this folder.
PASSENGER_FILE = os.path.join(APP_DIR, ".env", "passenger.ini")
LOG_FILE = os.path.join(APP_DIR, "logs", "book_hsr.log")

logger = logging.getLogger("book_hsr")
driver = None


def set_up_logging():
    """Log to the console and to logs/book_hsr.log."""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    handlers = [logging.FileHandler(LOG_FILE, encoding="utf-8")]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", handlers=handlers)


def hide_id_numbers(text):
    """Replace anything that looks like an ID or passport number before it is logged."""
    return re.sub(r"\b[A-Z]{1,2}\d{8,9}\b", "**********", text)


# ---- Settings -------------------------------------------------------------------

def current_settings():
    return {"start_station": START_STATION, "end_station": END_STATION, "ride_weekday": RIDE_WEEKDAY,
            "departure_time": DEPARTURE_TIME, "tickets": TICKETS}


def check_settings(settings):
    """Raise ValueError with the reason when the settings cannot be used."""
    for key in ("start_station", "end_station"):
        if settings[key] not in STATIONS:
            raise ValueError("%s must be one of the 12 stations, not %r" % (key, settings[key]))
    if settings["start_station"] == settings["end_station"]:
        raise ValueError("start_station and end_station are the same")
    if settings["departure_time"] not in TIMES:
        raise ValueError("departure_time must be one of the times the site offers, not %r"
                         % settings["departure_time"])
    if not 1 <= settings["tickets"] <= MAX_TICKETS:
        raise ValueError("tickets must be 1 to %s" % MAX_TICKETS)
    if not 0 <= settings["ride_weekday"] <= 6:
        raise ValueError("ride_weekday must be 0 (Monday) to 6 (Sunday)")


def apply_settings(settings):
    global START_STATION, END_STATION, RIDE_WEEKDAY, DEPARTURE_TIME, TICKETS
    check_settings(settings)
    START_STATION, END_STATION = settings["start_station"], settings["end_station"]
    RIDE_WEEKDAY, DEPARTURE_TIME, TICKETS = settings["ride_weekday"], settings["departure_time"], settings["tickets"]


def read_settings_file():
    """The settings saved in settings.ini, or None when there is no such file."""
    parser = configparser.ConfigParser(interpolation=None)
    if not parser.read(SETTINGS_FILE, encoding="utf-8-sig"):
        return None
    settings = current_settings()
    saved = parser["route"] if parser.has_section("route") else {}
    for key in settings:
        if key in saved:
            value = saved[key].strip()
            try:
                settings[key] = int(value) if key in ("tickets", "ride_weekday") else value
            except ValueError:
                raise ValueError("%s must be a number, not %r" % (key, value)) from None
    check_settings(settings)
    return settings


def write_settings_file(settings):
    with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
        file.write("# 由設定視窗寫入。刪掉這個檔案就回到預設值。\n"
                   "# ride_weekday: 0 是週一，5 是週六，6 是週日。\n"
                   "[route]\n")
        for key, value in settings.items():
            file.write("%s = %s\n" % (key, value))


def read_passenger():
    """The ID number, phone and e-mail saved on this computer. Missing ones are empty strings."""
    passenger = {"id_number": "", "phone": "", "email": ""}
    parser = configparser.ConfigParser(interpolation=None)
    if parser.read(PASSENGER_FILE, encoding="utf-8-sig") and parser.has_section("passenger"):
        for key in passenger:
            passenger[key] = parser["passenger"].get(key, "").strip()
    return passenger


def write_passenger(passenger):
    os.makedirs(os.path.dirname(PASSENGER_FILE), exist_ok=True)
    with open(PASSENGER_FILE, "w", encoding="utf-8") as file:
        file.write("# 只存在這台電腦，不會進 git。留空的欄位到時候自己在 Chrome 視窗輸入。\n[passenger]\n")
        for key in ("id_number", "phone", "email"):
            file.write("%s = %s\n" % (key, passenger.get(key, "")))


# ---- Dates ----------------------------------------------------------------------

def bookable_days(today):
    """Every day the site sells tickets for on the given day, earliest first."""
    return [today + timedelta(days=offset) for offset in range(BOOKING_DAYS_AHEAD + 1)]


def next_ride_day(today, weekday=None):
    """The nearest day of the wanted weekday, today included."""
    weekday = RIDE_WEEKDAY if weekday is None else weekday
    return today + timedelta(days=(weekday - today.weekday()) % 7)


# ---- Trains ---------------------------------------------------------------------

def pick_train(trains, wanted_time):
    """The first train leaving at or after the wanted time, or None.

    trains: dictionaries with "departure" as HH:MM, in the order the page lists them.
    Trains whose departure time could not be read are skipped.
    """
    for train in trains:
        if re.fullmatch(r"\d\d:\d\d", train.get("departure") or "") and train["departure"] >= wanted_time:
            return train
    return None


# ---- Small browser helpers ---------------------------------------------------

def browser_was_closed(error):
    if isinstance(error, (NoSuchWindowException, InvalidSessionIdException)):
        return True
    message = str(error)
    return any(sign in message for sign in ("target frame detached", "not connected to DevTools",
                                            "disconnected:", "chrome not reachable"))


def wait_for(locator, seconds=PAGE_WAIT_SECONDS):
    return WebDriverWait(driver, seconds).until(EC.presence_of_element_located(locator))


def choose(name, text):
    """Pick an option, by the text it shows, in the drop-down list with this name."""
    Select(wait_for((By.NAME, name))).select_by_visible_text(text)


def type_into(field_id, value, secret=False):
    field = wait_for((By.ID, field_id))
    field.clear()
    field.send_keys(value)
    logger.info("Entered %s: %s", field_id, "(hidden)" if secret else value)


def page_errors():
    """The error messages the site is showing, if any."""
    texts = [element.text.strip() for element in driver.find_elements(By.CSS_SELECTOR, ".feedbackPanelERROR, .error")
             if element.is_displayed()]
    return [hide_id_numbers(text) for text in dict.fromkeys(texts) if text]


# ---- The steps -----------------------------------------------------------------

def fill_query_form(ride_day):
    driver.get(BOOKING_URL)
    logger.info("Opened the booking page.")
    for button in driver.find_elements(By.ID, "cookieAccpetBtn"):  # the site spells it this way
        if button.is_displayed():
            button.click()
            logger.info("Closed the cookie notice.")

    choose("selectStartStation", START_STATION)
    choose("selectDestinationStation", END_STATION)
    logger.info("Stations: %s to %s", START_STATION, END_STATION)

    # The date box is a calendar widget; setting the date through it also updates what the page shows.
    wanted = ride_day.strftime("%Y/%m/%d")
    wait_for((By.ID, "toTimeInputField"))
    shown = driver.execute_script(
        "var field = document.getElementById('toTimeInputField');"
        "if (field._flatpickr) { field._flatpickr.setDate(arguments[0], true); }"
        "return field.value;", wanted)
    if shown != wanted:
        raise RuntimeError("The page did not take the date %s (it shows %s)." % (wanted, shown))
    logger.info("Date: %s", wanted)

    choose("toTimeTable", DEPARTURE_TIME)
    logger.info("Earliest departure: %s", DEPARTURE_TIME)
    choose("ticketPanel:rows:0:ticketAmount", str(TICKETS))
    logger.info("Full-fare tickets: %s", TICKETS)


def wait_for_train_list(seconds):
    """True once the page lists trains, False when the query was not sent in time."""
    code_box = wait_for((By.NAME, "homeCaptcha:securityCode"))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", code_box)
    code_box.click()
    logger.info(">>> In the Chrome window, type the verification code and press 開始查詢 "
                "(waiting up to %s s).", seconds)
    reported = set()
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if driver.find_elements(By.CSS_SELECTOR, "input[type='radio'][name*='TrainGroup']"):
                logger.info("The page lists trains.")
                return True
            messages = page_errors()
        except TimeoutException:
            raise RuntimeError(
                "The site did not answer within %s seconds after 開始查詢 was pressed. It does this to "
                "browser windows opened by a program. Run without --auto to book in your own browser."
                % ANSWER_WAIT_SECONDS) from None
        for message in messages:
            if message not in reported:
                reported.add(message)
                logger.warning("The page says: %s", message)
        time.sleep(1)
    return False


def read_trains():
    """The trains on the page, in order: number, departure, arrival and whether the page pre-selected it."""
    trains = []
    for radio in driver.find_elements(By.CSS_SELECTOR, "input[type='radio'][name*='TrainGroup']"):
        trains.append({"radio": radio,
                       "number": radio.get_attribute("QueryCode") or "?",
                       "departure": radio.get_attribute("QueryDeparture") or "",
                       "arrival": radio.get_attribute("QueryArrival") or "",
                       "selected": radio.is_selected()})
    return trains


def choose_train():
    trains = read_trains()
    for train in trains:
        logger.info("  %s -> %s  train %s", train["departure"] or "?", train["arrival"] or "?", train["number"])
    train = pick_train(trains, DEPARTURE_TIME)
    if train is None:
        # The times could not be read, or every train leaves earlier. Keep what the page chose.
        train = next((each for each in trains if each["selected"]), trains[0])
        logger.warning("Could not match a train to %s or later. Keeping the one the page selected: train %s.",
                       DEPARTURE_TIME, train["number"])
    else:
        driver.execute_script("arguments[0].click();", train["radio"])
        logger.info("Chose train %s (%s -> %s).", train["number"], train["departure"], train["arrival"])

    confirm = WebDriverWait(driver, PAGE_WAIT_SECONDS).until(EC.element_to_be_clickable(
        (By.CSS_SELECTOR, "input.btn-next[type='submit'], input[type='submit'][value='確認車次']")))
    driver.execute_script("arguments[0].click();", confirm)
    logger.info("Pressed 確認車次.")


def fill_passenger_form():
    passenger = read_passenger()
    wait_for((By.ID, "idNumber"))
    if passenger["id_number"]:
        type_into("idNumber", passenger["id_number"], secret=True)
    if passenger["phone"]:
        type_into("mobilePhone", passenger["phone"], secret=True)
    if passenger["email"]:
        type_into("email", passenger["email"], secret=True)
    missing = [name for key, name in (("id_number", "ID number"), ("phone", "phone"), ("email", "e-mail"))
               if not passenger[key]]
    if missing:
        logger.info("Not saved on this computer, type it in the Chrome window: %s.", ", ".join(missing))
    logger.info(">>> The form is filled and was NOT sent. In the Chrome window: check the train and the fare, "
                "choose the member option, tick the agreement, then press 完成訂位 yourself.")


def open_in_own_browser(ride_day, show_cheat_sheet):
    """Open the booking page in the default browser and tell the person what to choose there."""
    passenger = read_passenger()
    logger.info("On the page, choose: %s to %s, %s, %s or later, %s full-fare ticket(s).",
                START_STATION, END_STATION, ride_day.strftime("%Y/%m/%d"), DEPARTURE_TIME, TICKETS)
    if webbrowser.open(BOOKING_URL, new=2):
        logger.info("Opened the booking page in the default browser.")
    else:
        logger.error("Could not hand the page to a browser. Open it yourself: %s", BOOKING_URL)
    if show_cheat_sheet:
        from settings_window import show_cheat_sheet as cheat_sheet
        cheat_sheet(current_settings(), passenger, ride_day)
    return True


def run(ride_day, code_wait):
    """Drive a Chrome window (--auto). Returns True when the filled form was handed to the person."""
    fill_query_form(ride_day)
    if not wait_for_train_list(code_wait):
        logger.error("No train list within %s seconds. Check the Chrome window: the verification code may be "
                     "wrong, or there may be no seats.", code_wait)
        return False
    choose_train()
    fill_passenger_form()
    return True


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ride_date", nargs="?",
                        help="ride date as YYYY/MM/DD (default: the nearest day of the saved weekday)")
    parser.add_argument("--setup", action="store_true",
                        help="open the settings window first (the .exe always does)")
    parser.add_argument("--no-window", action="store_true",
                        help="(.exe only) do not open the settings window, use settings.ini as it is")
    parser.add_argument("--auto", action="store_true",
                        help="drive a Chrome window and fill the pages in (the site may not answer it)")
    parser.add_argument("--code-wait", type=int, default=CODE_WAIT_SECONDS, metavar="SECONDS",
                        help="how long to wait for the verification code (default: %(default)s)")
    return parser.parse_args()


def main():
    global driver
    set_up_logging()
    arguments = parse_arguments()
    # The .exe is for people who do not use a terminal, so it always asks in a window.
    use_window = arguments.setup or (FROZEN and not arguments.no_window)
    try:
        saved_settings = read_settings_file()
        if saved_settings:
            apply_settings(saved_settings)
    except ValueError as error:
        if not use_window:
            logger.error("Cannot use %s: %s. Fix the file or delete it.", SETTINGS_FILE, error)
            return 1
        logger.warning("Ignoring %s: %s.", SETTINGS_FILE, error)

    today = date.today()
    if arguments.ride_date:
        ride_day = datetime.strptime(arguments.ride_date, "%Y/%m/%d").date()
    else:
        ride_day = next_ride_day(today)
    if use_window:
        from settings_window import ask_settings
        answer = ask_settings(current_settings(), read_passenger(), bookable_days(today), ride_day)
        if answer is None:
            logger.info("The settings window was closed without starting. Nothing was done.")
            return 0
        apply_settings(answer["settings"])
        write_settings_file(answer["settings"])
        write_passenger(answer["passenger"])
        ride_day = answer["ride_day"]
    if ride_day not in bookable_days(today):
        logger.error("%s cannot be booked today. The site sells today and the next %s days.",
                     ride_day.strftime("%Y/%m/%d"), BOOKING_DAYS_AHEAD)
        return 1
    logger.info("Ride date: %s (%s). %s to %s, leaving %s or later, %s ticket(s).",
                ride_day.strftime("%Y/%m/%d"), ride_day.strftime("%A"), START_STATION, END_STATION,
                DEPARTURE_TIME, TICKETS)

    if not arguments.auto:
        return 0 if open_in_own_browser(ride_day, show_cheat_sheet=use_window) else 1

    # Selenium Manager (Selenium >= 4.6) finds Chrome and the matching driver by itself.
    chrome_options = Options()
    chrome_options.add_argument("--start-maximized")
    # Keep the browser open after the script ends, so the person can finish the booking in it.
    chrome_options.add_experimental_option("detach", True)
    driver = webdriver.Chrome(options=chrome_options)
    driver.set_page_load_timeout(ANSWER_WAIT_SECONDS)
    try:
        return 0 if run(ride_day, arguments.code_wait) else 1
    except (WebDriverException, RuntimeError) as error:
        if browser_was_closed(error):
            logger.error("The Chrome window was closed before the script finished. Nothing more was done.")
        else:
            logger.exception("Script stopped because of an error.")
        return 1


if __name__ == "__main__":
    exit_code = main()
    # Started by double-clicking the .exe, the console closes as soon as the script
    # ends. Keep it open when something went wrong, so the person can read what happened.
    if FROZEN and exit_code != 0 and sys.stdin and sys.stdin.isatty():
        print()
        input("Press Enter to close this window.")
    sys.exit(exit_code)
