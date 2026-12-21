import zipfile

import pytest
from pypdf import PdfReader

from docvault import pdf_ops, pdf_text
from fixtures import make_simple


def texts(path):
    return [p.extract_text().strip() for p in PdfReader(str(path)).pages]


def test_parse_pages():
    assert pdf_ops.parse_pages("1-3, 5", 10) == [1, 2, 3, 5]
    assert pdf_ops.parse_pages("8-", 10) == [8, 9, 10]
    assert pdf_ops.parse_pages("-2", 10) == [1, 2]
    assert pdf_ops.parse_pages("3,3,1", 10) == [3, 1]
    for bad in ("", "0", "11", "4-2", "abc"):
        with pytest.raises(pdf_ops.PdfOpError):
            pdf_ops.parse_pages(bad, 10)


def test_merge_extract_delete_reorder_rotate(tmp_path):
    a = make_simple(tmp_path / "a.pdf", 3)
    b = make_simple(tmp_path / "b.pdf", 2)
    m = pdf_ops.merge([a, b], tmp_path / "m.pdf")
    assert len(texts(m)) == 5
    e = pdf_ops.extract(a, "3,1", tmp_path / "e.pdf")
    assert texts(e) == ["Page numero 3", "Page numero 1"]
    d = pdf_ops.delete(a, "2", tmp_path / "d.pdf")
    assert texts(d) == ["Page numero 1", "Page numero 3"]
    with pytest.raises(pdf_ops.PdfOpError):
        pdf_ops.delete(a, "1-3", tmp_path / "x.pdf")
    r = pdf_ops.reorder(a, [3, 2, 1], tmp_path / "r.pdf")
    assert texts(r) == ["Page numero 3", "Page numero 2", "Page numero 1"]
    with pytest.raises(pdf_ops.PdfOpError):
        pdf_ops.reorder(a, [1, 1, 2], tmp_path / "x.pdf")
    rot = pdf_ops.rotate(a, "2", 90, tmp_path / "rot.pdf")
    rots = [p.rotation for p in PdfReader(str(rot)).pages]
    assert rots == [0, 90, 0]


def test_split(tmp_path):
    a = make_simple(tmp_path / "a.pdf", 5)
    z = pdf_ops.split(a, tmp_path / "out", every=2, stem="a")
    with zipfile.ZipFile(z) as zf:
        assert len(zf.namelist()) == 3
    z2 = pdf_ops.split(a, tmp_path / "out2", ranges="1-2; 3-5", stem="a")
    with zipfile.ZipFile(z2) as zf:
        assert len(zf.namelist()) == 2


def test_validate_and_render(tmp_path):
    a = make_simple(tmp_path / "a.pdf", 2)
    assert pdf_text.validate(a, 100) == 2
    with pytest.raises(pdf_text.InvalidPdf):
        pdf_text.validate(a, 1)
    fake = tmp_path / "faux.pdf"
    fake.write_bytes(b"MZ\x90\x00 ceci n'est pas un pdf")
    with pytest.raises(pdf_text.InvalidPdf):
        pdf_text.validate(fake, 100)
    png = pdf_text.render_page(a, 1, 200, tmp_path / "c" / "1.png")
    assert png.read_bytes()[:4] == b"\x89PNG"
    assert pdf_text.extract_pages(a) == ["Page numero 1", "Page numero 2"]
