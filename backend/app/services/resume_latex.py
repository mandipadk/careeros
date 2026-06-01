"""Render a structured résumé into the polished LaTeX template and compile to PDF.

Uses `tectonic` (self-contained, fetches packages on first run) when available,
else pdflatex/xelatex. Falls back to reportlab upstream when no engine exists.
The structured résumé is also rendered to Markdown for on-screen display and the
reportlab fallback, so the two stay in sync.
"""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "resume.tex"

_ESCAPES = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
    "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
_BOLD = re.compile(r"\*\*(.+?)\*\*")


def engine():
    for e in ("tectonic", "xelatex", "pdflatex"):
        if shutil.which(e):
            return e
    return None


def available() -> bool:
    return engine() is not None and TEMPLATE.exists()


def _esc(text) -> str:
    if text is None:
        return ""
    out = []
    for ch in str(text):
        out.append(_ESCAPES.get(ch, ch))
    return "".join(out)


def _rich(text) -> str:
    """Escape, then turn **bold** markers into \\textbf{}."""
    return _BOLD.sub(r"\\textbf{\1}", _esc(text))


def _esc_url(url) -> str:
    return (url or "").replace("%", r"\%").replace("#", r"\#")


# ── Header ──────────────────────────────────────────────────────────────
def _header(profile, location=""):
    name = _esc((getattr(profile, "name", "") or "Résumé").upper())
    bits = []
    gh = getattr(profile, "github", "") or ""
    li = getattr(profile, "linkedin", "") or ""
    email = getattr(profile, "email", "") or ""
    site = getattr(profile, "portfolio", "") or ""
    if gh:
        bits.append(rf"\href{{https://github.com/{_esc_url(gh)}}}{{\faGithub \hspace{{0.4mm}} {_esc(gh)}}}")
    if li:
        bits.append(rf"\href{{https://www.linkedin.com/in/{_esc_url(li)}/}}{{\faLinkedinSquare \hspace{{0.4mm}} {_esc(li)}}}")
    if email:
        bits.append(rf"\href{{mailto:{_esc_url(email)}}}{{\faEnvelope \hspace{{0.4mm}} {_esc(email)}}}")
    if site:
        bits.append(rf"\href{{https://{_esc_url(site)}}}{{\faGlobe \hspace{{0.4mm}} {_esc(site)}}}")
    contact = " \\quad\\textbar\\quad ".join(bits)
    return (
        "\\begin{center}\n"
        f"    \\LARGE{{\\textbf{{{name}}}}}\n"
        "\\end{center}\n"
        "\\vspace{-5.0mm}\n"
        "\\begin{center}\n"
        f"    \\small{{{contact}}}\n"
        "\\end{center}\n"
        "\\vspace{1mm}\n"
    )


def _education(edu):
    if not edu:
        return ""
    rows = []
    for i, e in enumerate(edu):
        deg = _esc(e.get("degree", ""))
        rows.append(
            f"\\resumeEdu\n{{{_esc(e.get('school',''))}}}\n"
            f"{{\\textit{{{deg}}}}}\n{{{_esc(e.get('dates',''))}}}\n{{\\textit{{{_esc(e.get('location',''))}}}}}"
        )
        if i == 0 and len(edu) > 1:
            rows.append("\\vspace{3.0mm}")
    return ("\\section{Education}\n\\resumeSubHeadingListStart\n"
            + "\n".join(rows) + "\n\\resumeSubHeadingListEnd\n")


def _skills(skills):
    if not skills:
        return ""
    lines = []
    for s in skills:
        label = _esc(s.get("label", ""))
        items = _esc(s.get("items", "")) if isinstance(s.get("items"), str) else _esc(", ".join(s.get("items", [])))
        lines.append(f"\\hspace{{-2.1mm}}{{\\textbf{{{label}:}} {items}}} \\\\")
    return ("\\section{Technical Skills}\n\\vspace{0.2mm}\n"
            "\\small{\\begin{tabular*}{\\textwidth}[t]{p{1\\textwidth}}\n"
            + "\n".join(lines) + "\n\\end{tabular*}}\n")


def _bullets(bullets):
    if not bullets:
        return ""
    out = ["\\resumeItemListStart"]
    for b in bullets:
        out.append(f"\\item[$\\bullet$] {_rich(b)}")
        out.append("\\vspace{0.4mm}")
    out.append("\\resumeItemListEnd")
    return "\n".join(out)


def _experience(exps):
    if not exps:
        return ""
    blocks = ["\\section{Experience}", "\\resumeSubHeadingListStart", "\\vspace{1mm}"]
    for i, e in enumerate(exps):
        org = _esc(e.get("org", ""))
        org_url = e.get("org_url", "")
        org_tex = f"\\textit{{\\href{{{_esc_url(org_url)}}}{{{org}}}}}" if org_url else f"\\textit{{{org}}}"
        blocks.append(
            f"\\resumeExp\n{{{_esc(e.get('title',''))}}}\n{{{org_tex}}}\n"
            f"{{{_esc(e.get('dates',''))}}}\n{{\\textit{{{_esc(e.get('location',''))}}}}}"
        )
        blocks.append(_bullets(e.get("bullets", [])))
        if i < len(exps) - 1:
            blocks.append("\\vspace{3mm}")
    blocks.append("\\resumeSubHeadingListEnd")
    return "\n".join(blocks) + "\n"


