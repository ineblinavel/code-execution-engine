"""Registry describing how each supported language is built and executed."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    name: str
    source_file: str
    # Path (relative to the workspace) of the file that gets executed.
    program_file: str
    compile_argv: tuple[str, ...] | None = None
    interpreter: str | None = None

    @property
    def is_compiled(self) -> bool:
        return self.compile_argv is not None


LANGUAGES: dict[str, Language] = {
    "cpp": Language(
        name="cpp",
        source_file="main.cpp",
        program_file="main",
        compile_argv=("g++", "-O2", "-std=c++17", "main.cpp", "-o", "main"),
    ),
    "python": Language(
        name="python",
        source_file="main.py",
        program_file="main.py",
        interpreter="python3",
    ),
}


class UnsupportedLanguageError(ValueError):
    pass


def get_language(name: str) -> Language:
    try:
        return LANGUAGES[name]
    except KeyError:
        raise UnsupportedLanguageError(name) from None
