"""CA7 (DFU protocol doc), CA8 (capture procedure): structure and no proprietary dumps."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def sections(path, headings):
    text = path.read_text()
    for h in headings:
        assert re.search(rf"^{re.escape(h)}\b", text, re.M), f"{path.name}: missing «{h}»"
    parts = re.split(r"^## ", text, flags=re.M)[1:]
    for p in parts:
        title, _, body = p.partition("\n")
        assert body.strip(), f"{path.name}: section «{title}» is empty"
    assert not re.search(r"[0-9a-fA-F\s]{400,}", text), f"{path.name}: looks like a binary/code dump"
    return text


def test_ca7_dfu_doc_sections():
    text = sections(ROOT / "docs" / "firmware-dfu.md",
                    ["## Transporte", "## Secuencia", "## Paquete FOTA", "## Integridad", "## Reinicio y commit",
                     "## Bootloader 0e8d:0003", "## Preguntas para la captura"])
    assert len(set(re.findall(r"0x[0-9a-fA-F]{4,}", text))) >= 5, "cite DLL addresses / RACE ids"
    assert "AirohaHidCoreLib.dll" in text and "6.163.1646.0" in text
    for fence in re.findall(r"^```[^\n]*\n(.*?)^```", text, re.M | re.S):
        assert fence.count("\n") <= 15, "code block longer than 15 lines: describe it, do not paste it"
    for word in ("public static", "byte[]", "void "):
        assert word not in text, f"«{word}»: looks like pasted decompiled code"


def test_ca8_capture_procedure():
    path = ROOT / "docs" / "firmware-capture.md"
    if not path.exists():
        pytest.xfail("docs/firmware-capture.md missing (task T2.1, fase B)")
    text = sections(path, ["## Requisitos", "## Captura del transmisor", "## Captura de los audífonos",
                           "## Qué anotar", "## Qué no subir"])
    for s in ("USBPcap", "10f5:224c", "10f5:224e", "0e8d:0003", "re/captures/"):
        assert s in text
