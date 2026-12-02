"""The settings window: a person picks the trip and types the passenger details here.

book_hsr.py opens it when the script runs as an .exe, or with --setup.
"""
import re
import tkinter as tk
from tkinter import messagebox, ttk

from book_hsr import MAX_TICKETS, STATIONS, TIMES

WEEKDAYS = ["週一", "週二", "週三", "週四", "週五", "週六", "週日"]  # index is date.weekday()

PAPER, INK, MUTED, CLAY, SAND, CARD = "#F5F0E6", "#26231E", "#6B655A", "#C96442", "#EBE3D3", "#FBF8F1"
FONT = "Microsoft JhengHei UI"
TEXT, LABEL, SMALL = (FONT, 14), (FONT, 13), (FONT, 11)  # large, for people who do not like small print


def day_text(day):
    return "%s（%s）" % (day.strftime("%m/%d"), WEEKDAYS[day.weekday()])


def passenger_problem(passenger):
    """What is wrong with the passenger details, as a sentence for the person, or None.

    Empty fields are fine: the person types them in the Chrome window instead.
    """
    if passenger["id_number"] and not re.fullmatch(r"[A-Z][0-9A-Z]\d{8}", passenger["id_number"]):
        return "身分證字號要是 1 個英文字母加 9 個數字，例如 A123456789。"
    if passenger["phone"] and not re.fullmatch(r"09\d{8}", passenger["phone"]):
        return "手機號碼要是 09 開頭的 10 個數字。"
    if passenger["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", passenger["email"]):
        return "Email 看起來不完整，請檢查有沒有 @ 和後面的網域。"
    return None


