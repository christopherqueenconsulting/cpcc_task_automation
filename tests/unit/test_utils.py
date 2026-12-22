#  Copyright (c) 2024. Christopher Queen Consulting LLC (http://www.ChristopherQueenConsulting.com/)

import glob
import os
import pytest
import tempfile
from enum import Enum
from unittest.mock import call, Mock
from selenium.common import TimeoutException
from cqc_cpcc.utilities.utils import (
    first_two_uppercase,
    flip_name,
    get_unique_names,
    get_unique_names_flip_first_last,
    ExtendedEnum,
    CodeError,
    ErrorHolder,
    read_file,
    _get_microsoft_account_tile_xpath,
    _resolve_microsoft_account_path,
    microsoft_login,
)


def _write_tmp(content, suffix, binary=False):
    mode = "wb" if binary else "w"
    f = tempfile.NamedTemporaryFile(delete=False, suffix=suffix, mode=mode)
    f.write(content)
    f.close()
    return f.name


@pytest.mark.unit
class TestReadFileMarkdownDecoding:
    """read_file(convert_to_markdown=True) must decode by type, not assume .docx."""

    def test_html_converts_to_markdown(self):
        path = _write_tmp(
            "<h1>Exam</h1><p>Do <strong>this</strong>:</p><ol><li>one</li><li>two</li></ol>",
            ".html",
        )
        try:
            out = read_file(path, True)
        finally:
            os.remove(path)
        assert "Exam" in out
        assert "**this**" in out          # bold preserved as markdown
        assert "1. one" in out and "2. two" in out  # ordered list preserved

    def test_txt_with_convert_does_not_error(self):
        # A non-Word upload with "Convert To Markdown" on must not blow up on mammoth.
        path = _write_tmp("Plain line 1\nPlain line 2", ".txt")
        try:
            out = read_file(path, True)
        finally:
            os.remove(path)
        assert "Plain line 1" in out and "Plain line 2" in out

    def test_markdown_passthrough(self):
        path = _write_tmp("# Title\n- a\n- b", ".md")
        try:
            out = read_file(path, True)
        finally:
            os.remove(path)
        assert out.strip() == "# Title\n- a\n- b"

    def test_docx_converts_to_markdown(self):
        import docx
        d = docx.Document()
        d.add_heading("Exam 2", level=1)
        d.add_paragraph("Reads input", style="List Number")
        path = _write_tmp(b"", ".docx", binary=True)
        d.save(path)
        try:
            out = read_file(path, True)
        finally:
            os.remove(path)
        assert "Exam 2" in out
        assert "1. Reads input" in out

    def test_legacy_doc_falls_back_to_text_not_mammoth(self):
        # A real .doc is the old binary format mammoth can't read; convert_to_markdown
        # must NOT raise — it falls back to reading the file as text.
        path = _write_tmp(b"plain doc body text", ".doc", binary=True)
        try:
            out = read_file(path, True)
        finally:
            os.remove(path)
        assert "plain doc body text" in out


@pytest.mark.unit
class TestMarkdownTableSpans:
    """rowspan/colspan cells are repeated so every markdown row has all its columns."""

    def _md(self, html):
        from cqc_cpcc.utilities.utils import convert_content_to_markdown
        return convert_content_to_markdown(html)

    def test_rowspan_category_repeated_on_each_row(self):
        out = self._md(
            '<table><thead><tr><th>Category</th><th>Item</th><th>Points</th></tr></thead><tbody>'
            '<tr><td rowspan="3">PumpkinRow class</td><td>Fields</td><td>10</td></tr>'
            '<tr><td>No-arg constructor</td><td>6</td></tr>'
            '<tr><td>toString</td><td>20</td></tr>'
            '<tr><td rowspan="2">Demo program</td><td>Row count</td><td>12</td></tr>'
            '<tr><td>Loop</td><td>14</td></tr>'
            '<tr><td>Total</td><td></td><td>200</td></tr></tbody></table>'
        )
        assert "| PumpkinRow class | Fields | 10 |" in out
        assert "| PumpkinRow class | No-arg constructor | 6 |" in out
        assert "| PumpkinRow class | toString | 20 |" in out
        assert "| Demo program | Row count | 12 |" in out
        assert "| Demo program | Loop | 14 |" in out
        assert "| Total |  | 200 |" in out

    def test_colspan_cell_fills_every_column_it_covers(self):
        out = self._md(
            '<table><tr><th>A</th><th>B</th><th>C</th></tr>'
            '<tr><td colspan="2">wide</td><td>x</td></tr></table>'
        )
        assert "| wide | wide | x |" in out

    def test_rowspan_in_last_column_and_ragged_rows(self):
        out = self._md(
            '<table><tr><th>A</th><th>B</th></tr>'
            '<tr><td>1</td><td rowspan="2">shared</td></tr>'
            '<tr><td>2</td></tr></table>'
        )
        assert "| 1 | shared |" in out
        assert "| 2 | shared |" in out

    def test_bad_span_value_and_plain_table_unchanged(self):
        out = self._md('<table><tr><th>A</th><th>B</th></tr><tr><td rowspan="x">1</td><td>2</td></tr></table>')
        assert "| 1 | 2 |" in out

    def test_cache_stays_on_the_converter_not_the_span_helper(self):
        from cqc_cpcc.utilities import utils
        assert hasattr(utils.convert_content_to_markdown, "cache_info")
        assert not hasattr(utils._span_count, "cache_info")

    def test_huge_span_values_are_clamped_and_fast(self):
        import time
        start = time.monotonic()
        out = self._md(
            '<table><tr><th>A</th><th>B</th></tr>'
            '<tr><td colspan="999999999">x</td></tr>'
            '<tr><td rowspan="999999999">y</td><td>z</td></tr></table>'
        )
        assert time.monotonic() - start < 5
        assert out.count("x") <= 1000

    def test_table_over_the_size_budget_is_left_unexpanded(self, monkeypatch):
        from cqc_cpcc.utilities import utils
        monkeypatch.setattr(utils, "_MAX_EXPANDED_CHARS", 50)
        out = utils.convert_content_to_markdown.__wrapped__(
            '<table><tr><th>A</th><th>B</th></tr><tr><td colspan="2">wide</td></tr></table>'
        )
        assert "wide" in out
        assert out.count("wide") == 1  # not copied into the second column

    def test_nested_table_spans_are_expanded_inside_copied_cells(self):
        out = self._md(
            '<table><tr><th>A</th><th>B</th></tr>'
            '<tr><td rowspan="2"><table><tr><td colspan="2">inner</td></tr></table></td><td>1</td></tr>'
            '<tr><td>2</td></tr></table>'
        )
        assert "colspan" not in out
        assert out.count("inner") >= 4  # two rows, each with the inner cell in both columns

    def test_docx_merged_cells_convert_correctly(self):
        import docx
        d = docx.Document()
        t = d.add_table(rows=3, cols=2)
        t.cell(0, 0).text, t.cell(0, 1).text = "Category", "Item"
        t.cell(1, 0).text, t.cell(1, 1).text = "Class", "Fields"
        t.cell(2, 1).text = "Constructor"
        t.cell(1, 0).merge(t.cell(2, 0))
        path = _write_tmp(b"", ".docx", binary=True)
        d.save(path)
        try:
            out = read_file(path, True)
        finally:
            os.remove(path)
        assert "| Class | Fields |" in out
        assert "| Class | Constructor |" in out


@pytest.mark.unit
def test_read_file_docx_preserves_paragraphs_then_json_tables():
    import docx

    document = docx.Document()
    document.add_paragraph("Before table")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Ada"
    table.cell(1, 1).text = "42"
    document.add_paragraph("After table")
    path = _write_tmp(b"", ".docx", binary=True)
    document.save(path)
    try:
        content = read_file(path)
    finally:
        os.remove(path)

    assert content == (
        "Before table\n\nAfter table\n\n"
        '[{"0":"Name","1":"Value"},{"0":"Ada","1":"42"}]'
    )


