from pathlib import Path
from tempfile import TemporaryDirectory

from parsing.python_ast import parse_python_file


def test_async_nested_and_unicode_symbol_spans():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        path = root / "example.py"
        path.write_text(
            "class Example:\n"
            "    async def refresh(𝕏=None):\n"
            "        return await self.decode()\n"
            "\n"
            "def outer():\n"
            "    def inner():\n"
            "        return 1\n"
            "    return inner()\n",
            encoding="utf-8",
        )

        parsed = parse_python_file(path, root)
        names = {symbol.qualified_name for symbol in parsed.symbols}
        assert "Example" in names
        assert "Example.refresh" in names
        assert "outer" in names
        assert "outer.inner" in names
        assert parsed.symbols[1].start_line == 2
        assert parsed.calls
