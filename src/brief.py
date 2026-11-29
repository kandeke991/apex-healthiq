from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from .config import DOCS


NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
SECTIONS = {
    "🎯 Your Role", "The Scenario", "Dataset Overview", "How the Tables Relate",
    "Key Metrics", "🔍 Analysis Areas", "❓ Guiding Questions", "📋 Deliverables",
}
ANALYSIS_AREAS = {
    "The pandemic shock in acute care", "The elective backlog and who recovered",
    "Health spending", "The workforce under strain", "Long-running disease trends",
}


def brief_markdown(source: Path) -> str:
    """Render the brief's paragraphs in source order without rewriting them."""
    with ZipFile(source) as archive:
        document = ET.fromstring(archive.read("word/document.xml"))

    lines = []
    for paragraph in document.findall(".//w:body/w:p", NS):
        text = "".join(node.text or "" for node in paragraph.findall(".//w:t", NS)).strip()
        if not text:
            continue
        if not lines:
            lines.append(f"# {text}")
        elif text in SECTIONS:
            lines.extend(("", f"## {text}"))
        elif text in ANALYSIS_AREAS:
            lines.extend(("", f"### {text}"))
        elif paragraph.find("w:pPr/w:numPr", NS) is not None:
            if not lines[-1].startswith("- "):
                lines.append("")
            lines.append(f"- {text}")
        else:
            lines.extend(("", text))
    return "\n".join(lines) + "\n"


def convert_brief(docs: Path = DOCS) -> Path:
    target = docs / "challenge_brief.md"
    target.write_text(brief_markdown(docs / "CHALLENGE_BRIEF.docx"), encoding="utf-8")
    return target


if __name__ == "__main__":
    print(convert_brief())