@pytest.mark.unit
class TestFirstTwoUppercase:
    """Test the first_two_uppercase function."""
    
    def test_first_two_uppercase_with_lowercase_string(self):
        assert first_two_uppercase('hello') == 'HE'
    
    def test_first_two_uppercase_with_uppercase_string(self):
        assert first_two_uppercase('HELLO') == 'HE'
    
    def test_first_two_uppercase_with_mixed_case(self):
        assert first_two_uppercase('HeLLo') == 'HE'
    
    def test_first_two_uppercase_with_single_character(self):
        assert first_two_uppercase('a') == 'A'
    
    def test_first_two_uppercase_with_empty_string(self):
        assert first_two_uppercase('') == ''
    
    def test_first_two_uppercase_with_numbers(self):
        assert first_two_uppercase('12abc') == '12'
    
    def test_first_two_uppercase_with_special_characters(self):
        assert first_two_uppercase('!@#$%') == '!@'


@pytest.mark.unit
class TestFlipName:
    """Test the flip_name function."""
    
    def test_flip_name_with_last_comma_first(self):
        assert flip_name('Doe,John') == 'John,Doe'
    
    def test_flip_name_with_spaces(self):
        assert flip_name('Doe, John') == ' John,Doe'
    
    def test_flip_name_with_three_parts(self):
        # Tests behavior when there are multiple commas
        assert flip_name('Doe,John,Jr') == 'Jr,John,Doe'
    
    def test_flip_name_with_no_comma(self):
        # When there's no comma, returns the same string
        assert flip_name('John Doe') == 'John Doe'
    
    def test_flip_name_with_empty_string(self):
        assert flip_name('') == ''
    
    def test_flip_name_with_single_part(self):
        assert flip_name('Doe') == 'Doe'


@pytest.mark.unit
class TestGetUniqueNames:
    """Test the get_unique_names function."""
    
    def test_get_unique_names_removes_duplicates(self):
        names = ['Alice', 'Bob', 'Alice', 'Charlie', 'Bob']
        result = get_unique_names(names)
        assert len(result) == 3
        assert set(result) == {'Alice', 'Bob', 'Charlie'}
    
    def test_get_unique_names_sorts_alphabetically(self):
        names = ['Zoe', 'Alice', 'Bob']
        result = get_unique_names(names)
        assert result == ['Alice', 'Bob', 'Zoe']
    
    def test_get_unique_names_with_empty_list(self):
        result = get_unique_names([])
        assert result == []
    
    def test_get_unique_names_with_single_name(self):
        result = get_unique_names(['Alice'])
        assert result == ['Alice']
    
    def test_get_unique_names_preserves_case(self):
        names = ['Alice', 'alice', 'ALICE']
        result = get_unique_names(names)
        # All three are different when considering case
        assert len(result) == 3
    
    def test_get_unique_names_with_special_characters(self):
        names = ["O'Brien", "O'Connor", "O'Brien"]
        result = get_unique_names(names)
        assert len(result) == 2
        assert "O'Brien" in result
        assert "O'Connor" in result


@pytest.mark.unit
class TestGetUniqueNamesFlipFirstLast:
    """Test the get_unique_names_flip_first_last function."""
    
    def test_flip_and_get_unique_names(self):
        names = ['Doe,John', 'Smith,Jane', 'Doe,John']
        result = get_unique_names_flip_first_last(names)
        assert len(result) == 2
        assert 'John,Doe' in result
        assert 'Jane,Smith' in result
    
    def test_flip_with_spaces(self):
        names = ['Doe, John', 'Smith, Jane']
        result = get_unique_names_flip_first_last(names)
        assert len(result) == 2
        assert ' John,Doe' in result
        assert ' Jane,Smith' in result
    
    def test_flip_with_empty_list(self):
        result = get_unique_names_flip_first_last([])
        assert result == []
    
    def test_flip_maintains_sort_order(self):
        names = ['Zoe,Alice', 'Bob,Charlie', 'Alice,David']
        result = get_unique_names_flip_first_last(names)
        # After flipping: ['Alice,Zoe', 'Charlie,Bob', 'David,Alice']
        # After sorting alphabetically: ['Alice,Zoe', 'Charlie,Bob', 'David,Alice']
        assert len(result) == 3
        assert 'Alice,Zoe' in result
        assert 'Charlie,Bob' in result
        assert 'David,Alice' in result


@pytest.mark.unit
class TestExtendedEnum:
    """Test the ExtendedEnum class."""
    
    def test_extended_enum_list_method(self):
        """Test that ExtendedEnum.list() returns all values."""
        from enum import auto
        
        class TestEnum(ExtendedEnum):
            OPTION1 = 'option1'
            OPTION2 = 'option2'
            OPTION3 = 'option3'
        
        result = TestEnum.list()
        assert result == ['option1', 'option2', 'option3']
    
    def test_extended_enum_with_empty_enum(self):
        """Test that empty enum returns empty list."""
        class EmptyEnum(ExtendedEnum):
            pass
        
        result = EmptyEnum.list()
        assert result == []
    
    def test_extended_enum_with_single_value(self):
        """Test enum with single value."""
        class SingleEnum(ExtendedEnum):
            ONLY_ONE = 'value1'
        
        result = SingleEnum.list()
        assert result == ['value1']


@pytest.mark.unit
class TestWrapCodeInMarkdownBackticks:
    """Test the wrap_code_in_markdown_backticks function."""
    
    def test_wrap_simple_code(self):
        """Test wrapping simple code."""
        from cqc_cpcc.utilities.utils import wrap_code_in_markdown_backticks
        
        code = "System.out.println('Hello');"
        result = wrap_code_in_markdown_backticks(code, "java")
        assert result == "```java\nSystem.out.println('Hello');\n```"
    
    def test_wrap_code_with_whitespace(self):
        """Test that leading/trailing whitespace is stripped."""
        from cqc_cpcc.utilities.utils import wrap_code_in_markdown_backticks
        
        code = "  \nSystem.out.println('Hello');  \n"
        result = wrap_code_in_markdown_backticks(code, "java")
        assert result == "```java\nSystem.out.println('Hello');\n```"
    
    def test_wrap_code_with_existing_backticks(self):
        """Test code that already contains triple backticks."""
        from cqc_cpcc.utilities.utils import wrap_code_in_markdown_backticks
        
        code = "text with ``` in it"
        result = wrap_code_in_markdown_backticks(code, "java")
        assert result.startswith("````java\n")
        assert result.endswith("\n````")
    
    def test_wrap_code_default_language(self):
        """Test default language is java."""
        from cqc_cpcc.utilities.utils import wrap_code_in_markdown_backticks
        
        code = "int x = 5;"
        result = wrap_code_in_markdown_backticks(code)
        assert result == "```java\nint x = 5;\n```"
    
    def test_wrap_code_python_language(self):
        """Test with python language."""
        from cqc_cpcc.utilities.utils import wrap_code_in_markdown_backticks
        
        code = "print('hello')"
        result = wrap_code_in_markdown_backticks(code, "python")
        assert result == "```python\nprint('hello')\n```"