def ask_settings(settings, passenger, days, ride_day):
    """Show the window. Returns {"settings", "passenger", "ride_day"}, or None when the person cancels.

    settings: the values to start with, in the shape book_hsr.current_settings() returns.
    passenger: {"id_number", "phone", "email"} saved earlier; empty strings when nothing was saved.
    days: the dates that can be booked today. ride_day: the date to show first.
    """
    answer = {}
    window = tk.Tk()
    window.title("高鐵訂票小幫手")
    window.configure(bg=PAPER)
    window.resizable(False, False)
    ttk.Style(window).configure("TCombobox", padding=5)
    window.option_add("*TCombobox*Listbox.font", TEXT)

    # A coloured band on top, then two cards.
    band = tk.Frame(window, bg=CLAY)
    band.pack(fill="x")
    tk.Label(band, text="高鐵訂票小幫手", bg=CLAY, fg=PAPER, font=(FONT, 22, "bold")).pack(
        anchor="w", padx=28, pady=(12, 0))
    tk.Label(band, text="填好按「開始」，會打開高鐵訂票網頁，並給你一張小抄照著做。", bg=CLAY, fg=PAPER, font=SMALL).pack(
        anchor="w", padx=28, pady=(0, 10))

    def card(title, note):
        heading = tk.Frame(window, bg=PAPER)
        heading.pack(anchor="w", padx=28, pady=(12, 4))
        tk.Label(heading, text=title, bg=PAPER, fg=INK, font=(FONT, 15, "bold")).pack(side="left")
        tk.Label(heading, text=note, bg=PAPER, fg=MUTED, font=SMALL).pack(side="left", padx=(12, 0), pady=(4, 0))
        frame = tk.Frame(window, bg=CARD, highlightbackground=SAND, highlightthickness=2)
        frame.pack(fill="x", padx=28)
        return frame

    def label(frame, text, row, column):
        tk.Label(frame, text=text, bg=CARD, fg=INK, font=LABEL).grid(
            row=row, column=column, sticky="e", padx=(18, 8), pady=6)

    def choice(frame, values, current, row, column, width=11):
        box = ttk.Combobox(frame, values=values, state="readonly", width=width, font=TEXT)
        box.set(current)
        box.grid(row=row, column=column, sticky="w", pady=6, padx=(0, 18 if column == 3 else 0))
        return box

    def entry(frame, value, row, column, width, span=1):
        box = tk.Entry(frame, font=TEXT, width=width, relief="solid", bd=1)
        box.insert(0, value)
        box.grid(row=row, column=column, columnspan=span, sticky="w", pady=6, padx=(0, 18), ipady=3)
        return box

    trip = card("1　要搭哪一班", "只能訂今天起 28 天內的車")
    label(trip, "出發站", 0, 0)
    start_box = choice(trip, STATIONS, settings["start_station"], 0, 1)
    label(trip, "抵達站", 0, 2)
    end_box = choice(trip, STATIONS, settings["end_station"], 0, 3)
    label(trip, "日期", 1, 0)
    day_texts = [day_text(day) for day in days]
    day_box = choice(trip, day_texts, day_text(ride_day) if ride_day in days else day_texts[0], 1, 1)
    label(trip, "最早出發", 1, 2)
    time_box = choice(trip, TIMES, settings["departure_time"], 1, 3)
    label(trip, "全票張數", 2, 0)
    tickets_box = choice(trip, [str(count) for count in range(1, MAX_TICKETS + 1)], str(settings["tickets"]), 2, 1)

    person = card("2　訂票人資料", "只存在這台電腦，可以留空")
    label(person, "身分證字號", 0, 0)
    id_box = entry(person, passenger["id_number"], 0, 1, 13)
    label(person, "手機號碼", 0, 2)
    phone_box = entry(person, passenger["phone"], 0, 3, 13)
    label(person, "Email", 1, 0)
    email_box = entry(person, passenger["email"], 1, 1, 34, span=3)

    tk.Label(window, bg=SAND, fg=INK, font=SMALL, justify="left", anchor="w", padx=14, pady=8,
             text="按「開始」後，瀏覽器會打開高鐵訂票網頁，旁邊出現一張小抄。\n"
                  "有填訂票人資料的話，小抄上會有「複製」按鈕，不用再打一次。").pack(fill="x", padx=28, pady=(12, 0))

    def start():
        typed = {"id_number": id_box.get().strip().upper(), "phone": phone_box.get().strip(),
                 "email": email_box.get().strip()}
        if start_box.get() == end_box.get():
            messagebox.showwarning("車站不對", "出發站和抵達站不能一樣。", parent=window)
            return
        problem = passenger_problem(typed)
        if problem:
            messagebox.showwarning("資料看起來不對", problem, parent=window)
            return
        chosen_day = days[day_box.current()]
        answer["settings"] = {"start_station": start_box.get(), "end_station": end_box.get(),
                              "ride_weekday": chosen_day.weekday(), "departure_time": time_box.get(),
                              "tickets": int(tickets_box.get())}
        answer["passenger"] = typed
        answer["ride_day"] = chosen_day
        window.destroy()

    buttons = tk.Frame(window, bg=PAPER)
    buttons.pack(anchor="e", padx=28, pady=(12, 16))
    tk.Button(buttons, text="取消", command=window.destroy, font=TEXT, bg=SAND, fg=INK, relief="flat",
              activebackground=SAND, padx=22, pady=6, cursor="hand2").pack(side="left", padx=(0, 12))
    tk.Button(buttons, text="開始", command=start, font=(FONT, 14, "bold"), bg=CLAY, fg=PAPER, relief="flat",
              activebackground=INK, activeforeground=PAPER, padx=34, pady=6, cursor="hand2").pack(side="left")
    window.bind("<Return>", lambda event: start())
    window.bind("<Escape>", lambda event: window.destroy())

    # Open in the middle of the screen, in front of the other windows.
    window.update_idletasks()
    window.geometry("+%d+%d" % ((window.winfo_screenwidth() - window.winfo_width()) // 2,
                                max(20, (window.winfo_screenheight() - window.winfo_height()) // 4)))
    window.lift()
    window.attributes("-topmost", True)
    window.after(300, lambda: window.attributes("-topmost", False))
    window.mainloop()
    return answer or None


def show_cheat_sheet(settings, passenger, ride_day):
    """A small window that stays on top of the browser: what to choose, and copy buttons."""
    window = tk.Tk()
    window.title("高鐵訂票小抄")
    window.configure(bg=PAPER)
    window.resizable(False, False)

    band = tk.Frame(window, bg=CLAY)
    band.pack(fill="x")
    tk.Label(band, text="訂票小抄", bg=CLAY, fg=PAPER, font=(FONT, 17, "bold")).pack(side="left", padx=(22, 12), pady=8)
    tk.Label(band, text="照順序在高鐵網頁上做", bg=CLAY, fg=PAPER, font=SMALL).pack(side="left", pady=(6, 0))

    def step(number, title, with_card=True):
        tk.Label(window, text="%s　%s" % (number, title), bg=PAPER, fg=INK, font=(FONT, 13, "bold")).pack(
            anchor="w", padx=22, pady=(7, 2))
        if not with_card:
            return None
        frame = tk.Frame(window, bg=CARD, highlightbackground=SAND, highlightthickness=2)
        frame.pack(fill="x", padx=22)
        return frame

    def line(frame, name, value, row, copy=False):
        tk.Label(frame, text=name, bg=CARD, fg=MUTED, font=LABEL).grid(row=row, column=0, sticky="e", padx=(14, 8), pady=2)
        tk.Label(frame, text=value, bg=CARD, fg=INK, font=(FONT, 15, "bold")).grid(
            row=row, column=1, sticky="w", padx=(0, 14), pady=2)
        if copy:
            button = tk.Button(frame, text="複製", font=LABEL, bg=SAND, fg=INK, relief="flat", activebackground=CLAY,
                               activeforeground=PAPER, padx=14, pady=0, cursor="hand2")

            def copy_value():
                window.clipboard_clear()
                window.clipboard_append(value)
                window.update()  # keeps the text on the clipboard
                button.configure(text="已複製", bg=CLAY, fg=PAPER)
                window.after(1500, lambda: button.configure(text="複製", bg=SAND, fg=INK))

            button.configure(command=copy_value)
            button.grid(row=row, column=2, padx=(0, 14), pady=3)

    choose = step("①", "在網頁上選這些")
    line(choose, "出發站", settings["start_station"], 0)
    line(choose, "抵達站", settings["end_station"], 1)
    line(choose, "去程日期", day_text(ride_day), 2)
    line(choose, "去程時間", settings["departure_time"], 3)
    line(choose, "全票", "%s 張" % settings["tickets"], 4)

    step("②", "照圖片輸入驗證碼，按「開始查詢」", with_card=False)
    step("③", "選 %s 之後要搭的車次，按「確認車次」" % settings["departure_time"], with_card=False)

    person = step("④", "填取票人資料")
    saved = [(name, passenger[key]) for key, name in (("id_number", "身分證字號"), ("phone", "手機號碼"), ("email", "Email"))
             if passenger[key]]
    for row, (name, value) in enumerate(saved):
        line(person, name, value, row, copy=True)
    tk.Label(person, bg=CARD, fg=INK, font=SMALL, justify="left",
             text="按「複製」，到網頁的欄位上按一下，再按 Ctrl + V 貼上。" if saved
             else "沒有存資料，請直接在網頁上輸入。").grid(row=len(saved), column=0, columnspan=3, sticky="w", padx=14, pady=4)

    step("⑤", "檢查車次和票價，勾同意，按「完成訂位」", with_card=False)
    tk.Button(window, text="訂好了，關閉小抄", command=window.destroy, font=TEXT, bg=CLAY, fg=PAPER, relief="flat",
              activebackground=INK, activeforeground=PAPER, padx=22, pady=5, cursor="hand2").pack(
        anchor="e", padx=22, pady=(10, 14))

    # Sit at the right edge of the screen, on top of the browser.
    window.update_idletasks()
    window.geometry("+%d+%d" % (window.winfo_screenwidth() - window.winfo_width() - 30, 20))
    window.attributes("-topmost", True)
    window.mainloop()
