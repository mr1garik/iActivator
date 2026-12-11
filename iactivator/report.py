"""PDF report about one iPhone: identity, battery, locks and the fault check, with date and time."""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from . import __version__
from .core import ACTIVATION_RU, app_data_dir
from .i18n import t, set_lang

INK = (46, 48, 53)
MUTED = (134, 134, 139)
LINE = (229, 229, 234)
SOFT = (246, 246, 243)
STATUS = {"ok": ((31, 157, 85), "Норма"), "warn": ((199, 119, 0), "Внимание"),
          "bad": ((224, 38, 47), "Неисправность"), "info": ((134, 134, 139), "Инфо")}
# Activation-step states (from the live checklist) -> colour + word for the report.
STEP_STATUS = {"ok": ((31, 157, 85), "Готово"), "warn": ((199, 119, 0), "С замечанием"),
               "error": ((224, 38, 47), "Ошибка"), "skipped": ((134, 134, 139), "Пропущено"),
               "pending": ((134, 134, 139), "—"), "run": ((134, 134, 139), "—")}

# Regular / bold fonts with Cyrillic, per platform.
FONTS = [
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]


def reports_dir() -> Path:
    d = app_data_dir() / "Отчёты"
    d.mkdir(exist_ok=True)
    return d


class _Pdf(FPDF):
    def __init__(self, stamp: str):
        super().__init__(format="A4")
        self.stamp = stamp
        for regular, bold in FONTS:
            if Path(regular).exists() and Path(bold).exists():
                self.add_font("ui", "", regular)
                self.add_font("ui", "B", bold)
                break
        else:
            raise RuntimeError("Не найден шрифт с кириллицей для PDF")
        self.set_margins(18, 16, 18)
        self.set_auto_page_break(True, 18)

    def footer(self):
        self.set_y(-13)
        self.set_font("ui", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 5, t("Создано в iActivator {ver} · {stamp}", ver=__version__, stamp=self.stamp), align="L")
        self.cell(0, 5, t("стр. {n}", n=self.page_no()), align="R")


def _logo(pdf: FPDF, x: float, y: float, size: float) -> None:
    """The app logo (assets/logo.svg) drawn with vectors; 84 units = `size` mm."""
    k = size / 84
    pdf.set_fill_color(*SOFT)
    pdf.set_draw_color(226, 226, 220)
    pdf.set_line_width(0.2)
    pdf.rect(x, y, size, size, style="DF", round_corners=True, corner_radius=20 * k)
    pdf.set_fill_color(*INK)
    pdf.rect(x + 27 * k, y + 10 * k, 30 * k, 50 * k, style="F", round_corners=True, corner_radius=8 * k)
    pdf.set_fill_color(*SOFT)
    pdf.rect(x + 31 * k, y + 15 * k, 22 * k, 38 * k, style="F", round_corners=True, corner_radius=4 * k)
    pdf.set_fill_color(*INK)
    pdf.polygon([(x + a * k, y + b * k) for a, b in ((38, 30), (42, 24), (42, 32), (46, 32), (42, 40), (42, 34))], style="F")
    pdf.set_draw_color(154, 163, 173)
    pdf.set_line_width(4 * k)
    pdf.line(x + 42 * k, y + 61 * k, x + 42 * k, y + 73 * k)


def _section(pdf: FPDF, title: str) -> None:
    pdf.ln(4)
    pdf.set_font("ui", "B", 11)
    pdf.set_text_color(*INK)
    pdf.cell(0, 7, title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*LINE)
    pdf.set_line_width(0.3)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(1.5)


def _pairs(pdf: FPDF, rows: list) -> None:
    """Two columns of label/value pairs."""
    col = (pdf.w - pdf.l_margin - pdf.r_margin) / 2
    for i in range(0, len(rows), 2):
        y = pdf.get_y()
        for j, (k, v) in enumerate(rows[i:i + 2]):
            pdf.set_xy(pdf.l_margin + j * col, y)
            pdf.set_font("ui", "", 8.5)
            pdf.set_text_color(*MUTED)
            pdf.cell(col, 4.5, k, new_x="LEFT", new_y="NEXT")
            text = str(v if v not in (None, "") else "—")
            size = 10.5
            pdf.set_font("ui", "B", size)
            while size > 7 and pdf.get_string_width(text) > col - 4:  # keep a gap before the next column
                size -= 0.5
                pdf.set_font("ui", "B", size)
            pdf.set_text_color(*INK)
            pdf.cell(col, 5.5, text)
        pdf.set_xy(pdf.l_margin, y + 12)


