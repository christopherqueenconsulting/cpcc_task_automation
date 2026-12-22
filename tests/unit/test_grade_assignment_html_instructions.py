"""AppTest: HTML instructions go to the model as an ```html block, not through markdownify."""

#  Copyright (c) 2026. Christopher Queen Consulting LLC (http://www.ChristopherQueenConsulting.com/)

import pytest
from streamlit.testing.v1 import AppTest

# A category cell that spans rows: markdownify drops the cells a rowspan covers.
_TABLE = (
    '<table><tr><th>Category</th><th>Item</th><th>Points</th></tr>'
    '<tr><td rowspan="2">PumpkinRow class</td><td>Fields</td><td>10</td></tr>'
    '<tr><td>No-arg constructor</td><td>6</td></tr></table>'
)


def _page():
    import streamlit as st

    from cqc_streamlit_app.grade_assignment import _render_instructions_source
    st.session_state["instructions_out"] = _render_instructions_source()


def _run(monkeypatch, tmp_path, name: str, body: str) -> AppTest:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    monkeypatch.setattr(
        "cqc_streamlit_app.grade_assignment.add_flexible_upload_element",
        lambda *a, **k: (name, str(path)),
    )
    at = AppTest.from_function(_page, default_timeout=30)
    at.run()
    assert not at.exception
    return at


@pytest.mark.unit
def test_html_instructions_sent_as_html_code_block(monkeypatch, tmp_path) -> None:
    at = _run(monkeypatch, tmp_path, "exam.html", _TABLE)
    instructions, source_id = at.session_state["instructions_out"]
    assert instructions == f"```html\n{_TABLE}\n```"
    assert 'rowspan="2"' in instructions  # the row grouping survives
    assert source_id == f"file:exam.html:{instructions}"
    assert at.checkbox(key="convert_rubric_exam_instruction_to_markdown").disabled
    assert len(at.get("html")) == 1  # previewed inline as HTML


@pytest.mark.unit
def test_html_with_backticks_gets_a_longer_fence(monkeypatch, tmp_path) -> None:
    at = _run(monkeypatch, tmp_path, "exam.htm", "<pre>```java\nint x;\n```</pre>")
    instructions, _ = at.session_state["instructions_out"]
    assert instructions.startswith("````html\n")
    assert instructions.endswith("\n````")


@pytest.mark.unit
def test_markdown_file_keeps_convert_checkbox_enabled(monkeypatch, tmp_path) -> None:
    at = _run(monkeypatch, tmp_path, "exam.md", "# Exam\n- a")
    instructions, _ = at.session_state["instructions_out"]
    assert instructions.strip() == "# Exam\n- a"
    assert not at.checkbox(key="convert_rubric_exam_instruction_to_markdown").disabled
    assert len(at.get("html")) == 0


@pytest.mark.unit
def test_html_is_minimized_before_it_reaches_the_model(monkeypatch, tmp_path) -> None:
    marker = "sample.user@example.edu"
    body = (
        f"<html><head><meta name='author' content='{marker}'><title>t</title></head><body>"
        f"<!-- {marker} --><script>var u='{marker}'</script><style>.a{{color:red}}</style>"
        f"<img src='data:image/png;base64,{marker}'><p data-user='{marker}'>Keep this text</p>"
        + _TABLE + "</body></html>"
    )
    at = _run(monkeypatch, tmp_path, "saved_page.html", body)
    instructions, source_id = at.session_state["instructions_out"]
    assert marker not in instructions and marker not in source_id
    assert "Keep this text" in instructions
    assert 'rowspan="2"' in instructions and "PumpkinRow class" in instructions


@pytest.mark.unit
def test_html_outside_the_temp_dir_is_refused(monkeypatch, tmp_path) -> None:
    import cqc_streamlit_app.grade_assignment as ga

    outside = tmp_path / "outside.html"
    outside.write_text("<p>x</p>", encoding="utf-8")
    monkeypatch.setattr(ga.tempfile, "gettempdir", lambda: str(tmp_path / "somewhere_else"))
    with pytest.raises(ValueError):
        ga._read_html_text(str(outside))
