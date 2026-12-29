import json

import check


def test_the_sample_file_can_be_checked_with_no_aws(capsys, tmp_path):
    out = tmp_path / "out.json"
    code = check.main(["sample_data/product_reviews_us.json", "--local", "--out", str(out)])
    assert code == 0
    assert "CRITICAL: FLAG_FOR_REMOVAL" in capsys.readouterr().out
    assert json.loads(out.read_text(encoding="utf-8"))[0]["product"]["asin"] == "B08RWPHMZF"


def test_a_spreadsheet_is_grouped_by_product(capsys, tmp_path):
    f = tmp_path / "reviews.csv"
    f.write_text(
        "asin,product_name,rating,title,body\n"
        "A1,Kettle,5,Good,It works well and I am happy\n"
        "A1,Kettle,1,Bad,It gave me an electric shock\n"
        "A2,Lamp,5,Good,It works well and I am happy\n",
        encoding="utf-8-sig",
    )
    assert check.main([str(f), "--local"]) == 0
    said = capsys.readouterr().out
    assert "HIGH: FLAG_FOR_REVIEW" in said
    assert "LOW: APPROVE" in said


def test_a_product_without_reviews_is_not_approved(capsys, tmp_path):
    f = tmp_path / "none.json"
    f.write_text('[{"asin": "A1", "reviews": []}]', encoding="utf-8")
    assert check.main([str(f), "--local"]) == 0
    assert "nothing to judge" in capsys.readouterr().out


def test_a_file_that_cannot_be_read_says_why(capsys, tmp_path):
    f = tmp_path / "bad.csv"
    f.write_text("name,text\nA,B\n", encoding="utf-8")
    assert check.main([str(f), "--local"]) == 2
    assert "missing columns: asin, body" in capsys.readouterr().err
    assert check.main([str(tmp_path / "gone.json")]) == 2
