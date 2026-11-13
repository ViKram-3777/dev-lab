import pytest

from app.ingest import IngestError, detect_delimiter, ingest_csv
from tests.conftest import ingest


@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_delimiters_are_detected(delimiter):
    text = "\n".join(delimiter.join(row) for row in [["name", "qty", "city"]] + [[f"n{i}", str(i), "Pune"] for i in range(10)])
    result = ingest(text)
    assert result.meta["delimiter"] == delimiter and list(result.df.columns) == ["name", "qty", "city"] and len(result.df) == 10


def test_quoted_delimiters_and_multiline_fields():
    result = ingest('name,note\n"Smith, John","line one\nline two"\nAda,"says ""hi"""\n')
    assert result.df["name"].tolist() == ["Smith, John", "Ada"] and "line two" in result.df["note"][0] and result.df["note"][1] == 'says "hi"'


def test_encodings():
    assert ingest("a,b\n1,café\n".encode("utf-8-sig")).meta["encoding"] == "utf-8"          # BOM stripped
    cp1252 = ingest("a,b\n1,café\n".encode("cp1252"))
    assert cp1252.meta["encoding"] == "windows-1252" and cp1252.df["b"][0] == "café"
    assert ingest(b"a,b\n1,\x81\x8d\n").meta["encoding"] == "latin-1"                    # bytes undefined in cp1252


@pytest.mark.parametrize("raw, message", [
    (b"", "empty"), (b"   \n\n  ", "empty"), (b"a,b\x00\x01\x02", "binary"), (b"a,b,c\n", "no data rows"),
    (b"a,b,c\n\n\n", "no data rows"), (b"\xff\xd8\xff\xe0\x00\x10JFIF", "binary"),
])
def test_unusable_files_get_clear_errors(raw, message):
    with pytest.raises(IngestError, match=message):
        ingest_csv(raw)


def test_size_limits():
    with pytest.raises(IngestError, match="Too many rows"):
        ingest("a\n" + "\n".join(["1"] * 11), max_rows=10)
    with pytest.raises(IngestError, match="Too many columns"):
        ingest(",".join(f"c{i}" for i in range(6)) + "\n" + ",".join("1" * 6), max_columns=5)


def test_malformed_lines_are_skipped_and_counted():
    result = ingest("a,b\n1,2\n3,4,5,6\n7,8\n")
    assert len(result.df) == 2 and result.meta["bad_lines"] == 1


def test_column_names_are_cleaned_and_made_unique():
    result = ingest("  Total  Sales ,,Total Sales,total sales,Unnamed: 4\n1,2,3,4,5\n")
    assert list(result.df.columns) == ["Total Sales", "column_2", "Total Sales_2", "total sales_3", "column_5"]


def test_numbers_with_currency_and_thousands_separators():
    result = ingest("amount\n" + "\n".join(f'"${1000 + i:,}.50"' for i in range(30)))
    assert result.roles["amount"] == "numeric" and result.df["amount"].iloc[0] == 1000.5


def test_leading_zero_codes_stay_text():
    result = ingest("zip,n\n" + "\n".join(f"0{1000 + i},{i}" for i in range(30)))
    assert result.df["zip"][0] == "01000" and result.roles["zip"] != "numeric"


def test_mostly_numeric_columns_report_unparseable_values():
    values = [str((i * 7) % 41 + 1) for i in range(39)] + ["oops"]   # unique but not sequential, so not an id column
    result = ingest("score\n" + "\n".join(values))
    assert result.roles["score"] == "numeric" and result.meta["unparsed"] == {"score": 1} and result.df["score"].isna().sum() == 1


def test_integer_columns_stay_integers_unless_values_are_missing():
    result = ingest("a,b\n1,1\n2,\n3,3\n")
    assert str(result.df["a"].dtype).startswith("int") and str(result.df["b"].dtype).startswith("float")


@pytest.mark.parametrize("sample, dayfirst_expected", [("2024-03-15", None), ("15/03/2024", True), ("03/04/2024", False), ("Mar 15, 2024", None), ("2024-03-15T10:30:00Z", None)])
def test_date_detection(sample, dayfirst_expected):
    rows = [sample] * 5 + [sample.replace("15", "16")] * 5 + ["14/03/2024" if dayfirst_expected else sample] * 5
    result = ingest("when\n" + "\n".join(f'"{r}"' for r in rows))        # quoted, as spreadsheets export values containing commas
    assert result.roles["when"] == "datetime" and str(result.df["when"].dtype).startswith("datetime")
    if dayfirst_expected:
        assert result.df["when"].iloc[0].month == 3
    elif dayfirst_expected is False:
        assert result.df["when"].iloc[0].month == 3 and result.df["when"].iloc[0].day == 4  # US-style when no value exceeds 12


def test_plain_numbers_and_years_are_not_mistaken_for_dates():
    result = ingest("year,qty\n" + "\n".join(f"{2000 + i},{i * 3}" for i in range(25)))
    assert result.roles["year"] == "numeric" or result.roles["year"] == "identifier"


def test_booleans_and_flags_keep_the_users_own_labels():
    rows = [f"{'Yes' if i % 2 else 'no'},{i % 2},{'y' if i % 3 else 'n'}" for i in range(30)] + ["YES,1,Y", "yes,0,n"]
    result = ingest("active,flag,answer\n" + "\n".join(rows))
    assert result.roles == {"active": "boolean", "flag": "boolean", "answer": "boolean"}
    assert set(result.df["active"].dropna()) == {"Yes", "no"}          # "YES"/"yes" were unified with the dominant spelling
    assert set(result.df["answer"].dropna()) == {"y", "n"}              # "Y" unified with the dominant "y"


def test_roles_identifier_categorical_text_and_empty():
    rows = [f"{i},EMP{i:04d},{['A', 'B', 'C'][i % 3]},{'word ' * 12}{i},,x@y{i}.com" for i in range(1, 41)]
    result = ingest("id,code,team,bio,empty,email\n" + "\n".join(rows))
    assert result.roles == {"id": "identifier", "code": "identifier", "team": "categorical", "bio": "text", "empty": "categorical", "email": "identifier"}
    assert result.df["empty"].isna().all()


def test_whitespace_trimmed_and_na_tokens():
    result = ingest("city,n\n Pune ,1\nPune,N/A\n  ,null\nMumbai,3\n")
    assert result.df["city"].tolist()[:2] == ["Pune", "Pune"] and result.df["city"].isna().sum() == 1
    assert result.meta["trimmed"]["city"] == 2 and result.df["n"].isna().sum() == 2


def test_delimiter_detection_prefers_consistent_candidates():
    assert detect_delimiter("a;b;c\n1;2;3\n4;5;6\n") == ";"
    assert detect_delimiter("just one column\nvalue\n") == ","


def test_unquoted_extra_fields_are_skipped_not_truncated():
    """A row with too many fields can't be aligned reliably, so it is dropped and counted rather than silently cut."""
    result = ingest("a,b\n1,2\nMar 15, 2024,x\n3,4\n")
    assert result.df["a"].tolist() == [1, 3] and result.meta["bad_lines"] == 1


def test_short_rows_are_padded_with_missing_values():
    result = ingest("a,b,c\n1,2,3\n4,5\n6\n")
    assert len(result.df) == 3 and result.df["c"].isna().sum() == 2 and result.meta["bad_lines"] == 0