def _checks(pdf: FPDF, results: list) -> None:
    width = pdf.w - pdf.l_margin - pdf.r_margin
    for r in results:
        color, word = STATUS.get(r["status"], STATUS["info"])
        if pdf.get_y() > pdf.h - 30:
            pdf.add_page()
        y = pdf.get_y() + 1.5
        pdf.set_fill_color(*color)
        pdf.ellipse(pdf.l_margin, y + 1, 2.6, 2.6, style="F")
        pdf.set_xy(pdf.l_margin + 5, y)
        pdf.set_font("ui", "B", 10)
        pdf.set_text_color(*INK)
        pdf.cell(width - 35, 4.8, t(r["name"]))
        pdf.set_font("ui", "", 8.5)
        pdf.set_text_color(*color)
        pdf.cell(30, 4.8, t(word), align="R", new_x="LMARGIN", new_y="NEXT")
        if r.get("detail"):
            pdf.set_x(pdf.l_margin + 5)
            pdf.set_font("ui", "", 9)
            pdf.set_text_color(*MUTED)
            pdf.multi_cell(width - 5, 4.4, t(r["detail"]), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.2)


def _steps(pdf: FPDF, steps: list) -> None:
    """Per-step result of the last activation run (activate, language, skip, Wi-Fi)."""
    width = pdf.w - pdf.l_margin - pdf.r_margin
    for s in steps:
        color, word = STEP_STATUS.get(s.get("status"), STEP_STATUS["pending"])
        if pdf.get_y() > pdf.h - 30:
            pdf.add_page()
        y = pdf.get_y() + 1.5
        pdf.set_fill_color(*color)
        pdf.ellipse(pdf.l_margin, y + 1, 2.6, 2.6, style="F")
        pdf.set_xy(pdf.l_margin + 5, y)
        pdf.set_font("ui", "B", 10)
        pdf.set_text_color(*INK)
        pdf.cell(width - 40, 4.8, t(s.get("name", "")))
        pdf.set_font("ui", "", 8.5)
        pdf.set_text_color(*color)
        pdf.cell(35, 4.8, t(word), align="R", new_x="LMARGIN", new_y="NEXT")
        if s.get("detail"):
            pdf.set_x(pdf.l_margin + 5)
            pdf.set_font("ui", "", 9)
            pdf.set_text_color(*MUTED)
            pdf.multi_cell(width - 5, 4.4, t(s["detail"]), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.2)


def _capacity(text):
    """A storage size in the report's language, even if it was read while another language was on."""
    if not text:
        return text
    m = re.fullmatch(r"\s*(\d+)\s*(ГБ|ТБ|GB|TB)\s*", str(text))
    return t("{n} ТБ" if m.group(2) in ("ТБ", "TB") else "{n} ГБ", n=m.group(1)) if m else text