def _projects(projs):
    if not projs:
        return ""
    blocks = ["\\section{Projects}", "\\resumeSubHeadingListStart", "\\vspace{1mm}"]
    for i, p in enumerate(projs):
        name = _esc(p.get("name", ""))
        url = p.get("url", "")
        name_tex = f"\\href{{{_esc_url(url)}}}{{{name}}}" if url else name
        role = _esc(p.get("role", "")) or "Personal Project"
        blocks.append(
            f"\\resumeProject\n{{{name_tex}}}\n{{\\textit{{{role}}}}}\n{{}}\n{{}}"
        )
        blocks.append(_bullets(p.get("bullets", [])))
        if i < len(projs) - 1:
            blocks.append("\\vspace{3mm}")
    blocks.append("\\resumeSubHeadingListEnd")
    return "\n".join(blocks) + "\n"


def render_tex(structured: dict, profile) -> str:
    content = "\n\\vspace{1mm}\n".join(filter(None, [
        _header(profile, structured.get("location", "")),
        _education(structured.get("education", [])),
        _skills(structured.get("skills", [])),
        _experience(structured.get("experiences", [])),
        _projects(structured.get("projects", [])),
    ]))
    template = TEMPLATE.read_text(encoding="utf-8")
    return template.replace("%%CONTENT%%", content)


def compile_pdf(tex: str) -> bytes:
    eng = engine()
    if not eng:
        raise RuntimeError("No LaTeX engine available")
    with tempfile.TemporaryDirectory() as d:
        texpath = os.path.join(d, "resume.tex")
        Path(texpath).write_text(tex, encoding="utf-8")
        if eng == "tectonic":
            cmd = ["tectonic", texpath, "--outdir", d, "--chatter", "minimal"]
        else:
            cmd = [eng, "-interaction=nonstopmode", "-halt-on-error", "-output-directory", d, texpath]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, cwd=d)
        except subprocess.TimeoutExpired:
            raise RuntimeError("LaTeX compile timed out")
        pdfpath = os.path.join(d, "resume.pdf")
        if not os.path.exists(pdfpath):
            tail = (proc.stderr or proc.stdout or "")[-1000:]
            raise RuntimeError(f"LaTeX compile failed: {tail}")
        return Path(pdfpath).read_bytes()


def render_pdf(structured: dict, profile) -> bytes:
    return compile_pdf(render_tex(structured, profile))


# ── Markdown rendering (display + reportlab fallback) ───────────────────
def structured_to_markdown(structured: dict, profile) -> str:
    def plain(b):
        return b  # bullets keep their **bold** markers; the markdown view shows them
    lines = []
    name = getattr(profile, "name", "") or "Résumé"
    contact = " · ".join(filter(None, [
        getattr(profile, "email", ""),
        f"github.com/{profile.github}" if getattr(profile, "github", "") else "",
        f"linkedin.com/in/{profile.linkedin}" if getattr(profile, "linkedin", "") else "",
        getattr(profile, "portfolio", ""),
    ]))
    lines.append(f"# {name}")
    if contact:
        lines.append(contact)
    edu = structured.get("education", [])
    if edu:
        lines.append("\n## Education")
        for e in edu:
            head = e.get("school", "")
            if e.get("location"):
                head += f" — {e['location']}"
            lines.append(f"### {head}")
            d = e.get("degree", "")
            if e.get("dates"):
                d = f"{d}. {e['dates']}" if d else e["dates"]
            if d:
                lines.append(d)
    skills = structured.get("skills", [])
    if skills:
        lines.append("\n## Technical Skills")
        for s in skills:
            items = s.get("items", "") if isinstance(s.get("items"), str) else ", ".join(s.get("items", []))
            lines.append(f"- {s.get('label','')}: {items}")
    exps = structured.get("experiences", [])
    if exps:
        lines.append("\n## Experience")
        for e in exps:
            meta = " · ".join(filter(None, [e.get("title", ""), e.get("org", ""), e.get("dates", ""), e.get("location", "")]))
            lines.append(f"### {meta}")
            for b in e.get("bullets", []):
                lines.append(f"- {plain(b)}")
    projs = structured.get("projects", [])
    if projs:
        lines.append("\n## Projects")
        for p in projs:
            meta = " · ".join(filter(None, [p.get("name", ""), p.get("role", ""), p.get("url", "")]))
            lines.append(f"### {meta}")
            for b in p.get("bullets", []):
                lines.append(f"- {plain(b)}")
    md = "\n".join(lines)
    # markdown is for display; strip the latex-only **bold** markers softly
    return md
