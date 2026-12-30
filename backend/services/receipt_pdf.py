"""Small, self-contained A4 PDF receipts for bursar and subscriptions."""
from html import escape


def render_receipt_pdf(*, school_name: str, receipt_no: str, student_name: str,
                       class_name: str, amount_ugx: int, method: str,
                       reference: str, received_at: str, term: str, year: int,
                       balance_ugx: int, due_date: str = "") -> bytes:
    from weasyprint import HTML
    def money(value: int) -> str:
        return f"UGX {int(value):,}"
    html = f'''<!doctype html><html><head><meta charset="utf-8"><style>
      @page {{ size:A4; margin:22mm }} body {{ font:14px Arial,sans-serif;color:#172033 }}
      .brand {{ border-bottom:3px solid #1d4ed8;padding-bottom:16px;margin-bottom:24px }}
      h1 {{ margin:0 0 4px;font-size:22px }} .muted {{ color:#64748b }}
      .receipt {{ border:1px solid #cbd5e1;border-radius:10px;padding:22px }}
      table {{ width:100%;border-collapse:collapse;margin-top:16px }} td {{ padding:10px 4px;border-bottom:1px solid #e2e8f0 }}
      .amount {{ font-size:24px;font-weight:bold;text-align:right;color:#166534 }}
      .footer {{ margin-top:30px;color:#64748b;font-size:11px }}
    </style></head><body><div class="brand"><h1>{escape(school_name)}</h1><div class="muted">Official payment receipt</div></div>
      <div class="receipt"><div><strong>Receipt number:</strong> {escape(receipt_no)}</div>
      <table><tr><td>Student</td><td>{escape(student_name)}</td></tr><tr><td>Class</td><td>{escape(class_name)}</td></tr>
      <tr><td>Period</td><td>{escape(term)} {int(year)}</td></tr><tr><td>Received on</td><td>{escape(received_at)}</td></tr>
      <tr><td>Payment method</td><td>{escape(method)}</td></tr><tr><td>Transaction reference</td><td>{escape(reference or '—')}</td></tr>
      <tr><td><strong>Amount received</strong></td><td class="amount">{money(amount_ugx)}</td></tr>
      <tr><td>Balance after this payment</td><td><strong>{money(balance_ugx)}</strong></td></tr>
      </table></div><div class="footer">This receipt records a payment received by the school. It is not an online payment confirmation.</div></body></html>'''
    return HTML(string=html).write_pdf()