def build_pdf(info: dict, results: list, steps: list | None = None, lang: str = "ru") -> Path:
    set_lang(lang)
    now = datetime.now()
    stamp = now.strftime("%d.%m.%Y, %H:%M")
    pdf = _Pdf(stamp)
    pdf.add_page()

    # Header: logo, title, date and time
    _logo(pdf, pdf.l_margin, 14, 14)
    pdf.set_xy(pdf.l_margin + 18, 14.5)
    pdf.set_font("ui", "B", 15)
    pdf.set_text_color(*INK)
    pdf.cell(90, 7, t("Отчёт о проверке iPhone"), new_x="LEFT", new_y="NEXT")
    pdf.set_font("ui", "", 9)
    pdf.set_text_color(*MUTED)
    pdf.cell(90, 5, "iActivator")
    pdf.set_xy(pdf.w - pdf.r_margin - 60, 14.5)
    pdf.set_font("ui", "", 8.5)
    pdf.cell(60, 5, t("Дата и время проверки"), align="R", new_x="LEFT", new_y="NEXT")
    pdf.set_font("ui", "B", 11)
    pdf.set_text_color(*INK)
    pdf.cell(60, 6, stamp, align="R")
    pdf.set_y(34)

    # Device
    model = t(info.get("model_name") or "") or info.get("model") or "iPhone"
    title = model + (f", {_capacity(info['capacity'])}" if info.get("capacity") else "")
    pdf.set_font("ui", "B", 20)
    pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")

    bad = sum(r["status"] == "bad" for r in results)
    warn = sum(r["status"] == "warn" for r in results)
    color = (224, 38, 47) if bad else (199, 119, 0) if warn else (31, 157, 85)
    verdict_label = t("Не годен") if bad else t("Годен с замечаниями") if warn else t("Годен")
    detail = t("Найдены неисправности: {n}", n=bad) if bad else \
             t("Есть замечания: {n}", n=warn) if warn else t("Неисправностей не найдено")
    pdf.set_font("ui", "B", 15)
    pdf.set_text_color(*color)
    pdf.cell(0, 8, verdict_label, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("ui", "B", 10)
    pdf.set_text_color(*color)
    pdf.cell(0, 5, detail, new_x="LMARGIN", new_y="NEXT")

    _section(pdf, t("Устройство"))
    rows = [(t("Серийный номер"), info.get("serial")), (t("IMEI"), info.get("imei"))]
    if info.get("imei2"):
        rows.append((t("IMEI 2"), info["imei2"]))
    rows += [(t("Модель"), f"{model} ({info.get('model')})"),
             (t("iOS"), f"{info.get('ios')} ({info.get('build')})" if info.get("ios") else None),
             (t("Память"), _capacity(info.get("capacity"))),
             (t("Активация"), t(str(ACTIVATION_RU.get(info.get("activation"), info.get("activation") or "—"))).capitalize()),
             (t("Модем"), info.get("baseband"))]
    if info.get("note"):
        rows.append((t("Заметка"), info["note"]))
    _pairs(pdf, rows)

    b = info.get("battery") or {}
    if b:
        _section(pdf, t("Батарея"))
        brows = []
        if b.get("health") is not None:
            brows.append((t("Ёмкость (здоровье)"), f"{min(b['health'], 100)}%"
                          + (f" ({t('новая батарея')})" if b["health"] > 100 else "")))
        if b.get("full_mah"):
            brows.append((t("Текущая / заводская"), f"{b['full_mah']} / {b.get('design_mah')} {t('мАч')}"))
        if b.get("cycles") is not None:
            brows.append((t("Циклы зарядки"), b["cycles"]))
        if b.get("level") is not None:
            brows.append((t("Заряд сейчас"), f"{b['level']}%"))
        _pairs(pdf, brows)

    if steps:
        _section(pdf, t("Ход активации (последний запуск)"))
        _steps(pdf, steps)

    _section(pdf, t("Проверка"))
    _checks(pdf, results)

    safe = "".join(c for c in f"{title}_{info.get('serial') or ''}" if c.isalnum() or c in " _-,").strip()
    path = reports_dir() / f"{safe}_{now.strftime('%Y-%m-%d_%H-%M')}.pdf"
    pdf.output(str(path))
    return path


def _qr(pdf: FPDF, x: float, y: float, size: float, text: str) -> bool:
    """A QR code so a buyer can scan the serial / IMEI and verify them. Best-effort:
    if the QR library is missing it is simply skipped."""
    try:
        import io
        import segno
        buf = io.BytesIO()
        segno.make(text, error="m").save(buf, kind="png", scale=8, border=0)
        buf.seek(0)
        pdf.image(buf, x=x, y=y, w=size, h=size)
        return True
    except Exception:
        return False


# Light background tints for the verdict band, by status.
VERDICT_SOFT = {"bad": (250, 232, 232), "warn": (251, 243, 224), "ok": (233, 246, 238)}


def _find(results: list | None, name: str) -> dict | None:
    for r in results or []:
        if r.get("name") == name:
            return r
    return None


def _badge(pdf: FPDF, x: float, y: float, w: float, label: str, value: str, color: tuple) -> None:
    """A rounded status chip: small grey label on top, big coloured value below."""
    pdf.set_fill_color(*SOFT)
    pdf.set_draw_color(*LINE)
    pdf.set_line_width(0.3)
    pdf.rect(x, y, w, 16, style="DF", round_corners=True, corner_radius=2.5)
    pdf.set_xy(x + 4, y + 2.5)
    pdf.set_font("ui", "", 8)
    pdf.set_text_color(*MUTED)
    pdf.cell(w - 8, 4, label)
    pdf.set_xy(x + 4, y + 7)
    size = 12
    pdf.set_font("ui", "B", size)
    while size > 8 and pdf.get_string_width(value) > w - 8:
        size -= 0.5
        pdf.set_font("ui", "B", size)
    pdf.set_text_color(*color)
    pdf.cell(w - 8, 6.5, value)


def build_passport(info: dict, results: list | None = None, lang: str = "ru") -> Path:
    """A one-page device passport for resale: identity, battery and the two facts a buyer
    checks first — is it activated, and is Activation Lock (Find My) clear. It reports what
    the phone shows; it never changes or bypasses Activation Lock."""
    set_lang(lang)
    now = datetime.now()
    stamp = now.strftime("%d.%m.%Y, %H:%M")
    pdf = _Pdf(stamp)
    pdf.add_page()

    _logo(pdf, pdf.l_margin, 13, 14)
    pdf.set_xy(pdf.l_margin + 18, 13.5)
    pdf.set_font("ui", "B", 15)
    pdf.set_text_color(*INK)
    pdf.cell(100, 7, t("Паспорт устройства"), new_x="LEFT", new_y="NEXT")
    pdf.set_xy(pdf.l_margin + 18, pdf.get_y())
    pdf.set_font("ui", "", 9)
    pdf.set_text_color(*MUTED)
    pdf.cell(100, 5, f"iActivator · {stamp}")

    # QR of the serial / IMEI in the top-right corner, so a buyer can scan and verify them.
    qr_lines = []
    if info.get("serial"):
        qr_lines.append(f"SN: {info['serial']}")
    if info.get("imei"):
        qr_lines.append(f"IMEI: {info['imei']}")
    if info.get("imei2"):
        qr_lines.append(f"IMEI2: {info['imei2']}")
    qr_lines.append("iActivator")
    qr_size = 19
    qr_x = pdf.w - pdf.r_margin - qr_size
    if _qr(pdf, qr_x, 12, qr_size, "\n".join(qr_lines)):
        pdf.set_xy(qr_x - 3, 12 + qr_size + 0.5)
        pdf.set_font("ui", "", 7)
        pdf.set_text_color(*MUTED)
        pdf.cell(qr_size + 6, 3, t("Сверьте номера"), align="C")
    pdf.set_y(34)

    model = t(info.get("model_name") or "") or info.get("model") or "iPhone"
    title = model + (f", {_capacity(info['capacity'])}" if info.get("capacity") else "")
    pdf.set_font("ui", "B", 20)
    pdf.cell(0, 11, title, new_x="LMARGIN", new_y="NEXT")

    width = pdf.w - pdf.l_margin - pdf.r_margin

    # Big verdict band — the first thing a buyer sees.
    if results:
        bad = sum(r["status"] == "bad" for r in results)
        warn = sum(r["status"] == "warn" for r in results)
        key = "bad" if bad else "warn" if warn else "ok"
        color = {"bad": (224, 38, 47), "warn": (199, 119, 0), "ok": (31, 157, 85)}[key]
        verdict = t("Не годен") if bad else t("Годен с замечаниями") if warn else t("Годен")
        detail = t("Найдены неисправности: {n}", n=bad) if bad else \
            t("Есть замечания: {n}", n=warn) if warn else t("Неисправностей не найдено")
        y = pdf.get_y() + 1
        pdf.set_fill_color(*VERDICT_SOFT[key])
        pdf.rect(pdf.l_margin, y, width, 16, style="F", round_corners=True, corner_radius=2.5)
        pdf.set_fill_color(*color)
        pdf.rect(pdf.l_margin, y, 2.2, 16, style="F")  # accent bar
        pdf.set_xy(pdf.l_margin + 7, y + 3)
        pdf.set_font("ui", "B", 15)
        pdf.set_text_color(*color)
        pdf.cell(width - 10, 6, verdict)
        pdf.set_xy(pdf.l_margin + 7, y + 9.5)
        pdf.set_font("ui", "", 9)
        pdf.set_text_color(*color)
        pdf.cell(width - 10, 4.5, detail)
        pdf.set_y(y + 20)

    # Two headline badges: activation state, and Activation Lock (what a buyer checks first).
    activated = info.get("activation") == "Activated"
    act_word = t(str(ACTIVATION_RU.get(info.get("activation"), info.get("activation") or "—"))).capitalize()
    act_color = (31, 157, 85) if activated else (199, 119, 0)

    lock = _find(results, "Локатор (блокировка активации)")
    if lock and lock.get("status") == "ok":
        lock_word, lock_color = t("Нет блокировки"), (31, 157, 85)
    elif lock and lock.get("status") == "bad":
        lock_word, lock_color = t("Включена"), (224, 38, 47)
    else:
        lock_word, lock_color = t("Не определена"), MUTED

    gap = 6
    w = (width - gap) / 2
    y = pdf.get_y() + 1
    _badge(pdf, pdf.l_margin, y, w, t("Активация"), act_word, act_color)
    _badge(pdf, pdf.l_margin + w + gap, y, w, t("Блокировка активации (Локатор)"), lock_word, lock_color)
    pdf.set_y(y + 20)

    _section(pdf, t("Идентификация"))
    rows = [(t("Серийный номер"), info.get("serial")), (t("IMEI"), info.get("imei"))]
    if info.get("imei2"):
        rows.append((t("IMEI 2"), info["imei2"]))
    rows += [(t("Модель"), f"{model} ({info.get('model')})"),
             (t("iOS"), f"{info.get('ios')} ({info.get('build')})" if info.get("ios") else None),
             (t("Память"), _capacity(info.get("capacity"))),
             (t("Модем"), info.get("baseband"))]
    _pairs(pdf, rows)

    b = info.get("battery") or {}
    if b:
        _section(pdf, t("Батарея"))
        brows = []
        if b.get("health") is not None:
            brows.append((t("Ёмкость (здоровье)"), f"{min(b['health'], 100)}%"
                          + (f" ({t('новая батарея')})" if b["health"] > 100 else "")))
        if b.get("full_mah"):
            brows.append((t("Текущая / заводская"), f"{b['full_mah']} / {b.get('design_mah')} {t('мАч')}"))
        if b.get("cycles") is not None:
            brows.append((t("Циклы зарядки"), b["cycles"]))
        _pairs(pdf, brows)

    # A framed placeholder for a photo of the device, so the passport reads like a listing.
    if pdf.get_y() < pdf.h - 70:
        _section(pdf, t("Фото устройства"))
        y = pdf.get_y()
        box_h = min(42, pdf.h - 26 - y)
        pdf.set_draw_color(*MUTED)
        pdf.set_line_width(0.3)
        pdf.set_dash_pattern(dash=1.2, gap=1.2)
        pdf.rect(pdf.l_margin, y, width, box_h, style="D", round_corners=True, corner_radius=2.5)
        pdf.set_dash_pattern()
        pdf.set_xy(pdf.l_margin, y + box_h / 2 - 2)
        pdf.set_font("ui", "", 9)
        pdf.set_text_color(*MUTED)
        pdf.cell(width, 4, t("Место для фото устройства"), align="C")
        pdf.set_y(y + box_h + 2)

    if info.get("note"):
        _section(pdf, t("Заметка"))
        pdf.set_font("ui", "", 9.5)
        pdf.set_text_color(*INK)
        pdf.multi_cell(0, 5, info["note"], new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)
    pdf.set_font("ui", "", 8)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(0, 4, t("Паспорт носит информационный характер и отражает данные, которые устройство "
                           "сообщает по USB. iActivator не обходит блокировку активации."),
                   new_x="LMARGIN", new_y="NEXT")

    safe = "".join(c for c in f"{title}_{info.get('serial') or ''}" if c.isalnum() or c in " _-,").strip()
    path = reports_dir() / f"{t('Паспорт')}_{safe}_{now.strftime('%Y-%m-%d_%H-%M')}.pdf"
    pdf.output(str(path))
    return path


def open_file(path: Path) -> None:
    import subprocess
    if sys.platform == "win32":
        import os
        os.startfile(str(path))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])