@pytest.mark.unit
class TestMergeLists:
    """Test the merge_lists function."""
    
    def test_merge_two_lists(self):
        """Test merging two non-empty lists."""
        from cqc_cpcc.utilities.utils import merge_lists
        
        list1 = [1, 2, 3]
        list2 = [4, 5, 6]
        result = merge_lists(list1, list2)
        assert result == [1, 2, 3, 4, 5, 6]
    
    def test_merge_with_first_none(self):
        """Test when first list is None."""
        from cqc_cpcc.utilities.utils import merge_lists
        
        list2 = [4, 5, 6]
        result = merge_lists(None, list2)
        assert result == [4, 5, 6]
    
    def test_merge_with_second_none(self):
        """Test when second list is None."""
        from cqc_cpcc.utilities.utils import merge_lists
        
        list1 = [1, 2, 3]
        result = merge_lists(list1, None)
        assert result == [1, 2, 3]
    
    def test_merge_with_both_none(self):
        """Test when both lists are None."""
        from cqc_cpcc.utilities.utils import merge_lists
        
        result = merge_lists(None, None)
        assert result is None
    
    def test_merge_empty_lists(self):
        """Test merging empty lists."""
        from cqc_cpcc.utilities.utils import merge_lists
        
        result = merge_lists([], [])
        assert result == []


@pytest.mark.unit
class TestDictToMarkdownTable:
    """Test the dict_to_markdown_table function."""
    
    def test_simple_table(self):
        """Test creating a simple markdown table."""
        from cqc_cpcc.utilities.utils import dict_to_markdown_table
        
        data = [
            {'Name': 'Alice', 'Age': '25'},
            {'Name': 'Bob', 'Age': '30'}
        ]
        headers = ['Name', 'Age']
        result = dict_to_markdown_table(data, headers)
        
        assert '| Name | Age |' in result
        assert '| ---- | --- |' in result
        assert '| Alice | 25 |' in result
        assert '| Bob | 30 |' in result
    
    def test_table_with_missing_values(self):
        """Test table with missing values."""
        from cqc_cpcc.utilities.utils import dict_to_markdown_table
        
        data = [
            {'Name': 'Alice', 'Age': '25'},
            {'Name': 'Bob'}  # Missing Age
        ]
        headers = ['Name', 'Age']
        result = dict_to_markdown_table(data, headers)
        
        assert '| Bob |  |' in result
    
    def test_empty_data(self):
        """Test with empty data."""
        from cqc_cpcc.utilities.utils import dict_to_markdown_table
        
        data = []
        headers = ['Name', 'Age']
        result = dict_to_markdown_table(data, headers)
        
        assert '| Name | Age |' in result
        assert '| ---- | --- |' in result


@pytest.mark.unit
class TestReadFile:
    """Test the read_file function."""
    
    def test_read_text_file(self, tmp_path):
        """Test reading a simple text file."""
        from cqc_cpcc.utilities.utils import read_file
        
        # Create a temporary text file
        test_file = tmp_path / "test.txt"
        test_file.write_text("Hello, World!")
        
        result = read_file(str(test_file))
        assert result == "Hello, World!"
    
    def test_read_file_with_different_encodings(self, tmp_path):
        """Test reading file with different encodings."""
        from cqc_cpcc.utilities.utils import read_file
        
        # Create a file with latin-1 encoding
        test_file = tmp_path / "test_latin1.txt"
        test_file.write_bytes("Hëllö".encode('latin-1'))
        
        result = read_file(str(test_file))
        assert "H" in result  # Should be able to read it with fallback encoding
    
    def test_read_nonexistent_file_returns_empty_string(self, tmp_path):
        """Test reading a nonexistent file returns empty string."""
        from cqc_cpcc.utilities.utils import read_file
        
        # read_file handles all exceptions and returns empty string
        result = read_file(str(tmp_path / "nonexistent.txt"))
        assert result == ""


@pytest.mark.unit
class TestReadFiles:
    """Test the read_files function."""
    
    def test_read_single_file_as_string(self, tmp_path):
        """Test reading a single file path as string."""
        from cqc_cpcc.utilities.utils import read_files
        
        test_file = tmp_path / "test.txt"
        test_file.write_text("Content")
        
        result = read_files(str(test_file))
        assert result == "Content"
    
    def test_read_multiple_files(self, tmp_path):
        """Test reading multiple files."""
        from cqc_cpcc.utilities.utils import read_files
        
        file1 = tmp_path / "file1.txt"
        file2 = tmp_path / "file2.txt"
        file1.write_text("Content 1")
        file2.write_text("Content 2")
        
        result = read_files([str(file1), str(file2)])
        assert "Content 1" in result
        assert "Content 2" in result
    
    def test_read_files_invalid_input(self):
        """Test with invalid input type."""
        from cqc_cpcc.utilities.utils import read_files
        
        result = read_files(123)  # Invalid type
        assert "Invalid input" in result
    
    def test_read_html_file(self, tmp_path):
        """Test reading HTML file extracts text content."""
        from cqc_cpcc.utilities.utils import read_file
        
        html_content = """
        <html>
        <head><title>Test Page</title></head>
        <body>
            <script>alert('script');</script>
            <h1>Hello World</h1>
            <p>This is a test paragraph.</p>
        </body>
        </html>
        """
        test_file = tmp_path / "test.html"
        test_file.write_text(html_content)
        
        result = read_file(str(test_file))
        assert "Hello World" in result
        assert "This is a test paragraph" in result
        # Scripts and their content should be removed
        assert "script" not in result.lower() and "alert" not in result.lower()
    
    def test_read_audio_file(self, tmp_path, mocker):
        """Test reading audio file transcribes using OpenAI Whisper."""
        from cqc_cpcc.utilities.utils import read_file
        
        # Create a dummy audio file
        test_file = tmp_path / "test.mp3"
        test_file.write_bytes(b"dummy audio content")
        
        # Mock the transcribe_audio function to avoid actual API call
        mock_transcription = {
            "text": "This is a test audio transcription.",
            "duration": 30.5,
            "language": "english",
            "file_info": {
                "name": "test.mp3",
                "size_mb": 0.0,
                "type": "MP3"
            }
        }
        
        mocker.patch(
            "cqc_cpcc.utilities.AI.openai_client.transcribe_audio",
            return_value=mock_transcription
        )
        
        result = read_file(str(test_file))
        
        # Should include transcription
        assert "AUDIO FILE" in result
        assert "test.mp3" in result
        assert "This is a test audio transcription" in result
        assert "30.5 seconds" in result
        assert "english" in result
    
    def test_read_audio_file_fallback_on_error(self, tmp_path, mocker):
        """Test reading audio file falls back gracefully on transcription error."""
        from cqc_cpcc.utilities.utils import read_file
        
        # Create a dummy audio file
        test_file = tmp_path / "test.mp3"
        test_file.write_bytes(b"dummy audio content")
        
        # Mock transcribe_audio to raise an error
        mocker.patch(
            "cqc_cpcc.utilities.AI.openai_client.transcribe_audio",
            side_effect=Exception("API error")
        )
        
        result = read_file(str(test_file))
        
        # Should include error message with file info
        assert "AUDIO FILE" in result
        assert "test.mp3" in result
        assert "Failed to transcribe" in result or "Error" in result
        assert "MP3" in result
    
    def test_read_video_file(self, tmp_path, mocker):
        """Test reading video file transcribes audio track."""
        from cqc_cpcc.utilities.utils import read_file
        
        # Create a dummy video file
        test_file = tmp_path / "test.mp4"
        test_file.write_bytes(b"dummy video content")
        
        # Mock the process_video_file function to return transcription
        mock_video_info = """[VIDEO FILE: test.mp4]
File type: MP4
File size: 0.00 MB
Duration: 45.0 seconds
Detected language: english

Audio Transcription:
This is the narration from the video explaining the concepts.

Note: This is a video submission. The transcription above is from the audio track."""
        
        mocker.patch(
            "cqc_cpcc.utilities.AI.openai_client.process_video_file",
            return_value=mock_video_info
        )
        
        result = read_file(str(test_file))
        
        # Should include video metadata and transcription
        assert "VIDEO FILE" in result
        assert "test.mp4" in result
        assert "MP4" in result
        assert "Audio Transcription:" in result or "transcription" in result.lower()


