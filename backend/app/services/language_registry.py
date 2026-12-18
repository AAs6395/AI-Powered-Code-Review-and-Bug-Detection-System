"""Extensible programming language registry and capability matrix."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class LanguageCapability:
    """Describes supported parsing, static analysis, and test generation capabilities."""

    language: str
    display_name: str
    extensions: tuple[str, ...]
    status: str  # "supported" | "planned"
    parser_backend: str
    static_tools: list[str] = field(default_factory=list)
    test_framework: str | None = None
    features: dict[str, bool] = field(default_factory=dict)


LANGUAGE_REGISTRY: dict[str, LanguageCapability] = {
    "python": LanguageCapability(
        language="python",
        display_name="Python",
        extensions=(".py",),
        status="supported",
        parser_backend="Python AST + tree-sitter-python",
        static_tools=["Ruff", "Bandit", "Radon", "Semgrep-compatible Pattern Rules", "Python AST"],
        test_framework="pytest",
        features={
            "ast_chunking": True,
            "syntax_check": True,
            "linting": True,
            "security_scan": True,
            "complexity_metrics": True,
            "duplicate_detection": True,
            "hybrid_rag": True,
            "test_generation": True,
        },
    ),
    "javascript": LanguageCapability(
        language="javascript",
        display_name="JavaScript",
        extensions=(".js", ".jsx", ".mjs", ".cjs"),
        status="supported",
        parser_backend="tree-sitter-javascript",
        static_tools=["ESLint", "Tree-sitter Structural Analyzer", "Semgrep-compatible Pattern Rules"],
        test_framework="vitest",
        features={
            "ast_chunking": True,
            "syntax_check": True,
            "linting": True,
            "security_scan": True,
            "complexity_metrics": True,
            "duplicate_detection": True,
            "hybrid_rag": True,
            "test_generation": True,
        },
    ),
    "typescript": LanguageCapability(
        language="typescript",
        display_name="TypeScript",
        extensions=(".ts", ".tsx"),
        status="supported",
        parser_backend="tree-sitter-typescript",
        static_tools=["ESLint", "Tree-sitter Structural Analyzer", "Semgrep-compatible Pattern Rules"],
        test_framework="vitest",
        features={
            "ast_chunking": True,
            "syntax_check": True,
            "linting": True,
            "security_scan": True,
            "complexity_metrics": True,
            "duplicate_detection": True,
            "hybrid_rag": True,
            "test_generation": True,
        },
    ),
    "java": LanguageCapability(
        language="java",
        display_name="Java",
        extensions=(".java",),
        status="planned",
        parser_backend="tree-sitter-java (extensible plugin hook)",
        static_tools=["SpotBugs (planned)", "Checkstyle (planned)"],
        test_framework="junit5",
        features={
            "ast_chunking": False,
            "syntax_check": False,
            "linting": False,
            "security_scan": False,
            "complexity_metrics": False,
            "duplicate_detection": False,
            "hybrid_rag": False,
            "test_generation": False,
        },
    ),
    "cpp": LanguageCapability(
        language="cpp",
        display_name="C++",
        extensions=(".cpp", ".cc", ".cxx", ".hpp", ".h"),
        status="planned",
        parser_backend="tree-sitter-cpp (extensible plugin hook)",
        static_tools=["clang-tidy (planned)", "cppcheck (planned)"],
        test_framework="googletest",
        features={
            "ast_chunking": False,
            "syntax_check": False,
            "linting": False,
            "security_scan": False,
            "complexity_metrics": False,
            "duplicate_detection": False,
            "hybrid_rag": False,
            "test_generation": False,
        },
    ),
}

_EXT_TO_LANG: dict[str, str] = {}
for lang_key, cap in LANGUAGE_REGISTRY.items():
    if cap.status == "supported":
        for ext in cap.extensions:
            _EXT_TO_LANG[ext] = lang_key


def detect_language(file_path: str) -> str | None:
    """Return supported language identifier for a file path, or None if unsupported."""
    lower = file_path.lower()
    for ext, lang in _EXT_TO_LANG.items():
        if lower.endswith(ext):
            return lang
    return None


def get_language_matrix() -> list[dict]:
    """Return serializable capability matrix for all registered languages."""
    return [
        {
            "language": cap.language,
            "display_name": cap.display_name,
            "extensions": list(cap.extensions),
            "status": cap.status,
            "parser_backend": cap.parser_backend,
            "static_tools": cap.static_tools,
            "test_framework": cap.test_framework,
            "features": cap.features,
        }
        for cap in LANGUAGE_REGISTRY.values()
    ]
