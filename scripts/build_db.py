"""심평원 DUR 품목 CSV 5개(cp949)를 읽어 data/dur.sqlite 를 만든다.

사용: uv run python scripts/build_db.py <DUR zip 경로>
출처: 공공데이터포털 15127983 (건강보험심사평가원, 공공누리 1유형), 2026.6 기준.
"""
import csv
import io
import sqlite3
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yak_check.core import normalize  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "dur.sqlite"


def read(z: zipfile.ZipFile, key: str) -> list[dict]:
    for info in z.infolist():
        try:
            name = info.filename.encode("cp437").decode("cp949")
        except (UnicodeEncodeError, UnicodeDecodeError):
            name = info.filename
        base = name.split("/")[-1]
        if info.file_size and base.split(" 품목리스트")[0].endswith("_" + key):
            return list(csv.DictReader(io.StringIO(z.read(info).decode("cp949"))))
    raise SystemExit(f"파일 없음: {key}")


def main(zip_path: str) -> None:
    z = zipfile.ZipFile(zip_path)
    products: dict[str, tuple] = {}
    interactions: dict[tuple, set] = {}
    elderly: set[tuple] = set()
    age_limits: set[tuple] = set()

    def add(code, name, ingredient, ingredient_code):
        products[code] = (code, name, normalize(name), ingredient.strip(), ingredient_code.strip())

    for r in read(z, "병용금기"):
        add(r["제품코드A"], r["제품명A"], r["성분명A"], r["성분코드A"])
        add(r["제품코드B"], r["제품명B"], r["성분명B"], r["성분코드B"])
        key = tuple(sorted((r["성분코드A"].strip(), r["성분코드B"].strip())))
        interactions.setdefault(key, set()).add(r["상세정보"].strip())
    for r in read(z, "노인주의"):
        add(r["제품코드"], r["제품명"], r["성분명"], r["성분코드"])
        elderly.add((r["성분코드"].strip(), r["약품상세정보"].strip()))
    for r in read(z, "노인주의(해열진통소염제)"):
        add(r["제품코드"], r["제품명"], r["성분명"], r["성분코드"])
        elderly.add((r["성분코드"].strip(), r["약품상세정보"].strip()))
    for r in read(z, "연령금기"):
        add(r["제품코드"], r["제품명"], r["성분명"], r["성분코드"])
        age_limits.add((
            r["성분코드"].strip(), int(r["특정연령"]), r["특정연령단위"].split(" ")[0],
            r["연령처리조건"].split(" ")[0], r["상세정보"].strip(),
        ))
    for r in read(z, "임부금기"):  # 제품 이름 대조용으로만 쓴다 (임부금기 점검은 하지 않음)
        add(r["제품코드"], r["제품명"], r["성분명"], r["성분코드"])

    OUT.parent.mkdir(exist_ok=True)
    OUT.unlink(missing_ok=True)
    db = sqlite3.connect(OUT)
    db.executescript("""
        CREATE TABLE products(product_code TEXT PRIMARY KEY, name TEXT, norm TEXT, ingredient TEXT, ingredient_code TEXT);
        CREATE TABLE interactions(code_a TEXT, code_b TEXT, detail TEXT, PRIMARY KEY(code_a, code_b));
        CREATE TABLE elderly(ingredient_code TEXT, detail TEXT);
        CREATE TABLE age_limits(ingredient_code TEXT, age INTEGER, unit TEXT, cond TEXT, detail TEXT);
    """)
    db.executemany("INSERT INTO products VALUES(?,?,?,?,?)", sorted(products.values()))
    db.executemany(
        "INSERT INTO interactions VALUES(?,?,?)",
        sorted((a, b, " / ".join(sorted(d))) for (a, b), d in interactions.items()),
    )
    db.executemany("INSERT INTO elderly VALUES(?,?)", sorted(elderly))
    db.executemany("INSERT INTO age_limits VALUES(?,?,?,?,?)", sorted(age_limits))
    db.commit()
    for t in ("products", "interactions", "elderly", "age_limits"):
        print(t, db.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
    db.execute("VACUUM")
    db.close()


if __name__ == "__main__":
    main(sys.argv[1])