@pytest.mark.unit  
class TestExtractAndReadZip:
    """Test the extract_and_read_zip function."""
    
    def test_extract_zip_with_valid_files(self, tmp_path):
        """Test extracting zip with valid student submissions."""
        from cqc_cpcc.utilities.utils import extract_and_read_zip
        import zipfile
        
        # Create a test zip file
        zip_path = tmp_path / "submissions.zip"
        with zipfile.ZipFile(zip_path, 'w') as zip_ref:
            # Add a file with proper student folder structure
            zip_ref.writestr("123 - John Doe/submission.java", "public class Test {}")
        
        result = extract_and_read_zip(str(zip_path), ['.java'])
        
        assert 'John Doe' in result
        assert 'submission.java' in result['John Doe']
    
    def test_extract_zip_filters_by_extension(self, tmp_path):
        """Test that only accepted file types are extracted."""
        from cqc_cpcc.utilities.utils import extract_and_read_zip
        import zipfile
        
        zip_path = tmp_path / "submissions.zip"
        with zipfile.ZipFile(zip_path, 'w') as zip_ref:
            zip_ref.writestr("123 - Jane Smith/code.java", "code")
            zip_ref.writestr("123 - Jane Smith/readme.txt", "readme")
        
        result = extract_and_read_zip(str(zip_path), ['.java'])
        
        assert 'Jane Smith' in result
        assert 'code.java' in result['Jane Smith']
        assert 'readme.txt' not in result['Jane Smith']
    
    def test_extract_zip_ignores_system_files(self, tmp_path):
        """Test that system files starting with ._ are ignored."""
        from cqc_cpcc.utilities.utils import extract_and_read_zip
        import zipfile
        
        zip_path = tmp_path / "submissions.zip"
        with zipfile.ZipFile(zip_path, 'w') as zip_ref:
            zip_ref.writestr("123 - Bob Lee/code.java", "code")
            zip_ref.writestr("123 - Bob Lee/._system.java", "system")
        
        result = extract_and_read_zip(str(zip_path), ['.java'])
        
        assert 'code.java' in result['Bob Lee']
        assert '._system.java' not in result['Bob Lee']
    
    def test_extract_non_zip_file(self, tmp_path):
        """Test with non-zip file returns empty dict."""
        from cqc_cpcc.utilities.utils import extract_and_read_zip

        text_file = tmp_path / "not_a_zip.txt"
        text_file.write_text("text")

        result = extract_and_read_zip(str(text_file), ['.java'])
        assert result == {}


@pytest.mark.unit
class TestBrightSpaceZipPicker:
    """The reusable keep/deselect ZIP helpers behind the submissions preview."""

    def _make_zip(self, tmp_path):
        import zipfile
        zip_path = tmp_path / "submissions.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("Alice_123/sol.cpp", "int main(){}")
            z.writestr("Bob_456/sol.cpp", "int main(){}")
            z.writestr("Bob_456/notes.txt", "hi")
        return str(zip_path)

    def test_rebuild_zip_keeps_only_selected_arcs(self, tmp_path):
        import zipfile
        from cqc_streamlit_app.utils import _rebuild_zip_from_kept

        src = self._make_zip(tmp_path)
        keep = {"Alice_123/sol.cpp", "Bob_456/sol.cpp"}
        out = _rebuild_zip_from_kept(src, keep)
        with zipfile.ZipFile(out) as z:
            assert sorted(z.namelist()) == ["Alice_123/sol.cpp", "Bob_456/sol.cpp"]

    def test_rebuild_then_validate_parses_per_student(self, tmp_path):
        from cqc_streamlit_app.utils import _rebuild_zip_from_kept, _validate_submissions_zip

        src = self._make_zip(tmp_path)
        keep = {"Alice_123/sol.cpp", "Bob_456/sol.cpp"}
        out = _rebuild_zip_from_kept(src, keep)
        before = set(glob.glob(os.path.join(tempfile.gettempdir(), "from_zip_*")))
        ok, detail = _validate_submissions_zip(out, keep)
        assert ok is True
        assert detail == "2"  # two student folders survive
        assert set(glob.glob(os.path.join(tempfile.gettempdir(), "from_zip_*"))) == before

    def test_failed_rebuilt_zip_validation_removes_student_archive(self, tmp_path):
        from cqc_streamlit_app.utils import _validate_submissions_zip

        out = tmp_path / "invalid-rebuilt.zip"
        out.write_bytes(b"not a valid zip")
        before = set(glob.glob(os.path.join(tempfile.gettempdir(), "from_zip_*")))

        ok, detail = _validate_submissions_zip(str(out), {"Alice_123/sol.cpp"})

        assert ok is False
        assert detail
        assert not out.exists()
        assert set(glob.glob(os.path.join(tempfile.gettempdir(), "from_zip_*"))) == before

    def test_deselecting_a_student_drops_their_folder(self, tmp_path):
        import zipfile
        from cqc_streamlit_app.utils import _rebuild_zip_from_kept

        src = self._make_zip(tmp_path)
        keep = {"Alice_123/sol.cpp"}  # Bob deselected entirely
        out = _rebuild_zip_from_kept(src, keep)
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
        assert names == ["Alice_123/sol.cpp"]
        assert not any(n.startswith("Bob_456/") for n in names)


@pytest.mark.unit
class TestCodeError:
    """Test the CodeError class."""
    
    def test_code_error_initialization(self):
        """Test creating a CodeError instance."""
        from enum import Enum
        
        class ErrorType(Enum):
            SYNTAX = "Syntax Error"
        
        error = CodeError(
            error_type=ErrorType.SYNTAX,
            error_details="Missing semicolon"
        )
        
        assert error.error_type == ErrorType.SYNTAX
        assert error.error_details == "Missing semicolon"
        assert error.line_numbers_of_errors == []
    
    def test_code_error_with_line_numbers(self):
        """Test CodeError with line numbers."""
        from enum import Enum
        
        class ErrorType(Enum):
            LOGIC = "Logic Error"
        
        error = CodeError(
            error_type=ErrorType.LOGIC,
            error_details="Incorrect condition",
            line_numbers_of_error_holder=[5, 3, 5, 7]
        )
        
        # Should be sorted and unique
        assert error.line_numbers_of_errors == [3, 5, 7]
    
    def test_code_error_str_without_line_numbers(self, mocker):
        """Test string representation without line numbers."""
        from enum import Enum
        import cqc_cpcc.utilities.env_constants as EC
        
        mocker.patch.object(EC, 'SHOW_ERROR_LINE_NUMBERS', False)
        
        class ErrorType(Enum):
            SYNTAX = "Syntax Error"
        
        error = CodeError(
            error_type=ErrorType.SYNTAX,
            error_details="Missing semicolon"
        )
        
        result = str(error)
        assert "Syntax Error" in result
        assert "Missing semicolon" in result
    
    def test_code_error_str_with_line_numbers(self, mocker):
        """Test string representation with line numbers."""
        from enum import Enum
        import cqc_cpcc.utilities.env_constants as EC
        
        mocker.patch.object(EC, 'SHOW_ERROR_LINE_NUMBERS', True)
        
        class ErrorType(Enum):
            SYNTAX = "Syntax Error"
        
        error = CodeError(
            error_type=ErrorType.SYNTAX,
            error_details="Missing semicolon",
            line_numbers_of_error_holder=[5, 10]
        )
        
        result = str(error)
        assert "On Line(s) #: 5, 10" in result


