"""
Server-rendered report card PDFs (guide-driven addition). Server-side,
not browser print-to-PDF: identical output across every phone/browser,
and the same endpoint can later power "admin bulk-generates report cards
for a whole class." WeasyPrint renders plain HTML/CSS -- same mental
model as the frontend, no separate PDF-layout DSL. Needs native libs
(Cairo/Pango/GDK-Pixbuf) at the OS level; see ../../Dockerfile.
"""
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

from .branding import readable_text_on_light_surface

_env = Environment(loader=FileSystemLoader(str(Path(__file__).resolve().parents[1] / "templates")))


def render_report_card_pdf(context: dict) -> bytes:
    template = _env.get_template("report_card.html")
    school = context.get("school")
    if school is not None:
        primary = getattr(school, "primary_color", "#2563eb")
        context = {**context, "brand_text_color": readable_text_on_light_surface(primary)}
    html = template.render(**context)
    return HTML(string=html).write_pdf()
