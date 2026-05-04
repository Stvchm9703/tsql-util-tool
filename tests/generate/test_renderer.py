from pathlib import Path

from tsql_util.diff.loader import DescriptionSet
from tsql_util.generate.context import build_context
from tsql_util.generate.renderer import (
    filter_csharp_type,
    filter_pascal_case,
    filter_python_type,
    filter_snake_case,
    render_templates,
)
from tsql_util.schema import Column, TableDescription

TEMPLATE_DIR = Path(__file__).parent.parent / "fixtures" / "templates" / "markdown_doc"


def _ds_with_table() -> DescriptionSet:
    ds = DescriptionSet()
    ds.tables["dbo.Users"] = TableDescription(
        schema="dbo",
        name="Users",
        columns=[
            Column(name="Id", data_type="INT", nullable=False),
            Column(name="Email", data_type="NVARCHAR(255)", nullable=True),
        ],
    )
    return ds


def test_render_markdown_template(tmp_path: Path):
    ctx = build_context(_ds_with_table())
    written = render_templates(TEMPLATE_DIR, ctx, tmp_path)
    assert len(written) == 1
    content = written[0].read_text()
    assert "Users" in content
    assert "INT" in content
    assert "NVARCHAR" in content


def test_filter_csharp_type():
    assert filter_csharp_type("INT") == "int"
    assert filter_csharp_type("NVARCHAR(255)") == "string"
    assert filter_csharp_type("BIT") == "bool"


def test_filter_python_type():
    assert filter_python_type("INT") == "int"
    assert filter_python_type("NVARCHAR(255)") == "str"
    assert filter_python_type("DATETIME2") == "datetime"


def test_filter_pascal_case():
    assert filter_pascal_case("my_table_name") == "MyTableName"
    assert filter_pascal_case("Users") == "Users"


def test_filter_snake_case():
    assert filter_snake_case("MyTable") == "my_table"
    assert filter_snake_case("userId") == "user_id"