@pytest.mark.unit
class TestErrorHolder:
    """Test the ErrorHolder class."""
    
    def test_get_combined_errors_by_type(self):
        """Test combining errors by type."""
        from enum import Enum
        
        class ErrorType(Enum):
            SYNTAX = "Syntax Error"
            LOGIC = "Logic Error"
        
        error1 = CodeError(
            error_type=ErrorType.SYNTAX,
            error_details="Missing semicolon",
            line_numbers_of_error_holder=[5]
        )
        
        error2 = CodeError(
            error_type=ErrorType.SYNTAX,
            error_details="Missing bracket",
            line_numbers_of_error_holder=[10]
        )
        
        error3 = CodeError(
            error_type=ErrorType.LOGIC,
            error_details="Wrong condition",
            line_numbers_of_error_holder=[15]
        )
        
        holder = ErrorHolder()
        combined = holder.get_combined_errors_by_type([error1, error2, error3])
        
        # Should have 2 combined errors (one for each type)
        assert len(combined) == 2
        
        # Should combine error details
        syntax_errors = [e for e in combined if e.error_type == ErrorType.SYNTAX]
        assert len(syntax_errors) == 1
        assert "Missing semicolon" in syntax_errors[0].error_details
        assert "Missing bracket" in syntax_errors[0].error_details
        
        logic_errors = [e for e in combined if e.error_type == ErrorType.LOGIC]
        assert len(logic_errors) == 1
        assert "Wrong condition" in logic_errors[0].error_details
    
    def test_get_combined_errors_handles_none_line_numbers(self):
        """Test combining errors when some have None line numbers."""
        from enum import Enum
        
        class ErrorType(Enum):
            SYNTAX = "Syntax Error"
        
        error1 = CodeError(
            error_type=ErrorType.SYNTAX,
            error_details="Error 1"
        )
        # Don't set line numbers
        
        error2 = CodeError(
            error_type=ErrorType.SYNTAX,
            error_details="Error 2",
            line_numbers_of_error_holder=[5]
        )
        
        holder = ErrorHolder()
        combined = holder.get_combined_errors_by_type([error1, error2])
        
        assert len(combined) == 1
        # The method combines error details even when line numbers vary
        assert "Error 1" in combined[0].error_details
        assert "Error 2" in combined[0].error_details
    
    def test_get_combined_errors_with_code_error_lines(self):
        """Test combining errors with code error lines."""
        from enum import Enum
        
        class ErrorType(Enum):
            SYNTAX = "Syntax Error"
        
        error1 = CodeError(
            error_type=ErrorType.SYNTAX,
            error_details="Error 1",
            code_error_lines=["line 1", "line 2"]
        )
        
        error2 = CodeError(
            error_type=ErrorType.SYNTAX,
            error_details="Error 2",
            code_error_lines=["line 3"]
        )
        
        holder = ErrorHolder()
        combined = holder.get_combined_errors_by_type([error1, error2])
        
        assert len(combined) == 1
        # Code error lines should be combined (but bug in production means they may not be in line_numbers_of_error_holder)
        assert "Error 1" in combined[0].error_details
        assert "Error 2" in combined[0].error_details


@pytest.mark.unit
class TestGoogleDriveUrlParsing:
    """Test parsing Google Drive URLs."""
    
    def test_parse_google_drive_file_url(self):
        """Test parsing standard Google Drive file URL."""
        from cqc_cpcc.utilities.file_url_utils import parse_google_drive_url

        url = "https://drive.google.com/file/d/1a2b3c4d5e6f7g8h9i/view?usp=sharing"
        file_id = parse_google_drive_url(url)
        assert file_id == "1a2b3c4d5e6f7g8h9i"
    
    def test_parse_google_drive_open_url(self):
        """Test parsing Google Drive open?id= URL."""
        from cqc_cpcc.utilities.file_url_utils import parse_google_drive_url

        url = "https://drive.google.com/open?id=1a2b3c4d5e6f7g8h9i"
        file_id = parse_google_drive_url(url)
        assert file_id == "1a2b3c4d5e6f7g8h9i"
    
    def test_parse_google_drive_uc_url(self):
        """Test parsing Google Drive uc?id= URL."""
        from cqc_cpcc.utilities.file_url_utils import parse_google_drive_url

        url = "https://drive.google.com/uc?id=1a2b3c4d5e6f7g8h9i&export=download"
        file_id = parse_google_drive_url(url)
        assert file_id == "1a2b3c4d5e6f7g8h9i"
    
    def test_parse_non_google_drive_url_returns_none(self):
        """Test that non-Google Drive URLs return None."""
        from cqc_cpcc.utilities.file_url_utils import parse_google_drive_url

        url = "https://example.com/file.pdf"
        file_id = parse_google_drive_url(url)
        assert file_id is None
    
    def test_parse_empty_url_returns_none(self):
        """Test that empty URL returns None."""
        from cqc_cpcc.utilities.file_url_utils import parse_google_drive_url

        file_id = parse_google_drive_url("")
        assert file_id is None
    
    def test_parse_none_url_returns_none(self):
        """Test that None URL returns None."""
        from cqc_cpcc.utilities.file_url_utils import parse_google_drive_url

        file_id = parse_google_drive_url(None)
        assert file_id is None


