def symbol_excerpt(source: str, start_line: int, end_line: int) -> str:
    lines = source.splitlines()
    return "\n".join(lines[max(0, start_line - 1):min(len(lines), end_line)])
