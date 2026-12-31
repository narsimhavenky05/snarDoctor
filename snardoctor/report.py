"""Safe report formats with no environment values or executable paths."""
from dataclasses import asdict
import html
import json

from .model import Result


def render(results: list[Result], format_: str) -> str:
    if format_ == "json":
        return json.dumps({"schema": 1, "results": [asdict(r) for r in results]}, indent=2)
    if format_ == "html":
        counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "SKIP": 0}
        for r in results:
            status_text = str(r.status).upper()
            if status_text in counts:
                counts[status_text] += 1
        rows = "".join(
            f'<tr class="status-{html.escape(str(r.status).lower(), quote=True)}">'
            f'<td class="status">{html.escape(str(r.status).upper(), quote=True)}</td>'
            f"<td>{html.escape(str(r.id), quote=True)}</td>"
            f"<td>{html.escape(str(r.message), quote=True)}</td>"
            f"<td>{html.escape(str(r.remedy), quote=True)}</td>"
            "</tr>"
            for r in results
        )
        style = (
            "body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;margin:2rem;color:#1f2933;background:#fff;line-height:1.5}"
            "main{max-width:72rem;margin:0 auto}"
            "h1{margin-bottom:0.5rem}"
            "#report-summary{margin:0 0 1.25rem;padding:0.75rem 1rem;background:#f5f7fa;border:1px solid #d9e2ec;border-radius:4px}"
            "table{width:100%;border-collapse:collapse;text-align:left}"
            "caption{caption-side:top;text-align:left;font-weight:600;margin-bottom:0.5rem}"
            "th,td{padding:0.6rem 0.75rem;border:1px solid #d9e2ec;vertical-align:top}"
            "thead th{background:#f0f4f8}"
            ".status{font-weight:700;white-space:nowrap}"
            ".status-pass .status{color:#166534}"
            ".status-warn .status{color:#9a3412}"
            ".status-fail .status{color:#991b1b}"
            ".status-skip .status{color:#475569}"
        )
        summary = (
            f'<p id="report-summary" role="status">'
            f"Total: {len(results)} | Passed: {counts['PASS']} | Warnings: {counts['WARN']} | Failed: {counts['FAIL']} | Skipped: {counts['SKIP']}"
            "</p>"
        )
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>snarDoctor report</title><style>{style}</style></head>"
            f"<body><main><h1>snarDoctor report</h1>{summary}"
            '<table aria-describedby="report-summary">'
            "<caption>Diagnostic check results</caption>"
            '<thead><tr><th scope="col">Status</th><th scope="col">Check</th>'
            '<th scope="col">Message</th><th scope="col">Remedy</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></main></body></html>"
        )
    if format_ == "markdown":
        def escape(value):
            return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "&#124;").replace("\n", " ").replace("\r", " ")
        return "# snarDoctor report\n\n| Status | Check | Message | Remedy |\n|---|---|---|---|\n" + "\n".join(
            "| " + " | ".join(escape(v) for v in (r.status, r.id, r.message, r.remedy)) + " |" for r in results)
    return "\n".join(f"[{r.status:4}] {r.id}: {r.message}" + (f" — {r.remedy}" if r.remedy else "") for r in results)