@pytest.mark.unit
class TestDownloadFileFromUrl:
    """Test downloading files from URLs."""
    
    def test_download_from_direct_url(self, mocker):
        """Test downloading from a direct URL."""
        from cqc_cpcc.utilities.file_url_utils import download_file_from_url

        # Mock httpx client
        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.headers = {
            'content-disposition': 'attachment; filename="test.pdf"',
            'content-type': 'application/pdf'
        }
        mock_response.content = b"PDF content here"
        
        mock_client = mocker.Mock()
        mock_client.__enter__ = mocker.Mock(return_value=mock_client)
        mock_client.__exit__ = mocker.Mock(return_value=None)
        mock_client.get = mocker.Mock(return_value=mock_response)
        
        mocker.patch('httpx.Client', return_value=mock_client)
        
        result = download_file_from_url("https://example.com/test.pdf")
        
        assert result is not None
        filename, temp_path = result
        assert filename == "test.pdf"
        assert temp_path.endswith(".pdf")
        assert os.path.exists(temp_path)
        
        # Cleanup
        os.unlink(temp_path)
    
    def test_download_from_google_drive_url(self, mocker):
        """Test downloading from Google Drive URL."""
        from cqc_cpcc.utilities.file_url_utils import download_file_from_url

        # Mock httpx client
        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.headers = {
            'content-type': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        }
        mock_response.content = b"DOCX content"
        
        mock_client = mocker.Mock()
        mock_client.__enter__ = mocker.Mock(return_value=mock_client)
        mock_client.__exit__ = mocker.Mock(return_value=None)
        mock_client.get = mocker.Mock(return_value=mock_response)
        
        mocker.patch('httpx.Client', return_value=mock_client)
        
        url = "https://drive.google.com/file/d/1a2b3c4d5e6f7g8h9i/view"
        result = download_file_from_url(url, filename_hint="document.docx")
        
        assert result is not None
        filename, temp_path = result
        assert filename == "document.docx" or filename.endswith(".docx")
        assert os.path.exists(temp_path)
        
        # Verify it tried to download from the converted URL
        call_args = mock_client.get.call_args[0]
        assert "drive.google.com/uc?export=download" in call_args[0]
        
        # Cleanup
        os.unlink(temp_path)
    
    def test_download_handles_http_error(self, mocker):
        """Test handling HTTP errors gracefully."""
        from cqc_cpcc.utilities.file_url_utils import download_file_from_url
        import httpx
        
        # Mock httpx client to raise error
        mock_response = mocker.Mock()
        mock_response.status_code = 404
        mock_response.raise_for_status = mocker.Mock(
            side_effect=httpx.HTTPStatusError("Not found", request=mocker.Mock(), response=mock_response)
        )
        
        mock_client = mocker.Mock()
        mock_client.__enter__ = mocker.Mock(return_value=mock_client)
        mock_client.__exit__ = mocker.Mock(return_value=None)
        mock_client.get = mocker.Mock(return_value=mock_response)
        
        mocker.patch('httpx.Client', return_value=mock_client)
        
        result = download_file_from_url("https://example.com/nonexistent.pdf")
        
        assert result is None
    
    def test_download_handles_timeout(self, mocker):
        """Test handling timeout errors."""
        from cqc_cpcc.utilities.file_url_utils import download_file_from_url
        import httpx
        
        # Mock httpx client to raise timeout
        mock_client = mocker.Mock()
        mock_client.__enter__ = mocker.Mock(return_value=mock_client)
        mock_client.__exit__ = mocker.Mock(return_value=None)
        mock_client.get = mocker.Mock(side_effect=httpx.TimeoutException("Timeout"))
        
        mocker.patch('httpx.Client', return_value=mock_client)
        result = download_file_from_url("https://example.com/slow.pdf")
        
        assert result is None
    
    def test_download_infers_extension_from_content_type(self, mocker):
        """Test inferring file extension from content-type header."""
        from cqc_cpcc.utilities.file_url_utils import download_file_from_url

        # Mock httpx client with no filename in headers
        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.headers = {
            'content-type': 'application/pdf'
        }
        mock_response.content = b"PDF content"
        
        mock_client = mocker.Mock()
        mock_client.__enter__ = mocker.Mock(return_value=mock_client)
        mock_client.__exit__ = mocker.Mock(return_value=None)
        mock_client.get = mocker.Mock(return_value=mock_response)
        
        mocker.patch('httpx.Client', return_value=mock_client)
        
        result = download_file_from_url("https://example.com/download", filename_hint="unknown")
        
        assert result is not None
        filename, temp_path = result
        # Should add .pdf extension based on content-type
        assert filename.endswith(".pdf")
        
        # Cleanup
        os.unlink(temp_path)
    
    def test_download_handles_docx_content_type(self, mocker):
        """Test proper MIME type detection for DOCX files."""
        from cqc_cpcc.utilities.file_url_utils import download_file_from_url

        # Mock httpx client with DOCX content-type
        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.headers = {
            'content-type': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        }
        mock_response.content = b"DOCX content"
        
        mock_client = mocker.Mock()
        mock_client.__enter__ = mocker.Mock(return_value=mock_client)
        mock_client.__exit__ = mocker.Mock(return_value=None)
        mock_client.get = mocker.Mock(return_value=mock_response)
        
        mocker.patch('httpx.Client', return_value=mock_client)
        result = download_file_from_url("https://example.com/document")
        
        assert result is not None
        filename, temp_path = result
        # Should add .docx extension based on precise MIME type
        assert filename.endswith(".docx")
        
        # Cleanup
        os.unlink(temp_path)
    
    def test_download_warns_on_unknown_content_type(self, mocker):
        """Test that unknown content-types trigger a warning."""
        from cqc_cpcc.utilities.file_url_utils import download_file_from_url

        # Mock httpx client with unknown content-type
        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.headers = {
            'content-type': 'application/x-custom-type'
        }
        mock_response.content = b"Custom content"
        
        mock_client = mocker.Mock()
        mock_client.__enter__ = mocker.Mock(return_value=mock_client)
        mock_client.__exit__ = mocker.Mock(return_value=None)
        mock_client.get = mocker.Mock(return_value=mock_response)
        
        mocker.patch('httpx.Client', return_value=mock_client)
        mock_warning = mocker.patch('cqc_cpcc.utilities.file_url_utils.logger.warning')

        result = download_file_from_url("https://example.com/custom")
        
        assert result is not None
        # Should have called logger warning about unknown content-type
        mock_warning.assert_called_once()
        assert "Could not determine file extension" in mock_warning.call_args[0][0]

        # Cleanup
        _, temp_path = result
        os.unlink(temp_path)


@pytest.mark.unit
class TestMicrosoftLoginHelpers:
    """Test helper logic used by microsoft_login account path resolution."""

    def test_get_microsoft_account_tile_xpath_contains_both_identifiers(self):
        xpath = _get_microsoft_account_tile_xpath("CQueen", "example@cpcc.edu")
        assert "cqueen" in xpath
        assert "example@cpcc.edu" in xpath
        assert "tilesHolder" in xpath

    def test_resolve_account_path_returns_true_when_expected_prefilled(self, mocker):
        driver = Mock()
        wait = Mock()
        wait_short = Mock()
        wait_probe = Mock()

        def find_elements(_by, value):
            if "tilesHolder" in value:
                return [Mock()]
            return []

        driver.find_elements.side_effect = find_elements
        click_retry = mocker.patch("cqc_cpcc.utilities.utils.click_element_wait_retry")

        result = _resolve_microsoft_account_path(driver, wait, wait_short, wait_probe, "cqueen", "example@cpcc.edu")

        assert result is True
        assert click_retry.call_count == 1
        wait_probe.until.assert_not_called()
        assert "tilesHolder" in click_retry.call_args[0][2]

    def test_resolve_account_path_clears_wrong_prefilled_user(self, mocker):
        driver = Mock()
        wait = Mock()
        wait_short = Mock()
        wait_probe = Mock()
        wait_probe.until.side_effect = [
            TimeoutException("no account tile"),
            Mock(),
        ]
        wait_short.until.return_value = Mock()

        def find_elements(_by, value):
            if value == "//div[@id='displayName']":
                return [Mock()]
            return []

        driver.find_elements.side_effect = find_elements
        click_retry = mocker.patch("cqc_cpcc.utilities.utils.click_element_wait_retry")
        result = _resolve_microsoft_account_path(driver, wait, wait_short, wait_probe, "cqueen", "example@cpcc.edu")

        assert result is False
        assert click_retry.call_count == 2
        assert click_retry.call_args_list[0] == call(
            driver,
            wait_probe,
            "//button[@class='backButton']",
            "Waiting for back button",
        )
        assert click_retry.call_args_list[1] == call(
            driver,
            wait_probe,
            "//div[contains(text(),'Use another')]/parent::div",
            "Waiting for use another account button",
        )

    def test_resolve_account_path_no_preloaded_account_returns_false(self, mocker):
        driver = Mock()
        wait = Mock()
        wait_short = Mock()
        wait_probe = Mock()
        wait_probe.until.side_effect = [
            TimeoutException("no account tile"),
            TimeoutException("no display name"),
            TimeoutException("no use another"),
        ]
        driver.find_elements.return_value = []
        click_retry = mocker.patch("cqc_cpcc.utilities.utils.click_element_wait_retry")

        result = _resolve_microsoft_account_path(driver, wait, wait_short, wait_probe, "cqueen", "example@cpcc.edu")

        assert result is False
        click_retry.assert_not_called()


