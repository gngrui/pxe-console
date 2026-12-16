import json
from pathlib import Path
from tempfile import TemporaryDirectory
from catalog import Catalog, ARCHES

with TemporaryDirectory() as tmp:
    data = Path(tmp)
    cat = Catalog(Path(__file__).resolve().parent, data)
    key = "pxe-stream"
    for old in (None, True, False):
        if old is not None:
            cat.path.write_text(json.dumps({a:dict(apt={key:old},local={},stream121=True) for a in ARCHES}))
        view = cat.view()
        for a in ARCHES:
            assert all(r["name"] != key for r in view["apt"][a])
            assert [r["default"] for r in view["local"][a] if r["name"] == key] == [old is not False]
            folder = data / (a + str(old))
            cat.freeze(a, {}, folder)
            assert (folder / "pxe-stream.deb").exists() == (old is not False)
            assert key not in (folder / "apt.txt").read_text()
    for a in ARCHES:
        cat.freeze(a, dict(apt=[key],local=[]), data/a)
        assert (data/a/"pxe-stream.deb").exists()
print("PASS local DEB, defaults, migration, old build requests")
