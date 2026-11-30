import zipfile

from sqlmodel import Session, select

from app.db.models import Unit, Vehicle
from app.db.session import init_engine
from app.tools.import_masterpts import import_rows, read_xlsx

HEAD = ["Statü", "Kara Liste", "Plaka", "Ad", "Soyad", "Telefon", "Aciklama"]
ROWS = [
    ["1", "0", "34 ab 123", "A01", "A01", "", ""],
    ["1", "0", "34CD456", "A02 Ali", "Veli", "555", "kiracı"],
    ["1", "0", "34EF789", "A02 Ali", "Veli", "", ""],   # aynı daire, ikinci araç
    ["1", "1", "06GH12", "B10 Ayşe", "Kaya", "", ""],    # kara liste → pasif
    ["1", "0", "34", "A27 X", "Y", "", ""],              # geçersiz plaka
]


def _xlsx(path):
    strings = [*HEAD, *(v for r in ROWS for v in r)]
    idx = {s: i for i, s in enumerate(dict.fromkeys(strings))}
    cols = "ABCDEFG"

    def row(n, vals):
        cells = "".join(f'<c r="{cols[i]}{n}" t="s"><v>{idx[v]}</v></c>' for i, v in enumerate(vals))
        return f'<row r="{n}">{cells}</row>'

    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    sheet = f"<worksheet {ns}><sheetData>" + "".join(
        row(n, r) for n, r in enumerate([HEAD, *ROWS], 1)) + "</sheetData></worksheet>"
    sst = f"<sst {ns}>" + "".join(f"<si><t>{s}</t></si>" for s in idx) + "</sst>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet)
        z.writestr("xl/sharedStrings.xml", sst)
    return path


def test_import(tmp_path):
    rows = read_xlsx(_xlsx(tmp_path / "pts.xlsx"))
    assert rows[1]["Ad"] == "A02 Ali"
    with Session(init_engine(":memory:")) as s:
        st = import_rows(s, rows)
        s.commit()
        assert (st["units_new"], st["vehicles_new"], st["skipped"]) == (3, 4, ["34"])
        units = {(u.block, u.number): u for u in s.exec(select(Unit))}
        assert units[("A", "1")].owner_name == ""
        assert units[("A", "2")].owner_name == "Ali Veli" and units[("A", "2")].phone == "555"
        v = {x.plate: x for x in s.exec(select(Vehicle))}
        assert v["34AB123"].unit_id == units[("A", "1")].id
        assert v["34CD456"].unit_id == v["34EF789"].unit_id == units[("A", "2")].id
        assert v["34CD456"].note == "kiracı"
        assert not v["06GH12"].active and "kara liste" in v["06GH12"].note

        st = import_rows(s, rows)   # tekrar: çoğaltmaz
        s.commit()
        assert (st["units_new"], st["vehicles_new"], st["vehicles_updated"]) == (0, 0, 4)
        assert len(s.exec(select(Vehicle)).all()) == 4
        assert v["34CD456"].note == "kiracı"