@pytest.mark.unit
class TestMicrosoftLoginBranchBehavior:
    """Test microsoft_login branch behavior after helper-based refactor."""

    def test_microsoft_login_enters_username_when_not_prefilled(self, mocker):
        driver = Mock()
        driver.current_window_handle = "window-main"
        username_field = Mock()
        password_field = Mock()

        wait_main = Mock()
        wait_short = Mock()
        wait_long = Mock()
        wait_main.until.return_value = True
        wait_short.until.side_effect = [True, True, username_field, password_field]
        wait_long.until.return_value = True

        wait_probe = Mock()
        wait_mfa = Mock()
        # No Microsoft number-matching challenge present (probe times out).
        wait_probe.until.side_effect = TimeoutException("no number matching")
        wait_mfa.until.side_effect = TimeoutException("no number matching")
        mocker.patch("cqc_cpcc.utilities.utils.get_driver_wait", side_effect=[wait_main, wait_short, wait_probe, wait_long, wait_mfa])
        mocker.patch("cqc_cpcc.utilities.utils._resolve_microsoft_account_path", return_value=False)
        click_retry = mocker.patch("cqc_cpcc.utilities.utils.click_element_wait_retry", side_effect=[Mock(), Mock(), Mock()])
        screenshot = mocker.patch("cqc_cpcc.utilities.utils.take_and_show_screenshot")
        mocker.patch.dict(
            os.environ,
            {
                "INSTRUCTOR_USERID": "example",
                "INSTRUCTOR_EMAIL": "example@cpcc.edu",
                "INSTRUCTOR_PASS": "secret-pass",
            },
            clear=False,
        )

        microsoft_login(driver)

        username_field.send_keys.assert_called_once_with("example@cpcc.edu")
        password_field.send_keys.assert_called_once_with("secret-pass")
        assert any("Next" in c.args[2] for c in click_retry.call_args_list)
        screenshot.assert_not_called()
        driver.switch_to.window.assert_called_once_with("window-main")

    def test_microsoft_login_skips_username_when_prefilled(self, mocker):
        driver = Mock()
        driver.current_window_handle = "window-main"
        password_field = Mock()

        wait_main = Mock()
        wait_short = Mock()
        wait_long = Mock()
        wait_main.until.return_value = True
        wait_short.until.side_effect = [True, True, password_field]
        wait_long.until.return_value = True

        wait_probe = Mock()
        wait_mfa = Mock()
        # No Microsoft number-matching challenge present (probe times out).
        wait_probe.until.side_effect = TimeoutException("no number matching")
        wait_mfa.until.side_effect = TimeoutException("no number matching")
        mocker.patch("cqc_cpcc.utilities.utils.get_driver_wait", side_effect=[wait_main, wait_short, wait_probe, wait_long, wait_mfa])
        mocker.patch("cqc_cpcc.utilities.utils._resolve_microsoft_account_path", return_value=True)
        click_retry = mocker.patch("cqc_cpcc.utilities.utils.click_element_wait_retry", side_effect=[Mock(), Mock()])
        mocker.patch("cqc_cpcc.utilities.utils.take_and_show_screenshot")
        mocker.patch.dict(
            os.environ,
            {
                "INSTRUCTOR_USERID": "cqueen",
                "INSTRUCTOR_EMAIL": "example@cpcc.edu",
                "INSTRUCTOR_PASS": "secret-pass",
            },
            clear=False,
        )

        microsoft_login(driver)

        password_field.send_keys.assert_called_once_with("secret-pass")
        assert not any("Next" in c.args[2] for c in click_retry.call_args_list)

    def test_microsoft_login_notifies_mfa_handler_on_number_matching(self, mocker):
        """When a number-matching challenge appears, the MFA handler is invoked."""
        driver = Mock()
        driver.current_window_handle = "window-main"
        password_field = Mock()

        wait_main = Mock()
        wait_short = Mock()
        wait_long = Mock()
        wait_main.until.return_value = True
        wait_short.until.side_effect = [True, True, password_field]
        wait_long.until.return_value = True

        wait_probe = Mock()
        wait_mfa = Mock()
        # Number-matching challenge IS present (detection succeeds).
        wait_probe.until.return_value = True
        wait_mfa.until.return_value = True
        mocker.patch("cqc_cpcc.utilities.utils.get_driver_wait", side_effect=[wait_main, wait_short, wait_probe, wait_long, wait_mfa])
        mocker.patch("cqc_cpcc.utilities.utils._resolve_microsoft_account_path", return_value=True)
        mocker.patch("cqc_cpcc.utilities.utils.click_element_wait_retry", side_effect=[Mock(), Mock()])
        mocker.patch("cqc_cpcc.utilities.utils._mfa_settle_before_capture")  # no real sleep
        mocker.patch("cqc_cpcc.utilities.utils._wait_for_mfa_approval")  # no real polling
        driver.find_elements.return_value = []  # prompt cleared after approval
        captured = mocker.patch(
            "cqc_cpcc.utilities.selenium_util.capture_mfa_challenge",
            return_value=Mock(number="42", message=""),
        )
        mocker.patch.dict(
            os.environ,
            {
                "INSTRUCTOR_USERID": "cqueen",
                "INSTRUCTOR_EMAIL": "example@cpcc.edu",
                "INSTRUCTOR_PASS": "secret-pass",
            },
            clear=False,
        )

        handler = Mock()
        microsoft_login(driver, mfa_handler=handler)

        captured.assert_called_once()
        handler.on_challenge.assert_called_once()
        handler.on_resolved.assert_called_once()

    def test_microsoft_login_completes_when_stay_signed_in_prompt_absent(self, mocker):
        """KMSI 'Stay signed in?' may be skipped — login must not hang/raise."""
        driver = Mock()
        driver.current_window_handle = "window-main"
        password_field = Mock()

        wait_main = Mock()
        wait_short = Mock()
        wait_long = Mock()
        wait_main.until.return_value = True
        wait_short.until.side_effect = [True, True, password_field]
        wait_long.until.return_value = True

        wait_probe = Mock()
        wait_mfa = Mock()
        wait_probe.until.side_effect = TimeoutException("no number matching")
        wait_mfa.until.side_effect = TimeoutException("no number matching")
        mocker.patch("cqc_cpcc.utilities.utils.get_driver_wait", side_effect=[wait_main, wait_short, wait_probe, wait_long, wait_mfa])
        mocker.patch("cqc_cpcc.utilities.utils._resolve_microsoft_account_path", return_value=True)
        # KMSI prompt absent: the 'No' button is never present.
        driver.find_elements.return_value = []
        mocker.patch("cqc_cpcc.utilities.utils.KMSI_PROMPT_TIMEOUT_SECONDS", 0)
        # Only the Sign-in click happens (no KMSI click).
        click_retry = mocker.patch(
            "cqc_cpcc.utilities.utils.click_element_wait_retry",
            side_effect=[Mock()],
        )
        mocker.patch.dict(
            os.environ,
            {
                "INSTRUCTOR_USERID": "cqueen",
                "INSTRUCTOR_EMAIL": "example@cpcc.edu",
                "INSTRUCTOR_PASS": "secret-pass",
            },
            clear=False,
        )

        # Should not raise despite the missing KMSI prompt.
        microsoft_login(driver)

        driver.switch_to.window.assert_called_once_with("window-main")
        assert click_retry.call_count == 1  # only the Sign-in click

    def test_microsoft_login_waits_for_mfa_when_form_is_skipped(self, mocker):
        """Microsoft can open on the MFA challenge (no loginHeader): wait for approval, do not time out."""
        driver = Mock()
        driver.current_window_handle = "window-main"

        wait_main = Mock()
        wait_short = Mock()
        wait_long = Mock()
        wait_main.until.return_value = True
        # title check, then the form-or-MFA wait reports "mfa"
        wait_short.until.side_effect = [True, "mfa"]
        wait_long.until.return_value = True
        wait_probe = Mock()
        wait_mfa = Mock()
        wait_mfa.until.return_value = True
        mocker.patch("cqc_cpcc.utilities.utils.get_driver_wait", side_effect=[wait_main, wait_short, wait_probe, wait_long, wait_mfa])
        submit = mocker.patch("cqc_cpcc.utilities.utils._submit_microsoft_credentials")
        mocker.patch("cqc_cpcc.utilities.utils._mfa_settle_before_capture")
        approval = mocker.patch("cqc_cpcc.utilities.utils._wait_for_mfa_approval")
        mocker.patch(
            "cqc_cpcc.utilities.selenium_util.capture_mfa_challenge",
            return_value=Mock(number="42", message=""),
        )
        mocker.patch("cqc_cpcc.utilities.utils.KMSI_PROMPT_TIMEOUT_SECONDS", 0)
        driver.find_elements.return_value = []
        mocker.patch.dict(
            os.environ,
            {"INSTRUCTOR_USERID": "example", "INSTRUCTOR_PASS": os.urandom(8).hex()},  # never a real credential
            clear=False,
        )

        handler = Mock()
        microsoft_login(driver, mfa_handler=handler)

        submit.assert_not_called()  # no username/password entry on the MFA page
        approval.assert_called_once()
        handler.on_challenge.assert_called_once()
        handler.on_resolved.assert_called_once()

    def test_microsoft_login_raises_when_mfa_is_not_approved(self, mocker):
        """The approval wait returns quietly on timeout; the login must then fail, not report success."""
        driver = Mock()
        driver.current_window_handle = "window-main"
        wait_main, wait_short, wait_long, wait_probe, wait_mfa = Mock(), Mock(), Mock(), Mock(), Mock()
        wait_short.until.side_effect = [True, "mfa"]
        wait_mfa.until.return_value = True
        mocker.patch("cqc_cpcc.utilities.utils.get_driver_wait", side_effect=[wait_main, wait_short, wait_probe, wait_long, wait_mfa])
        mocker.patch("cqc_cpcc.utilities.utils._submit_microsoft_credentials")
        mocker.patch("cqc_cpcc.utilities.utils._mfa_settle_before_capture")
        mocker.patch("cqc_cpcc.utilities.utils._wait_for_mfa_approval")  # returns, number still shown
        mocker.patch(
            "cqc_cpcc.utilities.selenium_util.capture_mfa_challenge",
            return_value=Mock(number="42", message=""),
        )
        driver.find_elements.return_value = [object()]  # the number is still on screen
        mocker.patch.dict(
            os.environ,
            {"INSTRUCTOR_USERID": "example", "INSTRUCTOR_PASS": os.urandom(8).hex()},  # never a real credential
            clear=False,
        )

        handler = Mock()
        with pytest.raises(TimeoutException, match="MFA was not approved"):
            microsoft_login(driver, mfa_handler=handler)

        handler.on_resolved.assert_not_called()

    def test_microsoft_form_or_mfa_detects_each_page(self):
        from cqc_cpcc.utilities.utils import _microsoft_form_or_mfa

        driver = Mock()
        driver.find_elements.side_effect = lambda by, xpath: [object()] if "loginHeader" in xpath else []
        assert _microsoft_form_or_mfa(driver) == "form"

        driver.find_elements.side_effect = lambda by, xpath: [object()] if "idRichContext" in xpath else []
        assert _microsoft_form_or_mfa(driver) == "mfa"

        driver.find_elements.side_effect = lambda by, xpath: []
        assert _microsoft_form_or_mfa(driver) is False


@pytest.mark.unit
class TestReadablePathConfinement:
    """read_file's path is always user-influenced, so it is confined before use.

    Uploads land in the temp directory under names the app did not choose, and ZIP
    extraction writes there under names taken from the archive. A "../" in one of
    those names is how "read the student's submission" becomes "read anything the
    process can reach" -- and whatever is read goes straight into an LLM prompt or a
    feedback document.
    """

    @staticmethod
    def _sandbox(tmp_path, monkeypatch):
        """Make tmp_path/allowed the ONLY root, so tmp_path/outside really is outside.

        pytest's own tmp_path lives under the real temp directory, so a sibling of it
        would still be allowed; the roots have to be narrowed for the negative cases
        to mean anything.
        """
        allowed = tmp_path / "allowed"
        outside = tmp_path / "outside"
        allowed.mkdir()
        outside.mkdir()
        monkeypatch.setattr("tempfile.gettempdir", lambda: str(allowed))
        monkeypatch.setattr(os, "getcwd", lambda: str(allowed))
        monkeypatch.delenv("READABLE_FILE_ROOTS", raising=False)
        return allowed, outside

    def test_a_file_in_the_temp_directory_is_allowed(self, tmp_path):
        from cqc_cpcc.utilities.utils import is_within_readable_roots

        target = tmp_path / "submission.java"
        target.write_text("class Main {}")

        assert is_within_readable_roots(os.path.realpath(str(target))) is True

    def test_a_file_in_the_working_directory_is_allowed(self):
        from cqc_cpcc.utilities.utils import is_within_readable_roots

        readme = os.path.realpath(os.path.join(os.getcwd(), "README.md"))

        assert is_within_readable_roots(readme) is True

    def test_an_absolute_path_outside_every_root_is_refused(self):
        from cqc_cpcc.utilities.utils import is_within_readable_roots

        assert is_within_readable_roots("/etc/passwd") is False

    def test_a_root_itself_is_allowed(self, tmp_path, monkeypatch):
        from cqc_cpcc.utilities.utils import is_within_readable_roots

        allowed, _ = self._sandbox(tmp_path, monkeypatch)

        assert is_within_readable_roots(os.path.realpath(str(allowed))) is True

    def test_a_sibling_directory_with_a_shared_prefix_is_not_inside(
        self, tmp_path, monkeypatch
    ):
        """"/tmp/allowed_evil" must not pass as being inside "/tmp/allowed"."""
        from cqc_cpcc.utilities.utils import is_within_readable_roots

        allowed, _ = self._sandbox(tmp_path, monkeypatch)
        sibling = str(allowed) + "_evil"

        assert is_within_readable_roots(sibling) is False

    def test_an_extra_root_can_be_configured(self, tmp_path, monkeypatch):
        """The escape hatch for an instructor keeping submissions elsewhere."""
        from cqc_cpcc.utilities.utils import is_within_readable_roots

        _, outside = self._sandbox(tmp_path, monkeypatch)
        target = os.path.realpath(str(outside / "instructions.txt"))

        assert is_within_readable_roots(target) is False

        monkeypatch.setenv("READABLE_FILE_ROOTS", str(outside))
        assert is_within_readable_roots(target) is True

    def test_several_configured_roots_are_all_honoured(self, tmp_path, monkeypatch):
        from cqc_cpcc.utilities.utils import is_within_readable_roots

        _, outside = self._sandbox(tmp_path, monkeypatch)
        second = tmp_path / "second"
        second.mkdir()

        monkeypatch.setenv(
            "READABLE_FILE_ROOTS", os.pathsep.join([str(outside), str(second)])
        )

        assert is_within_readable_roots(os.path.realpath(str(second))) is True
        assert is_within_readable_roots(os.path.realpath(str(outside))) is True

    def test_read_file_refuses_an_out_of_root_path(self):
        from cqc_cpcc.utilities.utils import read_file

        with pytest.raises(ValueError, match="Refusing to read"):
            read_file("/etc/passwd")

    def test_read_file_refuses_a_traversal_escape(self, tmp_path):
        """The classic crafted-filename case: ../../.. out of the temp directory."""
        from cqc_cpcc.utilities.utils import read_file

        # Enough ".." to reach the filesystem root however deep tmp_path is (pytest-xdist
        # nests it one level deeper); extra ".." at the root stay at the root.
        escape = os.path.join(str(tmp_path), *([".."] * 16), "etc", "passwd")

        with pytest.raises(ValueError, match="Refusing to read"):
            read_file(escape)

    def test_read_file_refuses_a_symlink_pointing_outside(self, tmp_path, monkeypatch):
        """This is why the path is resolved BEFORE the containment check.

        A check on the unresolved string would see a path inside the temp directory
        and let the read through to wherever the link actually points.
        """
        from cqc_cpcc.utilities.utils import read_file

        allowed, outside = self._sandbox(tmp_path, monkeypatch)
        target = outside / "secret.txt"
        target.write_text("secret")
        link = allowed / "looks_local.txt"
        try:
            os.symlink(str(target), str(link))
        except OSError:  # pragma: no cover - symlinks unavailable on this platform
            pytest.skip("symlinks not permitted here")

        read_file.cache_clear()
        with pytest.raises(ValueError, match="Refusing to read"):
            read_file(str(link))

    def test_read_file_refuses_an_empty_path(self):
        from cqc_cpcc.utilities.utils import read_file

        with pytest.raises(ValueError, match="No file path"):
            read_file("")

    def test_a_legitimate_file_still_reads(self, tmp_path):
        """The barrier must not break the normal case."""
        from cqc_cpcc.utilities.utils import read_file

        target = tmp_path / "submission.txt"
        target.write_text("hello")

        read_file.cache_clear()
        assert read_file(str(target)) == "hello"
