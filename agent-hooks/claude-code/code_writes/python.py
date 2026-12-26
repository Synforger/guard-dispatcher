"""The parts of Python code that can name a file the code writes: area-guard.py's named() finds the
paths in what this returns (code_paths) instead of in the whole code.

The code is read as a syntax tree. What a call writes is its target: the file of an `open` in a
writing mode, the receiver of a method that writes the file it names (`Path.write_text`), and
every argument of a call this module does not know (`shutil.copy`, `subprocess.run`, a library's
`save`), since such a call may write whatever it is given. A call known to only read or to turn
values into other values (`os.path.relpath`, a string's methods, `Path.read_text`, `print`) has no
target: a path handed to it is text. A name is followed back to every value assigned to it (and a
local function's parameters to the arguments of its calls), so `p = Path("a"); p.write_text(x)`
gives the source of `p` and of `Path("a")`. Code that does not parse gives itself whole.

Calls that only make a value or run code of the file are no target either: making a value of a class the
file defines whose making runs no code of its own (a dataclass), calling a parameter that every call of
its function hands a function of the file (what that function writes is in its own body), and a
`replace` of a string or a date (a path's `replace` writes the file it names). A `copy` is a mapping's or
a sequence's unless its receiver can be read as a path: a path's `copy`, `copy_into`, `move` and
`move_into` write where they are given, and a move writes the path it takes away too. Nor is a call that runs a
lambda whose body only reads (called where it is written, by the one name it is given, or by `map` or
`filter`): each call in the body is pure, a pure method or an `open` that reads.

A call runs a lambda or a function of the file handed to it on values the reading does not bind to its
parameters (`sorted(files, key=lambda p: os.remove(p))`, `functools.reduce`, `list.sort`): when that one
makes a call known to write, what else the call is handed, and the receiver of a method, are targets too.

A name is read by what it stands for only while nothing rebinds it: a name the code loops over, takes
as a parameter or binds twice is a call this module does not know. A name one plain assignment alone
binds stands for what it is given (`esc = html.escape` is `html.escape`; `print = shutil.copy` is
`shutil.copy`, which this module does not know).
Code that hands on, other than by calling it, something of a module this module does not know as pure
(`key=shutil.copy`, `f = os.system`, `o = os`) or a method that writes its receiver (`key=p.write_text`)
gives itself whole too: a known call may call what it is handed.

A file of code is handed words by the command that runs it. `written_with_arguments` reads it with
those words as `sys.argv`: `sys.argv[n]` is the n-th word, as a string, wherever the code takes it. A name
a tuple of names takes from them (`_, rec, out = sys.argv`) stands for the word at its place, and so does an
option of an `argparse` parser built the plain way (`args.out`, `vars(args)["out"]`; see `_Arguments`), so
what the code writes through is the word it stands for and a word it only reads is none of its targets. An
option of `type=str` (or no type) is the word as text; one of `type=pathlib.Path` is the path made of it, so
its `replace` moves that file. Code that may change `sys.argv` before it takes them (binds it again, changes a
part of it, hands it on) is read with no word at any place. Code that takes them another way (a name that
takes the rest of them, `parse_known_args`, a parser it hands on, a loop over `sys.argv`) and writes where it
cannot be told from the code alone is taken to write every word.

The same reading tells outgoing.py whether code reaches past this machine (stays_here): code whose
every call is known as above holds its URLs as text and sends nothing.
"""

from __future__ import annotations

import argparse
import ast
import copy
import functools
import importlib
import posixpath
import re
import shlex
import sys
import types
import typing
import warnings
from collections.abc import Callable, Iterator

import text_reads
from programs import registry
from syntax_trees import own_tree, parsed, walked, walked_of

#: Standard modules whose import runs nothing but the module itself. Importing one names no function as
#: known: a module is not pure as a whole, since a function that runs a command
#: (`uuid._get_command_stdout`), evaluates a string (`typing.get_type_hints`) or takes an attribute by
#: its name (`operator.attrgetter`) sits beside the pure ones. Only PURE_FUNCTIONS are known.
LOCAL_MODULES = ("os", "posixpath", "sys", "io", "codecs", "pathlib", "shutil", "tempfile", "__future__", "re",
                 "fnmatch", "glob", "json", "shlex", "urllib.parse", "html", "textwrap", "string", "math",
                 "datetime", "time", "hashlib", "base64", "collections", "itertools", "functools", "difflib",
                 "unicodedata", "operator", "statistics", "decimal", "fractions", "uuid", "typing",
                 "dataclasses", "enum", "copy", "pprint", "csv")
#: The path functions of `os.path`, which _canonical names `posixpath`.
_PATH_FUNCTIONS = ("join", "basename", "dirname", "exists", "lexists", "isfile", "isdir", "islink", "isabs", "abspath",
                   "realpath", "relpath", "normpath", "expanduser", "expandvars", "splitext", "split", "getsize",
                   "getmtime", "commonpath", "commonprefix", "samefile")
#: The functions of the standard modules that write no file they are handed a path for and run no
#: command or code, by module. No name that starts with `_` is listed.
_MODULE_FUNCTIONS = {
    "re": ("compile", "match", "search", "fullmatch", "sub", "subn", "split", "findall", "finditer", "escape"),
    "fnmatch": ("fnmatch", "fnmatchcase", "filter", "translate"),
    "glob": ("glob", "iglob", "escape"),
    "json": ("dumps", "loads", "dump", "load"),
    "shlex": ("split", "quote", "join", "shlex"),
    "dataclasses": ("dataclass", "field", "asdict", "astuple", "fields", "is_dataclass"),
    "urllib.parse": ("quote", "quote_plus", "unquote", "unquote_plus", "urlparse", "urlsplit", "urlunparse",
                     "urlunsplit", "urlencode", "urljoin", "urldefrag", "parse_qs", "parse_qsl"),
    "html": ("escape", "unescape"),
    "textwrap": ("dedent", "indent", "wrap", "fill", "shorten"),
    "string": ("capwords", "Template"),
    "math": ("floor", "ceil", "sqrt", "log", "log2", "log10", "exp", "fabs", "isclose", "isnan", "isinf", "gcd",
             "prod", "fsum"),
    "datetime": ("datetime", "date", "time", "timedelta", "timezone", "datetime.now", "datetime.utcnow",
                 "datetime.fromisoformat", "datetime.fromtimestamp", "datetime.strptime", "date.today",
                 "date.fromisoformat"),
    "time": ("time", "monotonic", "perf_counter", "strftime", "localtime", "gmtime", "sleep"),
    "hashlib": ("sha256", "sha1", "sha512", "md5"),
    "base64": ("b64encode", "b64decode", "urlsafe_b64encode", "urlsafe_b64decode"),
    "collections": ("Counter", "OrderedDict", "defaultdict", "deque"),
    "itertools": ("chain", "chain.from_iterable", "islice", "groupby", "product", "permutations", "combinations",
                  "count", "repeat", "zip_longest", "accumulate"),
    "functools": ("reduce", "cmp_to_key"),
    "operator": ("itemgetter",),
    "difflib": ("unified_diff", "ndiff", "SequenceMatcher", "get_close_matches"),
    "unicodedata": ("normalize", "category", "east_asian_width"),
    "statistics": ("mean", "median", "stdev", "pstdev", "variance"),
    "decimal": ("Decimal",),
    "fractions": ("Fraction",),
    "uuid": ("uuid4", "UUID"),
    "copy": ("copy", "deepcopy"),
    "pprint": ("pprint", "pformat"),
    "csv": ("reader", "writer", "DictReader", "DictWriter"),
    "io": ("StringIO", "BytesIO"),
}
#: The built-in exceptions: making one only makes the value a `raise` throws.
_EXCEPTIONS = ("BaseException", "Exception", "SystemExit", "KeyboardInterrupt", "ArithmeticError", "AssertionError",
               "AttributeError", "EOFError", "FileExistsError", "FileNotFoundError", "ImportError", "IndexError",
               "IsADirectoryError", "KeyError", "LookupError", "NotADirectoryError", "NotImplementedError",
               "OSError", "PermissionError", "RuntimeError", "StopIteration", "TimeoutError", "TypeError",
               "UnicodeDecodeError", "UnicodeEncodeError", "ValueError", "ZeroDivisionError")
#: Functions that write no file they are handed a path for and run no command or code, by the name
#: _canonical gives them.
PURE_FUNCTIONS = frozenset({
    *_EXCEPTIONS,
    *(f"{module}.{function}" for module in ("os.path", "posixpath") for function in _PATH_FUNCTIONS),
    *(f"{module}.{function}" for module, functions in _MODULE_FUNCTIONS.items() for function in functions),
    "print", "len", "str", "repr", "format", "int", "float", "bool", "list", "tuple", "dict", "set",
    "frozenset", "sorted", "reversed", "enumerate", "zip", "min", "max", "sum", "any", "all", "isinstance",
    "issubclass", "abs", "round", "range", "chr", "ord", "hex", "oct", "bin", "id", "hash", "type", "iter",
    "next", "divmod", "pow", "callable", "bytes", "bytearray",
    "pathlib.Path", "pathlib.PurePath", "pathlib.PosixPath", "pathlib.PurePosixPath",
    "os.getcwd", "os.listdir", "os.scandir", "os.walk", "os.stat", "os.lstat", "os.readlink", "os.getenv", "os.fspath",
    "os.fsdecode", "os.fsencode", "os.environ.get", "os.access", "os.cpu_count", "os.getpid", "sys.exit",
})
#: Calls that only tell where a relative or home-relative name lands (`Path.home()`, `Path.cwd()`): they send nothing
#: and write nothing, so code that makes them stays on this machine (`reaches_out`). They are not PURE_FUNCTIONS:
#: a value made of one is a path under the home or the working folder, so its strings are pieces, not names
#: (`_known_strings`).
BASE_FOLDERS = frozenset({"pathlib.Path.home", "pathlib.Path.cwd"})
#: Values of `os` and `sys` the code may use: data (also the interpreter's path, `sys.executable`) and the standard
#: streams, whose pure methods are pure (`sys.stdout.write`, `sys.path.insert`). The rest of `sys` is the
#: interpreter's machinery.
MODULE_VALUES = frozenset({
    "os.environ", "os.sep", "os.linesep", "os.pathsep", "os.curdir", "os.pardir", "os.name",
    "sys.argv", "sys.stdin", "sys.stdout", "sys.stderr", "sys.platform", "sys.version", "sys.version_info",
    "sys.maxsize", "sys.byteorder", "sys.path", "sys.executable",
    "math.pi", "math.e", "math.tau", "math.inf", "math.nan", "datetime.timezone.utc",
    *(f"string.{name}" for name in ("ascii_letters", "ascii_lowercase", "ascii_uppercase", "digits", "hexdigits",
                                    "octdigits", "punctuation", "whitespace", "printable")),
    *(f"typing.{name}" for name in ("Any", "Optional", "Union", "List", "Dict", "Tuple", "Set", "FrozenSet",
                                    "Iterable", "Iterator", "Callable", "Sequence", "Mapping", "Literal")),
    "typing.NamedTuple", "enum.Enum", "enum.IntEnum",
    *(f"collections.abc.{name}" for name in ("Iterable", "Iterator", "Callable", "Sequence", "Mapping",
                                             "MutableMapping", "MutableSequence", "Set", "Collection", "Generator")),
})
#: What hands a program text it did not hold when it was written: the environment, standard input,
#: and (by method name) what a file or a stream holds.
READ_IN_VALUES = frozenset({"os.environ", "sys.stdin", "sys.argv"})
READ_IN_CALLS = frozenset({"os.getenv", "input"})
READ_IN_METHODS = frozenset({"read", "read_text", "read_bytes", "readline", "readlines", "get_text"})
#: Calls that write through a file descriptor, where no file is named at the write, and calls that
#: bring in or run code by a name the code builds: what they do is not in the code that was read.
BEYOND_THE_CODE_CALLS = frozenset({"os.open", "os.write", "__import__", "importlib.import_module",
                                   "runpy.run_path", "runpy.run_module", "exec", "eval"})
#: Builtins that call the function they are handed first, on what follows it, and write nothing of their own.
APPLIERS = frozenset({"map", "filter"})
#: Methods that write no file: a string's, a mapping's or a sequence's, a path's that read, a match's,
#: an open file's (what it writes was opened for writing, which the `open` already gives).
PURE_METHODS = frozenset({
    "replace", "split", "rsplit", "join", "strip", "lstrip", "rstrip", "startswith", "endswith", "format",
    "format_map", "lower", "upper", "encode", "decode", "splitlines", "partition", "rpartition", "find",
    "rfind", "index", "rindex", "count", "removeprefix", "removesuffix", "zfill", "title", "casefold",
    "center", "ljust", "rjust", "expandtabs", "translate", "maketrans", "capitalize", "swapcase",
    "get", "items", "keys", "values", "copy", "pop", "popitem", "sort", "reverse", "clear",
    "group", "groups", "groupdict", "span", "start", "end", "search", "match", "fullmatch", "findall",
    "finditer", "sub", "subn",
    "read", "readline", "readlines", "write", "writelines", "close", "flush", "seek", "tell", "fileno",
    "read_text", "read_bytes", "exists", "resolve", "absolute", "expanduser", "relative_to", "with_name",
    "with_suffix", "with_stem", "joinpath", "glob", "rglob", "iterdir", "stat", "lstat", "samefile",
    "as_posix", "as_uri", "owner", "is_relative_to",
    "hexdigest", "digest", "isoformat", "strftime", "timestamp",
    # what a text answers (`isdigit`, `isalpha`; a path's `is_file` is read by its `is_`) and what a set answers or
    # makes another of (`isdisjoint`, `issubset`, `union`: the methods of `frozenset`, which change nothing)
    *(name for name in dir(str) if name.startswith("is")),
    *(name for name in dir(frozenset) if not name.startswith("_")),
})
#: The methods of a `pathlib.Path` that write where they are given: a copy, and a move, which also takes the
#: path itself away. A mapping's and a sequence's `copy` share the name, so these are read as writing only on a
#: receiver that can be read as a path (`_Reader._is_path`). `_PATH_TARGET_KEYWORDS` name where they go.
PATH_MOVES = frozenset({"move", "move_into"})
PATH_TRANSFERS = PATH_MOVES | {"copy", "copy_into"}
_PATH_TARGET_KEYWORDS = ("target", "target_dir")
#: The classes of pathlib that have those methods (a pure path has none), and their methods that give one.
PATH_CLASSES = frozenset({"pathlib.Path", "pathlib.PosixPath", "Path", "PosixPath"})
_PATH_CLASS_MAKERS = frozenset({"home", "cwd", "from_uri"})
#: The methods of a path that give a path, or paths, and its attributes that do.
_PATH_STEPS = PATH_TRANSFERS | {"with_name", "with_suffix", "with_stem", "with_segments", "joinpath", "resolve",
                             "absolute", "expanduser", "relative_to", "readlink", "rename", "replace", "glob",
                             "rglob", "iterdir"}
_PATH_PARTS = ("parent", "parents")
#: Builtins that give back what they are handed, or one of it.
_KEEPS_PATHS = frozenset({"sorted", "list", "tuple", "set", "reversed", "iter", "next", "min", "max"})
#: Methods that take their arguments into the receiver: the receiver holds what they name.
GROWS = frozenset({"append", "extend", "add", "insert", "update", "setdefault", "appendleft"})
#: The decorators of a method that change only how it is called.
_PLAIN_METHOD_DECORATORS = frozenset({"property", "staticmethod", "classmethod"})
#: The methods that ask a string how it begins or ends.
_TESTS = frozenset({"startswith", "endswith"})
#: The methods of a logger that only hand a record to its handlers or set its level.
_LOGGER_METHODS = frozenset({"debug", "info", "warning", "warn", "error", "exception", "critical", "log", "setLevel",
                             "isEnabledFor"})
#: The options of `logging.basicConfig` that bring no handler and no stream of the code's own.
_PLAIN_LOGGING = frozenset({"level", "format", "datefmt", "style", "force", "encoding", "errors", "filename",
                            "filemode"})
#: The builtins that make text or a number of the value they are handed: they neither call it nor keep it.
_VALUE_BUILTINS = frozenset({"print", "str", "repr", "int", "float", "len", "bool", "format"})
#: The builtins through which a name is read by its spelling, where the tree shows no read of it.
_NAME_REACHERS = frozenset({"locals", "globals", "vars", "eval", "exec"})
#: The calls that give the path they are handed, spelled another way, and the methods of a path that give it.
_SPELLING_CALLS = frozenset({"str", "os.fspath", "posixpath.expanduser"})
_SAME_PATH = frozenset({"expanduser", "resolve", "absolute", "as_posix"})
#: The calls that make a path of the one string they are given (`Path("out.json")`).
PATH_MAKERS = frozenset({"pathlib.Path", "pathlib.PurePath", "pathlib.PosixPath", "pathlib.PurePosixPath",
                         "Path", "PurePath", "PosixPath", "PurePosixPath"})
#: The letters of a mode that writes a file.
WRITING_MODE = re.compile(r"[wax+]")
#: The bases of a class that add nothing to what making one runs (a class of values: `NamedTuple`, an `Enum`).
PLAIN_BASES = frozenset({"object", "typing.NamedTuple", "enum.Enum", "enum.IntEnum"})
#: The methods a class may define that run when one is made or when a value is put on it: a class that has one
#: runs the code of the method where it is made, which is not as a class of values is.
RUNS_ON_MAKING = frozenset({"__init__", "__new__", "__post_init__", "__init_subclass__", "__set_name__",
                            "__set__", "__get__", "__delete__", "__class_getitem__", "_missing_"})
#: The names of the parts of a date that its `replace` takes (a path's `replace` takes only where it goes).
DATE_PARTS = frozenset({"year", "month", "day", "hour", "minute", "second", "microsecond", "tzinfo", "fold"})
#: The calls that make text, a date or a number, and the methods that give text or a date: a value they give is no path.
TEXT_OR_DATE_CALLS = frozenset({"str", "repr", "format", "int", "float", "bool", "bytes", "len"}
                               | {f"datetime.{name}" for name in _MODULE_FUNCTIONS["datetime"]})
TEXT_OR_DATE_METHODS = frozenset({
    "format", "join", "strip", "lstrip", "rstrip", "lower", "upper", "title", "casefold", "capitalize", "swapcase",
    "zfill", "expandtabs", "center", "ljust", "rjust", "removeprefix", "removesuffix", "encode", "decode",
    "translate", "read_text", "read_bytes", "isoformat", "strftime", "hexdigest", "astimezone", "timestamp"})


# What the program table says of the calls of Python's code (programs/python/): the methods of a path that write the
# file it names (rename and replace also write their argument: `takes_target`), the calls that open a file, and the
# functions that write, make, move or remove only the files and folders of this machine they are handed: what they
# write is every argument (as for a call this module does not know), but they reach nothing past this machine, so
# code calling them stays here.
def _receiver_writes() -> frozenset[str]:
    return registry.methods_with(["writes", "removes", "moves", "links"], language="python", receiver=True)


def _receiver_moves() -> frozenset[str]:
    return registry.methods_with(["moves"], language="python", takes_target=True)


def _opens() -> frozenset[str]:
    return registry.calls_with(["writes"], language="python", opens=True)


def _local_writes() -> frozenset[str]:
    return registry.calls_with(["writes", "removes", "moves"], language="python", local=True)


def _command_writers() -> frozenset[str]:
    """The programs the table knows as ones that put files in place: copy, move, link, unpack or pack one."""
    return registry.names_with_any(["writes", "moves", "archive"])


def _receiver_takes_away() -> frozenset[str]:
    return registry.methods_with(["removes", "moves"], language="python", receiver=True)


def _local_takes_away() -> frozenset[str]:
    return registry.calls_with(["removes", "moves"], language="python", local=True)


def _receiver_links() -> frozenset[str]:
    return registry.methods_with(["links"], language="python", receiver=True)


def _local_links() -> frozenset[str]:
    return registry.calls_with(["links"], language="python", local=True)


#: The keywords of the calls that move or remove a path that name the path they take away.
_SOURCE_KEYWORDS = ("src", "path", "old")
#: The keywords of the calls that make a link that name what the link leads to.
_LINK_KEYWORDS = ("src", "target")
#: Calls that run a command besides RUNS_COMMAND: a terminal's child and asyncio's subprocesses.
RUNS_COMMAND_TOO = re.compile(r"pty\.\w*spawn|asyncio\.create_subprocess_\w+")
#: git, as a word, and the ways to run it without its hooks (an option, a setting given a value, a variable).
GIT_WORD = re.compile(r"(?<![\w-])git(?![\w-])")
GIT_SKIP = re.compile(r"--no-ver(?:i|if|ify)?\b|core\.hookspath=|GIT_CONFIG_(?:PARAMETERS|COUNT|GLOBAL|SYSTEM|KEY_\d+)"
                      r"|\bHUSKY\b", re.I)

#: What a value written out of strings is made of: strings, containers and operators, no name. A name is
#: followed to such a value only, one step, since names are read across the whole module.
BUILT_OF = (ast.Constant, ast.List, ast.Tuple, ast.Set, ast.Dict, ast.BinOp, ast.expr_context, ast.operator)

#: Functions that move the code to the folder they are handed: a relative name written after them lands
#: there, so that folder is counted as a call known to write counts its target.
FOLDER_MOVES = frozenset({"os.chdir", "contextlib.chdir"})
#: Functions that run a command. What they run is a command line, also read for what it writes as one
#: (commands_run); what they are handed is counted as a call known to write counts its target, since a
#: program the guard does not know may write any path it is given, but for the program itself (the
#: first word of a list) and the variables they set (`env=`), which name no file it writes.
RUNS_COMMAND = re.compile(r"subprocess\.\w+|os\.(?:system|popen|exec\w*|spawn\w*|posix_spawnp?)")
#: A command that asks the guard's hook what it only answers: `[<python>, <the hook>, "may-read", <paths>...]` (the
#: README's "A tool asks before it reads where the guard cannot see it walk"). The hook is a file the command runs
#: and the paths are what it is asked about, so neither is a place the command writes. Whether a word is the hook as
#: the deployment placed it is the guard's to tell (area-guard.py hands it in as `is_the_guard_hook`): a word that is
#: any other file counts as before, since a program the guard does not know may write any path it is given.
ASKS_THE_HOOK = "may-read"
#: A Python interpreter's file name: `python`, `python3`, `python3.12`.
PYTHON_PROGRAM = re.compile(r"python(?:\d+(?:\.\d+)*)?")
#: The interpreters of the machine, by their whole path: the system's and the package managers'.
SYSTEM_PYTHON = re.compile(r"/(?:usr/bin|usr/local/bin|opt/homebrew/bin)/python(?:\d+(?:\.\d+)*)?"
                           r"|/Library/Frameworks/Python\.framework/Versions/\d+(?:\.\d+)*/bin/python(?:\d+(?:\.\d+)*)?")


def _not_the_guard_hook(source: str) -> bool:
    """The check the guard replaces: no word is the hook, so a command that names it counts its words."""
    return False


#: Whether the source of a word (the code that makes it, as `_sources` gives it) names the guard's hook as the
#: deployment placed it. area-guard.py sets it once, as it is loaded.
is_the_guard_hook = _not_the_guard_hook


def _may_write(words: list[str], own_environment: bool) -> bool:
    """The check the guard replaces: any command may write what it is handed."""
    return False


#: Whether the words of a command the code runs as a list, its program first, only read (a `git config` of one
#: key, `otool -L`, a `git rev-parse`), told whether to take only what reads whatever its variables are: its
#: words then name no file it writes. area-guard.py sets it once, as it is loaded.
only_reads = _may_write


def _may_stand_in() -> bool:
    """The check the guard replaces: a file of this machine may run where the code imports a standard module."""
    return False


#: Whether every standard module a Python call of the line imports is the standard one, no file of the folders it
#: looks in standing under its name. area-guard.py sets it once, as it is loaded.
standard_imports_hold = _may_stand_in
#: Decorators that hand a function on to be called as it is, and write nothing of their own.
WRAPPING_DECORATORS = frozenset({"functools.cache", "functools.lru_cache", "functools.cached_property"})
#: Attributes of the values known calls give (a path, a match, a date, a stat, an open file, a number,
#: what a command that ran gave back)
#: that hold data and run nothing: handed on as a value, they are not a method a known call may call.
VALUE_ATTRIBUTES = frozenset({
    "name", "stem", "suffix", "suffixes", "parent", "parents", "parts", "anchor", "root", "drive", "path",
    "string", "pos", "endpos", "lastindex", "lastgroup", "pattern", "flags", "groupindex",
    "year", "month", "day", "hour", "minute", "second", "microsecond", "tzinfo", "days", "seconds",
    "mode", "closed", "encoding",
    "real", "imag", "numerator", "denominator", "stdout", "stderr", "returncode",
})
#: What names data by its shape, so that no attribute is added one at a time: every field of a stat result starts
#: `st_` (`st_uid`, `st_ino`, `st_mtime`: `os.stat_result` has no other attribute, but the two tuple methods), and
#: the dunders a name, a module or a text give hold text (`type(x).__name__`). Every other dunder (`__class__`,
#: `__dict__`, `__call__`) is a way into code, so it is not data here.
STAT_FIELD = re.compile(r"st_\w+")
DATA_DUNDERS = frozenset({"__name__", "__qualname__", "__module__", "__doc__"})
#: Builtins that run, or reach, code or objects the tree does not show: named anywhere (a call, or a
#: value handed on, `sorted(xs, key=eval)`), they make the code one this module does not know.
#: How much of a part of the code a refusal line shows.
SHOWN_SOURCE_LENGTH = 60
#: How many pieces a put-together path is read through. One made of more is taken as one the code does not settle
#: (a name put onto itself doubles at each step), so its pieces are counted each on its own.
JOINED_PIECES = 100
#: The name of an exception class (`json.JSONDecodeError`, `subprocess.TimeoutExpired`): handed on (`except`,
#: `isinstance`) it writes nothing, as a constant does not.
EXCEPTION_CLASS = re.compile(r"[A-Z]\w*(?:Error|Exception|Warning|Exit|Expired)")
DYNAMIC = frozenset({"eval", "exec", "compile", "getattr", "setattr", "delattr", "globals", "locals", "vars",
                     "breakpoint", "help"})


@functools.lru_cache(maxsize=None)
def _reader(code: str) -> _Reader:
    """The one reading of `code`: every question of a call of the hook is asked of it, so each code is parsed and
    its names read once, however many files a call runs and however often it asks. No question changes the tree.
    Raises what parsing raises for code that does not parse."""
    return _Reader(code, parsed(code))


def _writes_reader(code: str) -> _Reader:
    """The reader of what `code` writes. A command that asks the guard's hook with `may-read` names no file it
    writes (see ASKS_THE_HOOK), so it is read as the command without the hook and the paths: its words are
    dropped from the tree, and the code is read again as the tree is written out, so that no part of what the
    result of the command is given to (`answer = subprocess.run(...)`) carries them back."""
    reader = _reader(code)
    if not reader.asking_lists():
        return reader
    tree = own_tree(code)       # a tree of its own: the words are dropped from it
    for line in _Reader(code, tree).asking_lists():
        line.elts = [line.elts[0], line.elts[2]]
    return _reader(ast.unparse(tree))


@functools.lru_cache(maxsize=None)
@text_reads.kept("written_code", variants=({}, {"known_writes_only": True}))
def written_code(code: str, *, known_writes_only: bool = False, operands: bool = True) -> str:
    """The source of every part of `code` that can name a file it writes, one part a line, or the
    whole code when it does not parse. Without `operands`, the words a call that runs a command this module
    does not know as one that only reads is handed (`subprocess.run(["flake8", "scripts"])`) are not parts: they
    are where the command may write, not where the code does, and the command line it runs is read as a line of its
    own (commands_run), where a program the table knows as a writer names what it writes. A code that spells the name
    of such a program (`cp`) anywhere keeps them: it may hand the words to it by a list it builds. With
    `known_writes_only`, only the names a call known to
    write the file it is given (an `open` in a writing mode, a path's method that writes, one of
    a local write of the program table, a call that runs a command, a move to another folder: `os.chdir`) is handed, each as a string literal on a line of its own:
    every string its target is made of, through the values its names were given and the calls known
    to only turn values into others (`os.path.join("d", "a")`, `Path("d", "a")`, `d + "/" + n`), and
    a path made of strings joined by `/` as one name too (`Path("d") / "a"` is also `d/a`). A string
    handed to a call this module does not know is that call's to place (`setting("areas.txt")` may
    join it to a folder of its own), even inside a target (`open(setting("state.json"), "w")`).

    A call of the hook reads each code once, though it asks of it more than once."""
    try:
        reader = _writes_reader(code)
    except (SyntaxError, ValueError):
        return code
    return reader.written(known_writes_only=known_writes_only, operands=operands)


@functools.lru_cache(maxsize=None)
@text_reads.kept("taken_away_code")
def taken_away_code(code: str) -> str:
    """The source of every part of `code` that names a path a call moves away or removes (`os.rename(src, dst)`:
    `src`; `shutil.rmtree(folder)`: `folder`; `Path(p).rename(dst)`: `Path(p)`), one part a line, with the strings
    its names were given (as `written_code` gives them). Nothing for code that does not parse: it runs nothing."""
    try:
        reader = _writes_reader(code)
    except (SyntaxError, ValueError, RecursionError):
        return ""
    return reader.taken_away_targets()


@functools.lru_cache(maxsize=None)
@text_reads.kept("linked_code")
def linked_code(code: str) -> str:
    """The source of every part of `code` that names what a call makes a link to (`os.symlink(src, dst)` and
    `os.link(src, dst)`: `src`; `Path(dst).symlink_to(target)` and `hardlink_to(target)`: `target`), one part a line, with
    the strings its names were given (as `written_code` gives them). Nothing for code that does not parse."""
    try:
        reader = _writes_reader(code)
    except (SyntaxError, ValueError, RecursionError):
        return ""
    return reader.linked_targets()


@functools.lru_cache(maxsize=None)
def takes_away_where_unknown(code: str) -> bool:
    """Whether `code` moves away or removes a path it does not hold (`os.rename(os.environ["SRC"], dst)`): a
    path the program takes in as it runs. Code that does not parse runs nothing, so it does not."""
    try:
        reader = _writes_reader(code)
    except (SyntaxError, ValueError, RecursionError):
        return False
    return reader.takes_away_where_unknown()


def with_arguments(code: str, words: list[str]) -> str:
    """`code` with `sys.argv[n]` (and a slice of it) written out as the word of `words` it stands for, or
    `code` as it is when it does not parse."""
    try:
        return ast.unparse(_Arguments(words).visit(own_tree(code)))
    except (SyntaxError, ValueError, RecursionError):
        return code


def written_with_arguments(code: str, words: list[str]) -> str:
    """`written_code` for a file of code handed `words` as its arguments: the source of every part that
    can name a file it writes, with `sys.argv[n]` (and a slice of it) written out as the word it stands
    for. When the code also writes where the code alone does not say (a target that is not made of what
    the code holds: `open(args.out, "w")`), or does not parse, every word is a part too."""
    quoted = "\n".join(repr(word) for word in words)
    try:
        tree = _Arguments(words).visit(own_tree(code))
        filled = ast.unparse(tree)
        reader = _writes_reader(filled)
    except (SyntaxError, ValueError, RecursionError):
        return quoted
    parts = reader.written_targets()
    return f"{parts}\n{quoted}" if reader.writes_where_unknown() else parts


def writes_where_unknown(code: str, words: list[str] | None = None) -> bool:
    """Whether `code` writes somewhere the code alone does not say (`written_with_arguments` then
    takes every word it is handed for a part): a target made of what it does not hold, or a function
    that writes handed on, or a target made of a value the program takes in as it runs (the
    environment, standard input, what a file holds). `words` are the arguments of a file of code, read
    as `sys.argv`. Code that does not parse counts: where it writes cannot be told. So does code that
    hands its writing to what was not read (`writes_beyond_the_code`)."""
    try:
        filled = code if words is None else with_arguments(code, words)
        reader = _writes_reader(filled)
    except (SyntaxError, ValueError, RecursionError):
        return True
    return reader.writes_where_unknown() or reader.writes_where_read() or reader.writes_beyond_the_code()


def commands_run(code: str) -> list[str]:
    """The command lines `code` runs through a call that runs a command (RUNS_COMMAND): a list of words
    joined as a shell would read them (`subprocess.run(["git", "push", "--no-verify"])`), a string the
    shell runs as it stands (`os.system("git push -n")`, `shell=True`), and the variables an `env=`
    mapping sets written before it (`GIT_CONFIG_COUNT=1 git push`). A word made of what the code holds
    is written out; one it does not hold is `_`. Code that does not parse runs nothing it can tell."""
    return list(_commands_run(code))


@functools.lru_cache(maxsize=None)
@text_reads.kept("commands_run", encode=list, decode=tuple)
def _commands_run(code: str) -> tuple[str, ...]:
    try:
        return tuple(_reader(code).commands_run())
    except (SyntaxError, ValueError):
        return ()


def without_printed_text(code: str) -> str:
    """`code` with every string it only prints written as an empty one: what `print` (to a standard
    stream), a write to one or `sys.exit` is handed as a plain string or an f-string that calls
    nothing. A path in such a sentence is told to the reader, not opened. Code that does not parse is
    given as it is."""
    try:
        reader = _reader(code)
    except (SyntaxError, ValueError):
        return code
    return reader.without_printed_text()


@text_reads.kept("git_skip")
def git_skip(code: str) -> str | None:
    """The way to run git without its hooks that a call running a command is handed together with git,
    or None. Every string the call's arguments are made of counts, through the values their names
    were given, however the code puts them together (`" ".join(...)`, `"git push " + flag`, an
    f-string). A call made by name (`exec`, `getattr(subprocess, "run")`, `__import__`) counts as one
    that runs a command. A variable set for the whole program (`os.environ[...]`, `os.putenv`) counts
    with any such call that is handed git. Strings cut so that no one of them holds the word
    (`"--no-" + "verify"`) are not seen."""
    try:
        reader = _reader(code)
    except (SyntaxError, ValueError):
        return None
    return reader.git_skip()


def stays_here(code: str) -> bool:
    """Whether `code` can do nothing but compute and read or write this machine's files (reaches_out
    finds nothing)."""
    return reaches_out(code) is None


@text_reads.kept("reaches_out")
def reaches_out(code: str) -> str | None:
    """Why `code` may reach past this machine, in a few words naming the first part that does, or None
    when it can do nothing but compute and read or write this machine's files: it parses,
    imports only LOCAL_MODULES, names no DYNAMIC builtin and no dunder, hands on nothing it does not
    know (see the module's docstring), and every call in it is one this module knows (a pure one, an
    `open`, a path's method, one of the local writes of the program table, a function the code defines and does not rebind). A
    URL in such code is text it holds, not a place it reaches."""
    try:
        reader = _reader(code)
    except (SyntaxError, ValueError):
        return "it does not parse as Python"
    return reader.reaches_out()


class _Reader:
    def __init__(self, code: str, tree: ast.Module) -> None:
        self._code = code
        self._tree = tree
        self._modules: dict[str, str] = {}       # a name bound by an import -> the dotted name it stands for
        self._values: dict[str, list[ast.AST]] = {}
        self._assigned: dict[str, list[tuple[ast.AST, ast.AST]]] = {}        # name -> (the target, the value) given
        # what _values_at works out, each only for a name it is asked about
        self._bodies: list[tuple[tuple[int, int], tuple[int, int], ast.FunctionDef | ast.AsyncFunctionDef]] | None = None
        self._standing: dict[tuple[int, int], ast.FunctionDef | ast.AsyncFunctionDef | None] = {}   # _function_at
        self._own_names: dict[int, set[str]] = {}                           # a function -> names it alone holds
        self._own_values: dict[tuple[int, str], list[ast.AST]] = {}          # (function, name) -> values given there
        self._functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
        self._classes: dict[str, ast.ClassDef] = {}
        self._used_up_names: set[str] = set()    # loop names every read of which goes no further (_used_up)
        self._counts: dict[str, int] = {}        # name -> how many bindings it has (_binding_counts)
        self._splatted = False                   # some call is handed `*arguments` or `**options`
        self._bound = False                      # the parameters were bound to the arguments of the calls
        # whether a put-together value is one the code holds (_is_held), by node and by shape: asked only once the
        # names have their values (_read_bindings, below), which no later question changes
        self._held_nodes: dict[ast.AST, bool] = {}
        self._held_shapes: dict[str, bool] = {}
        self._handed: dict[str, list[ast.FunctionDef | ast.AsyncFunctionDef]] = {}   # _handed_functions, once bound
        self._rebound: set[str] = set()          # names something other than one def or one import binds
        self._aliases: dict[str, ast.expr] = {}  # a name one plain assignment alone binds -> what it is given
        self._given_once: dict[str, ast.expr] = {}   # the same, whatever the value is (_joined)
        self._resolving: set[str] = set()        # the aliases being followed, so a cycle stops
        self._nodes = walked(tree)               # the tree, walked once for every reading of it
        self._calls = walked_of(tree, ast.Call)
        self._read_bindings()
        self._called = {id(node.func) for node in self._calls}

    def written(self, *, known_writes_only: bool = False, operands: bool = True) -> str:
        if not known_writes_only and self._hands_on_unknown() is not None:
            return self._code
        if known_writes_only:
            names: list[str] = []
            for target in (t for node in self._calls
                           for t in self._targets(node, known_writes_only=True, operands=operands)):
                self._as_written(target, set(), names)
                self._known_strings(target, set(), names)
            return "\n".join(repr(name) for name in dict.fromkeys(names))
        return self.written_targets(operands=operands)

    def written_targets(self, *, operands: bool = True) -> str:
        """The source of the targets of the calls that write, and of the values their names were given."""
        targets = [t for node in self._calls for t in self._targets(node, operands=operands)]
        seen: set[int] = set()
        parts: list[str] = []
        for target in targets:
            self._sources(target, seen, parts, joined=True)
        return "\n".join(parts)

    def taken_away_targets(self) -> str:
        """The source of what the calls move away or remove, and of the values their names were given."""
        seen: set[int] = set()
        parts: list[str] = []
        for target in (t for node in self._calls for t in self._taken_away(node)):
            self._sources(target, seen, parts, joined=True)
        return "\n".join(parts)

    def linked_targets(self) -> str:
        """The source of what the calls make a link to, and of the values their names were given."""
        seen: set[int] = set()
        parts: list[str] = []
        for target in (t for node in self._calls for t in self._linked(node)):
            self._sources(target, seen, parts, joined=True)
        return "\n".join(parts)

    def _linked(self, call: ast.Call) -> list[ast.AST]:
        """What `call` makes a link to: the first argument of a function of the program table that links local files
        (`os.symlink`, `os.link`) and of a path's method that does (`symlink_to`, `hardlink_to`)."""
        if self._defined_call(call):
            return []
        name = self._dotted(call.func)
        if name is None and isinstance(call.func, ast.Attribute):
            if call.func.attr not in _receiver_links():
                return []
        elif name not in _local_links():
            return []
        return [*call.args[:1], *(k.value for k in call.keywords if k.arg in _LINK_KEYWORDS)]

    def takes_away_where_unknown(self) -> bool:
        """Whether a call moves away or removes a path the code does not hold (a name an unknown call gave, a
        value the program takes in as it runs: the environment, standard input, what a file holds)."""
        return any(not self._held(target, frozenset()) or self._reads_in(target, frozenset())
                   for node in self._calls for target in self._taken_away(node))

    def _taken_away(self, call: ast.Call) -> list[ast.AST]:
        """What `call` takes away from where it is: the path a function of the program table that moves or removes
        local files is handed first (`os.rename`, `shutil.move`, `shutil.rmtree`, `os.remove`), and the receiver of a
        path's method that does (`rename`, `replace`, `unlink`). What a move puts somewhere is no part of it."""
        if self._defined_call(call):
            return []
        name = self._dotted(call.func)
        if name is None and isinstance(call.func, ast.Attribute):
            method, receiver = call.func.attr, call.func.value
            replaces_text = method == "replace" and self._replaces_text_or_date(call, receiver)
            return [receiver] if method in _receiver_takes_away() and not replaces_text else []
        if name in _local_takes_away():
            return [*call.args[:1], *(k.value for k in call.keywords if k.arg in _SOURCE_KEYWORDS)]
        return []

    def writes_where_unknown(self) -> bool:
        """Whether a call writes a target the code does not hold (a value of `sys.argv` the reading
        could not write out, a name an unknown call gave), or the code hands on a function or a method
        that writes (`functools.reduce(open, [path, "w"])`: the call that writes is not in the code)."""
        handed = self._hands_on_unknown()
        if handed is not None and (not isinstance(handed, ast.Attribute) or self._dotted(handed) is not None
                                   or handed.attr in _receiver_writes() or handed.attr == "open"
                                   or self._transfers_path(handed)):
            return True
        return any(not self._held(target, frozenset()) for node in self._calls for target in self._targets(node))

    def writes_where_read(self) -> bool:
        """Whether a call writes a target made of a value the program takes in as it runs (the
        environment, standard input, what a file holds): the code holds the target as a name, and
        `_held` takes `os.environ` for one of its own values."""
        return any(self._reads_in(target, frozenset()) for node in self._calls for target in self._targets(node))

    def writes_beyond_the_code(self) -> bool:
        """Whether the code may write through what this reading did not read: it brings in a module
        that is not of the standard library (a file of the folder, an installed package: what its
        functions write is in a file that was not read), or calls what writes through a file
        descriptor or runs code it builds (BEYOND_THE_CODE_CALLS). Code that uses the standard library
        alone and names where it writes is not."""
        for node in walked_of(self._tree, ast.Import, ast.ImportFrom, ast.Call):
            if isinstance(node, ast.Import) and any(_outside_standard_library(alias.name) for alias in node.names):
                return True
            if isinstance(node, ast.ImportFrom) and (node.level or _outside_standard_library(node.module or "")):
                return True
            if isinstance(node, ast.Call) and self._dotted(node.func) in BEYOND_THE_CODE_CALLS:
                return True
        return False

    def _reads_in(self, node: ast.AST, active: frozenset[str]) -> bool:
        """Whether `node`, or a value one of its names was given, takes in a value as the program runs
        (`input`, a read of the environment, of standard input, of a file). A name being read (one of
        `active`, or one met before) is not read again: what it is given is read once, where it is
        first met, so a name that is given itself, or a long chain of names, ends. The parts are read
        with a stack of this function's own, so that how long a chain of names runs does not reach the
        depth of the program's."""
        pending: list[ast.AST] = [node]
        read: set[int] = set()              # the nodes whose parts were read
        names_read = set(active)            # the names whose values were taken up
        while pending:
            root = pending.pop()
            if id(root) in read:
                continue
            read.add(id(root))
            for part in ast.walk(root):
                if isinstance(part, ast.Name):
                    if part.id == "input":
                        return True
                    if part.id not in names_read:
                        names_read.add(part.id)
                        pending.extend(self._values.get(part.id, ()))
                elif isinstance(part, ast.Attribute) and (part.attr in READ_IN_METHODS
                                                          or self._dotted(part) in READ_IN_VALUES | READ_IN_CALLS):
                    return True
        return False

    def _held(self, node: ast.AST, active: frozenset[str]) -> bool:
        """Whether `node` is made of what the code holds: constants, names it gives a held value,
        and calls it knows. `sys.argv`, a call it does not know and a name nothing gives are not.

        It holds when every part `node` is made of, through the values of its names, is held; a name an
        import binds too holds only when what the import gives does (`from sys import argv` does not). A name
        being read (one of `active`, or one met before) holds as it stands: what it is given is read
        once, where it is first met, so a name that is given itself, or a long chain of names, ends.
        The parts are read with a stack of this function's own, so that how long an expression or a
        chain of names runs does not reach the depth of the program's; each node is read once."""
        pending: list[ast.AST] = [node]
        read: set[int] = set()              # the nodes read
        names_read = set(active)            # the names whose values were taken up
        while pending:
            part = pending.pop()
            if id(part) in read:
                continue
            read.add(id(part))
            if isinstance(part, ast.Constant):
                continue
            if isinstance(part, ast.Name):
                if part.id in names_read:
                    continue
                names_read.add(part.id)
                if values := self._values.get(part.id):
                    if part.id in self._modules and not _held_by_module(_canonical(self._modules[part.id])):
                        return False
                    pending.extend(values)
                elif not (part.id in self._functions or (self._dotted(part) or "") in PURE_FUNCTIONS):
                    return False
            elif isinstance(part, ast.Attribute):
                name = self._dotted(part)
                if name is not None:
                    if not _held_by_module(name):
                        return False
                elif _data_attribute(part.attr):
                    pending.append(part.value)
                else:
                    return False
            elif isinstance(part, ast.Call):
                if not self._known(part):
                    return False
                receiver = part.func.value if isinstance(part.func, ast.Attribute) \
                    and self._dotted(part.func) is None else None
                pending.extend([*part.args, *(k.value for k in part.keywords),
                                *([receiver] if receiver is not None else [])])
            else:
                pending.extend(child.value if isinstance(child, ast.keyword) else child
                               for child in ast.iter_child_nodes(part)
                               if isinstance(child, (ast.expr, ast.keyword, ast.comprehension)))
        return True

    def reaches_out(self) -> str | None:
        if (handed := self._hands_on_unknown()) is not None:
            return f"it hands on `{self._source(handed)}` without calling it"
        for node in walked_of(self._tree, ast.Import, ast.ImportFrom, ast.Name, ast.Attribute, ast.Call):
            if isinstance(node, ast.Import):
                if names := [alias.name for alias in node.names if not _local_module(alias.name)]:
                    return f"it imports `{names[0]}`"
            elif isinstance(node, ast.ImportFrom):
                if node.level or not _local_module(node.module or ""):
                    return f"it imports from `{'.' * node.level}{node.module or ''}`"
            elif isinstance(node, ast.Name):
                if node.id in DYNAMIC or node.id.startswith("__"):
                    return f"it names `{node.id}`"
            elif isinstance(node, ast.Attribute):
                if node.attr.startswith("__"):
                    return f"it names `{node.attr}`"
            elif (isinstance(node, ast.Call) and not self._known(node)
                  and self._dotted(node.func) not in BASE_FOLDERS):
                return f"it calls `{self._source(node.func)}`, a call the guard does not know"
        return None

    def _source(self, node: ast.AST) -> str:
        """The node's source on one line, cut to a length a refusal line can show."""
        text = " ".join((ast.get_source_segment(self._code, node) or ast.dump(node)).split())
        return text if len(text) <= SHOWN_SOURCE_LENGTH else text[:SHOWN_SOURCE_LENGTH - 3] + "..."


    def _known(self, call: ast.Call) -> bool:
        """Whether `call` is one this module knows: pure, or writing only the files it names."""
        name = self._dotted(call.func)
        if name is None and isinstance(call.func, ast.Attribute):
            method = call.func.attr
            return (method in _receiver_writes() or method == "open" or method in PURE_METHODS
                    or method in GROWS or method.startswith("is_"))
        return self._defined_call(call) or (name is not None and (
            name in _opens() or name in _local_writes() or name in self._functions or _pure(name)))

    def _hands_on_unknown(self) -> ast.AST | None:
        """The first part of the code that names, other than as the function of a call, something of an
        imported module that is not pure, a known value or a constant (`key=os.system`, `o = os`), an
        `open` (`functools.reduce(open, [path, "w"])` opens for writing), or a method that is neither
        pure nor data (`key=p.write_text`); None when there is none. An attribute of a value that goes no further
        than where it stands (_used_up) is read as data, unless it is a method that writes."""
        called: set[int] = set()
        inner: set[int] = set()
        for node in walked_of(self._tree, ast.Call, ast.Attribute):
            if isinstance(node, ast.Call):
                function = node.func
                while isinstance(function, ast.Attribute):
                    called.add(id(function))
                    function = function.value
                called.add(id(function))
            elif isinstance(node, ast.Attribute):
                inner.add(id(node.value))
        handed_nowhere = self._never_handed()
        data = self._data_fields()
        for node in walked_of(self._tree, ast.Name, ast.Attribute):
            if id(node) in called or id(node) in inner or id(node) in handed_nowhere \
                    or not isinstance(getattr(node, "ctx", None), ast.Load):
                continue
            if (isinstance(node, ast.Name) and node.id not in self._rebound
                    and (node.id in self._modules or node.id in _opens())):
                name = self._dotted(node)
            elif isinstance(node, ast.Attribute):
                name = self._dotted(node)
                if name is None:
                    if node.attr in _receiver_writes() or node.attr == "open" or self._transfers_path(node) or not (
                            node.attr in PURE_METHODS or node.attr in GROWS or node.attr.startswith("is_")
                            or node.attr in data or _data_attribute(node.attr) or self._used_up(node)):
                        return node
                    continue
            else:
                continue
            last = name.rpartition(".")[2]
            if not (_pure(name) or name in MODULE_VALUES or _part_of_module_value(name) or last.isupper()
                    or EXCEPTION_CLASS.fullmatch(last)):
                return node
        return None

    def _never_handed(self) -> set[int]:
        """The nodes that name something without handing it to anything that could call it: a type annotation,
        and a decorator that only wraps (WRAPPING_DECORATORS)."""
        found: list[ast.AST] = []
        for node in walked_of(self._tree, ast.arg, ast.AnnAssign, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef):
            if isinstance(node, (ast.arg, ast.AnnAssign)) and node.annotation is not None:
                found.append(node.annotation)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found += [node.returns] if node.returns is not None else []
                found += [each for each in node.decorator_list if self._dotted(each) in WRAPPING_DECORATORS]
            elif isinstance(node, ast.ClassDef):
                found += [each for each in node.decorator_list if self._dotted(each) in WRAPPING_DECORATORS]
        return {id(each) for part in found for each in ast.walk(part)}

    def _used_up(self, node: ast.AST) -> bool:
        """Whether the value of `node` goes no further than where it stands: it is compared, written into an f-string,
        used as a subscript or handed by position to a builtin that only makes text or a number of it. What is taken out
        of it (by a subscript, a loop's name, an attribute or a method call on it) is followed to where that goes, and
        has to end the same way: handed to a call, given a name, returned or put into a list, it may be a method that is
        called later. The loop names a value of the answer yes was followed through are kept (_used_up_names), as
        many loops of one file give the same name."""
        pending = [node]
        walked_names: set[str] = set()      # the loop names whose reads were taken up
        while pending:
            part = pending.pop()
            while True:
                above = self._parents[id(part)]
                if isinstance(above, (ast.Compare, ast.FormattedValue, ast.Expr)) \
                        or isinstance(above, ast.Subscript) and part is above.slice \
                        or isinstance(above, ast.Call) and part in above.args and self._makes_a_value(above.func):
                    break
                if isinstance(above, ast.Subscript):
                    part = above
                elif isinstance(above, ast.Attribute):
                    call = self._parents[id(above)]
                    part = call if isinstance(call, ast.Call) and call.func is above else above
                elif isinstance(above, (ast.For, ast.AsyncFor, ast.comprehension)) and part is above.iter:
                    names = _plain_targets(above.target)
                    if names is None or self._reaches_names:
                        return False
                    for name in names - walked_names - self._used_up_names:
                        walked_names.add(name)
                        pending.extend(self._reads.get(name, ()))
                    break
                else:
                    return False
        self._used_up_names |= walked_names
        return True

    def _makes_a_value(self, function: ast.expr) -> bool:
        """Whether `function` is a builtin of _VALUE_BUILTINS under its own name: the code binds the name nowhere,
        takes no `import *` and reaches no names by their spelling (`globals()["print"] = run`), which could bind it
        unseen, and does not reach the module of the builtins to put another under it."""
        return (isinstance(function, ast.Name) and function.id in _VALUE_BUILTINS and function.id not in self._counts
                and "builtins" not in self._modules.values() and "__builtins__" not in self._reads
                and not self._takes_all_names and not self._reaches_names)

    @functools.cached_property
    def _takes_all_names(self) -> bool:
        """Whether the code has a `from x import *`, which binds names the tree does not show."""
        return any(alias.name == "*" for node in walked_of(self._tree, ast.ImportFrom) for alias in node.names)

    @functools.cached_property
    def _parents(self) -> dict[int, ast.AST]:
        return {id(child): node for node in self._nodes for child in ast.iter_child_nodes(node)}

    @functools.cached_property
    def _reads(self) -> dict[str, list[ast.Name]]:
        """Every place the code reads each name."""
        reads: dict[str, list[ast.Name]] = {}
        for node in self._nodes:
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                reads.setdefault(node.id, []).append(node)
        return reads

    @functools.cached_property
    def _reaches_names(self) -> bool:
        """Whether the code may read or bind a name by its spelling (`locals()["step"]`), where neither shows."""
        return not _NAME_REACHERS.isdisjoint(self._reads)

    def _data_fields(self) -> set[str]:
        """The names the code's own classes declare as fields and define no method of: an attribute of that name
        is data."""
        fields: set[str] = set()
        methods: set[str] = set()
        for node in walked_of(self._tree, ast.ClassDef):
            for each in node.body:
                if isinstance(each, ast.AnnAssign) and isinstance(each.target, ast.Name):
                    fields.add(each.target.id)
                elif isinstance(each, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.add(each.name)
        return fields - methods

    def _read_bindings(self) -> None:
        bound = walked_of(self._tree, ast.Name, ast.arg, ast.Global, ast.Nonlocal, ast.ExceptHandler, ast.MatchAs, ast.MatchStar,
                        ast.MatchMapping, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Import, ast.ImportFrom)
        self._rebound = _rebound_names(bound)
        self._counts = _binding_counts(bound)
        self._aliases = _aliases(walked_of(self._tree, ast.Assign), self._counts)
        self._given_once = _given_once(walked_of(self._tree, ast.Assign, ast.AnnAssign), self._counts)
        for node in walked_of(self._tree, ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef,
                              ast.Assign, ast.AugAssign, ast.AnnAssign, ast.NamedExpr, ast.For, ast.AsyncFor,
                              ast.comprehension, ast.With, ast.AsyncWith, ast.Match):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    bound = alias.asname or alias.name.split(".")[0]
                    self._modules[bound] = alias.name if alias.asname else bound
            elif isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    self._modules[alias.asname or alias.name] = f"{node.module}.{alias.name}"
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._functions[node.name] = node
            elif isinstance(node, ast.ClassDef):
                self._classes[node.name] = node
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    self._bind(target, node.value)
            elif isinstance(node, (ast.AugAssign, ast.AnnAssign)) and node.value is not None:
                self._bind(node.target, node.value)
            elif isinstance(node, ast.NamedExpr):
                self._bind(node.target, node.value)
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
                self._bind(node.target, node.iter)
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if item.optional_vars is not None:
                        self._bind(item.optional_vars, item.context_expr)
            elif isinstance(node, ast.Match):
                # `case str() as path`, `[*rest]`, `{**rest}` bind a part of what is matched: the whole of it is
                # read as their value, as a loop's target is read as what it walks
                for case in node.cases:
                    for pattern in ast.walk(case.pattern):
                        name = pattern.name if isinstance(pattern, (ast.MatchAs, ast.MatchStar)) \
                            else pattern.rest if isinstance(pattern, ast.MatchMapping) else None
                        if name:
                            self._bind(ast.copy_location(ast.Name(id=name, ctx=ast.Store()), pattern), node.subject)
        calls = self._calls
        for node in calls:
            if (function := self._function(node.func)) is not None:
                self._bind_parameters(function, node)
            elif isinstance(node.func, ast.Attribute) and node.func.attr in GROWS:
                for arg in [*node.args, *(k.value for k in node.keywords)]:
                    self._bind(node.func.value, arg)
        self._splatted = any(isinstance(arg, ast.Starred) for node in calls for arg in node.args) \
            or any(keyword.arg is None for node in calls for keyword in node.keywords)
        # A function a call hands to another may call it in turn, so each call of a name that stands for
        # functions binds their parameters; the arguments of one call can give another name its functions.
        bound: set[tuple[int, int]] = set()
        while True:
            grown = False
            for node in calls:
                for function in self._handed_functions(node.func):
                    if (id(node), id(function)) not in bound:
                        bound.add((id(node), id(function)))
                        self._bind_parameters(function, node)
                        grown = True
            if not grown:
                break
        self._bound = True

    def _bind(self, target: ast.AST, value: ast.AST) -> None:
        if isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                self._bind(element, value)
        elif isinstance(target, ast.Starred):
            self._bind(target.value, value)
        elif isinstance(target, ast.Subscript):
            self._bind(target.value, value)
        elif (key := self._key(target)) is not None:
            self._values.setdefault(key, []).append(value)
            self._assigned.setdefault(key, []).append((target, value))

    def _bind_parameters(self, function: ast.FunctionDef | ast.AsyncFunctionDef, call: ast.Call) -> None:
        parameters = [*function.args.posonlyargs, *function.args.args]
        for parameter, arg in zip(parameters, call.args):
            self._values.setdefault(parameter.arg, []).append(arg)
        names = {p.arg for p in [*parameters, *function.args.kwonlyargs]}
        for keyword in call.keywords:
            if keyword.arg in names:
                self._values.setdefault(keyword.arg, []).append(keyword.value)
        rest = [*([function.args.vararg] if function.args.vararg else []),
                *([function.args.kwarg] if function.args.kwarg else [])]
        for parameter in rest:
            for arg in [*call.args[len(parameters):], *(k.value for k in call.keywords if k.arg not in names)]:
                self._values.setdefault(parameter.arg, []).append(arg)

    def _function_at(self, node: ast.AST) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
        """The innermost function in whose body `node` stands, told by where it is written; None outside one."""
        line = getattr(node, "lineno", None)
        if line is None:
            return None
        if self._bodies is None:
            self._bodies = sorted((((each.body[0].lineno, each.body[0].col_offset), (each.end_lineno, each.end_col_offset),
                                    each) for each in walked_of(self._tree, ast.FunctionDef, ast.AsyncFunctionDef)),
                                  key=lambda b: b[0])
        at = (line, node.col_offset)
        if at not in self._standing:        # asked for each read of a name: each place is looked up once
            self._standing[at] = next((function for first, last, function in reversed(self._bodies)
                                       if first <= at < last), None)
        return self._standing[at]

    def _values_at(self, node: ast.AST, key: str) -> list[ast.AST] | None:
        """The values the name `key`, read at `node`, may hold: in a function that alone holds it, those given
        there, as Python finds the name; elsewhere every value the code gives a name of that spelling."""
        values = self._values.get(key)
        if values is None or len(values) < 2 or (function := self._function_at(node)) is None:
            return values
        if (names := self._own_names.get(id(function))) is None:
            names = self._own_names[id(function)] = _held_alone(function)
        if key not in names:
            return values
        if (own := self._own_values.get((id(function), key))) is None:
            own = self._own_values[id(function), key] = [
                value for target, value in self._assigned.get(key, ()) if self._function_at(target) is function]
        return own or values

    def _key(self, node: ast.AST) -> str | None:
        """`name` or `name.attr...` for a name and the attributes read off it, else None."""
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute) and (base := self._key(node.value)) is not None:
            return f"{base}.{node.attr}"
        return None

    def _handed_functions(self, node: ast.AST) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
        """The functions the code defines that a name stands for when it is a parameter every call hands one
        of them to (`def apply(function, argument): function(argument)` and `apply(put, x)`), directly or
        through another parameter, else none. With a call handed `*arguments` or `**options` the parameter
        may be given what no call shows."""
        if not isinstance(node, ast.Name) or self._splatted or node.id not in self._rebound \
                or node.id in self._functions or node.id in self._classes or self._dotted(node) is not None:
            return []
        if self._bound and node.id in self._handed:
            return self._handed[node.id]
        found = self._functions_given(node.id)
        if self._bound:
            self._handed[node.id] = found
        return found

    def _functions_given(self, name: str) -> list[ast.FunctionDef | ast.AsyncFunctionDef]:
        """The functions the values of `name` are, or none when one of them is not a function the code defines
        or a name that stands for such functions. The names are followed with a stack of this function's own,
        and a name met again adds none."""
        found: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
        met = {name}
        pending = [name]
        while pending:
            values = self._values.get(pending.pop(), [])
            if not values:
                return []
            for value in values:
                if not isinstance(value, ast.Name):
                    return []
                if (function := self._function(value)) is not None:
                    found.append(function)
                elif value.id not in met:
                    met.add(value.id)
                    pending.append(value.id)
        return list(dict.fromkeys(found))

    def _plain_class(self, node: ast.AST) -> bool:
        """Whether `node` is a class the code defines whose making runs no code of its own: no base but a
        plain one, no keyword (a metaclass), no decorator but `dataclass`, no method that runs when one
        is made (RUNS_ON_MAKING). Making one gives a value and writes nothing, as `dict(...)` does."""
        cls = self._classes.get(node.id) if isinstance(node, ast.Name) else None
        return (cls is not None and self._counts.get(cls.name) == 1 and not cls.keywords
                and all(self._dotted(base) in PLAIN_BASES for base in cls.bases)
                and all(self._dotted(item.func if isinstance(item, ast.Call) else item) == "dataclasses.dataclass"
                        for item in cls.decorator_list)
                and not any(isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name in RUNS_ON_MAKING
                            for item in cls.body))

    def _defined_call(self, call: ast.Call) -> bool:
        """Whether `call` makes the value of a plain class or of one whose methods only read, or calls a function the
        code defines that a parameter stands for: what it does is in code that was read, so what it is handed is not a
        target."""
        return (self._plain_class(call.func) or isinstance(call.func, ast.Name) and call.func.id in self._reading_classes
                or bool(self._handed_functions(call.func)))

    @functools.cached_property
    def _reading_classes(self) -> frozenset[str]:
        """The classes the code defines, once and with no parent, whose making and methods write nothing: every call in
        a method is one that only reads, a method keeps what it is handed nowhere but in its own value
        (_keeps_to_itself), the body holds nothing but methods and written-out values, and no function or lambda of
        the code that writes is handed on, which a method could be given to call."""
        if not self._classes or self._hands_on_a_writer():
            return frozenset()
        return frozenset(name for name, cls in self._classes.items()
                         if self._counts.get(name) == 1 and not cls.keywords
                         and all(self._dotted(base) == "object" for base in cls.bases)
                         and all(self._dotted(item.func if isinstance(item, ast.Call) else item) == "dataclasses.dataclass"
                                 for item in cls.decorator_list)
                         and all(map(self._reads_only_member, cls.body)) and self._keeps_to_itself(cls))

    def _reads_only_member(self, member: ast.stmt) -> bool:
        """Whether a statement of a class's body writes nothing when the class is made or used."""
        if isinstance(member, ast.Pass) or isinstance(member, ast.Expr) and isinstance(member.value, ast.Constant):
            return True
        if isinstance(member, (ast.Assign, ast.AnnAssign)):
            return member.value is None or all(isinstance(part, BUILT_OF) for part in ast.walk(member.value))
        return (isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                and all(self._dotted(each) in _PLAIN_METHOD_DECORATORS for each in member.decorator_list)
                and self._calls_only_read(member))

    def _keeps_to_itself(self, cls: ast.ClassDef) -> bool:
        """Whether the methods of `cls` put what they are handed only where a reader of its value finds it: in an
        attribute of `self`, a name of the method, or a list or the like that the method or `self` was given new
        (`self.rows = []`). A list of the module, of the class or of the caller, a `global` and an attribute of
        anything else carry it out, to be written by code that never names the value."""
        methods = [item for item in cls.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))]
        own = {id(method): _self_name(method) for method in methods}
        attributes: dict[str, bool] = {}        # an attribute of `self` -> whether all it is given is new
        for method in methods:
            for target, value in _given_in(method):
                if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) \
                        and target.value.id == own[id(method)]:
                    attributes[target.attr] = attributes.get(target.attr, True) and _is_new(value)
        return all(self._method_keeps_to_itself(method, own[id(method)], attributes) for method in methods)

    def _method_keeps_to_itself(self, method: ast.FunctionDef | ast.AsyncFunctionDef, own: str | None,
                                attributes: dict[str, bool]) -> bool:
        """_keeps_to_itself of one method, whose value is named `own` in it (None where it has none)."""
        names: dict[str, bool] = {}             # a name of the method -> whether all it is given is new
        for target, value in _given_in(method):
            if isinstance(target, ast.Name):
                names[target.id] = names.get(target.id, True) and _is_new(value)
        names.update({arg.arg: False for arg in ast.walk(method) if isinstance(arg, ast.arg)})

        def is_new(holder: ast.AST) -> bool:
            if isinstance(holder, ast.Name):
                return names.get(holder.id, False)
            return isinstance(holder, ast.Attribute) and isinstance(holder.value, ast.Name) \
                and holder.value.id == own and attributes.get(holder.attr, False)

        for node in ast.walk(method):
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                return False
            if isinstance(node, ast.AugAssign) and not is_new(node.target):
                return False
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in GROWS \
                    and not is_new(node.func.value):
                return False
            if not isinstance(getattr(node, "ctx", None), ast.Store):
                continue
            if isinstance(node, ast.Subscript) and not is_new(node.value) \
                    or isinstance(node, ast.Name) and node.id == own \
                    or isinstance(node, ast.Attribute) and not (isinstance(node.value, ast.Name) and node.value.id == own):
                return False
        return True

    def _calls_only_read(self, function: ast.AST) -> bool:
        """Whether every call written in `function` only reads (_only_reads), with no copy or move to somewhere: what
        a path's `copy` writes is named by its argument, whatever its receiver reads as."""
        return all(self._only_reads(node) and not (isinstance(node.func, ast.Attribute)
                                                   and node.func.attr in PATH_TRANSFERS and (node.args or node.keywords))
                   for node in ast.walk(function) if isinstance(node, ast.Call))

    def _hands_on_a_writer(self) -> bool:
        """Whether a function or a lambda of the code that does more than read is named other than to be called."""
        if any(isinstance(node, ast.Lambda) and not self._calls_only_read(node) for node in self._nodes):
            return True
        called = {id(node.func) for node in self._calls}
        return any(id(read) not in called and (function := self._function(read)) is not None
                   and not self._calls_only_read(function)
                   for reads in self._reads.values() for read in reads)

    def _replaces_text_or_date(self, call: ast.Call, receiver: ast.AST) -> bool:
        """Whether a `replace` is a string's or a date's: it is given the old and the new text, or only the
        parts of a date, or its receiver is a value that is no path. A path's takes the one place it goes to."""
        return self._replaces_by_arguments(call) or self._not_a_path(receiver)

    @staticmethod
    def _replaces_by_arguments(call: ast.Call) -> bool:
        """Whether the arguments of a `replace` are a string's (the old and the new text) or a date's (parts)."""
        return len(call.args) >= 2 or (not call.args and bool(call.keywords)
                                       and all(keyword.arg in DATE_PARTS for keyword in call.keywords))

    def _not_a_path(self, node: ast.AST) -> bool:
        """Whether `node` is text, a date or a number: a constant, a sum, a call that gives one of those, or
        a name that is given only such values. The parts are read with a stack of this function's own, and a
        name met again adds none."""
        pending = [node]
        met: set[str] = set()
        while pending:
            part = pending.pop()
            if isinstance(part, (ast.Constant, ast.JoinedStr)):
                continue
            if isinstance(part, ast.BinOp) and not isinstance(part.op, ast.Div):
                continue
            if isinstance(part, ast.Name) and part.id not in met and self._values.get(part.id):
                met.add(part.id)
                pending.extend(self._values[part.id])
            elif isinstance(part, ast.Name) and part.id in met:
                continue
            elif isinstance(part, ast.Call) and (name := self._dotted(part.func)) is not None:
                if name not in TEXT_OR_DATE_CALLS:
                    return False
            elif isinstance(part, ast.Call) and isinstance(part.func, ast.Attribute):
                if part.func.attr in TEXT_OR_DATE_METHODS or (
                        part.func.attr == "replace" and self._replaces_by_arguments(part)):
                    continue
                if part.func.attr != "replace":
                    return False
                pending.append(part.func.value)
            else:
                return False
        return True

    def _transfers_path(self, function: ast.Attribute) -> bool:
        """Whether `function` is a copy or a move of what can be read as a path."""
        return function.attr in PATH_TRANSFERS and self._is_path(function.value)

    def _is_path(self, node: ast.AST) -> bool:
        """Whether `node` can be read as a path of pathlib, or as holding one: a path class called, what a path's
        methods and attributes give of it, a `/` with a path on a side, a name that any of its values makes one,
        what a function the code defines returns. A dict, a string and what the code does not hold are not. The
        parts are read with a stack of this function's own, and a name met again adds none."""
        pending = [node]
        met: set[str] = set()
        while pending:
            part = pending.pop()
            if isinstance(part, ast.Call):
                name = self._dotted(part.func)
                if name is None:
                    if isinstance(part.func, ast.Attribute) and part.func.attr in _PATH_STEPS:
                        pending.append(part.func.value)
                    continue
                owner, _, method = name.rpartition(".")
                if name in PATH_CLASSES or (owner in PATH_CLASSES and method in _PATH_CLASS_MAKERS):
                    return True
                if name in _KEEPS_PATHS:
                    pending.extend(part.args)
                elif (function := self._function(part.func)) is not None and name not in met:
                    met.add(name)
                    pending.extend(each.value for each in ast.walk(function)
                                   if isinstance(each, ast.Return) and each.value is not None)
                continue
            if (key := self._key(part)) is not None and key not in met:
                met.add(key)
                pending.extend(self._values.get(key, ()))
            if isinstance(part, ast.Attribute) and part.attr in _PATH_PARTS:
                pending.append(part.value)
            elif isinstance(part, ast.BinOp) and isinstance(part.op, ast.Div):
                pending.extend((part.left, part.right))
            elif isinstance(part, (ast.List, ast.Tuple, ast.Set)):
                pending.extend(part.elts)
            elif isinstance(part, ast.IfExp):
                pending.extend((part.body, part.orelse))
            elif isinstance(part, ast.BoolOp):
                pending.extend(part.values)
            elif isinstance(part, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
                pending.append(part.elt)
            elif isinstance(part, (ast.Subscript, ast.Starred, ast.NamedExpr, ast.Await)):
                pending.append(part.value)
        return False

    def _function(self, node: ast.AST) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
        """The function the code defines that a name stands for, through its aliases (`g = f`)."""
        if not isinstance(node, ast.Name):
            return None
        return self._functions.get(self._dotted(node) or "")

    def _dotted(self, node: ast.AST) -> str | None:
        """The dotted name a call's function stands for when it reads off an imported module or is a
        plain name (`osp.relpath` -> `os.path.relpath`), else None (a method of a value).

        A name an alias gives is followed to what it is given, and the attributes read off a module
        are put on after, from the inside out. The two are followed with a stack of this function's
        own (the attributes still to put on, and the aliases being followed, so a cycle stops), so
        that how long a chain of aliases or attributes runs does not reach the depth of the program's."""
        attributes: list[str] = []      # to put on the name found, the last to put on first
        following: list[str] = []       # the aliases being followed
        try:
            while True:
                if isinstance(node, ast.Name):
                    if node.id in self._aliases and node.id not in self._resolving:
                        self._resolving.add(node.id)
                        following.append(node.id)
                        node = self._aliases[node.id]
                        continue
                    if node.id in self._rebound:
                        found = None
                    else:
                        found = _canonical(self._modules[node.id]) if node.id in self._modules else node.id
                    break
                chain: list[str] = []
                root = node
                while isinstance(root, ast.Attribute):
                    chain.append(root.attr)
                    root = root.value
                if (isinstance(root, ast.Name) and root.id in self._modules and root.id not in self._values
                        and root.id not in self._rebound):
                    attributes += chain
                    node = root
                    continue
                found = None
                break
            for attribute in reversed(attributes):
                found = _canonical(f"{found}.{attribute}")
            return found
        finally:
            self._resolving.difference_update(following)

    def without_printed_text(self) -> str:
        texts = [arg for node in self._calls if self._prints(node) for arg in node.args if _plain_text(arg)]
        source = self._code.encode("utf-8", "surrogatepass")
        starts = [0]        # where each line starts, in bytes, as the tree counts its columns
        for line in source.splitlines(keepends=True):
            starts.append(starts[-1] + len(line))
        for text in sorted(texts, key=lambda node: (node.lineno, node.col_offset), reverse=True):
            start = starts[text.lineno - 1] + text.col_offset
            end = starts[text.end_lineno - 1] + text.end_col_offset
            source = source[:start] + b'""' + source[end:]
        return source.decode("utf-8", "surrogatepass")

    def _prints(self, call: ast.Call) -> bool:
        """Whether what `call` is handed goes to a standard stream as text: `print` with no `file=` or
        with a standard stream for it, a write to one, `sys.exit`. A `print` the code defines is not."""
        name = self._dotted(call.func)
        if name in ("sys.stdout.write", "sys.stderr.write", "sys.exit"):
            return True
        return name == "print" and "print" not in self._functions and all(
            keyword.arg is not None
            and (keyword.arg != "file" or self._dotted(keyword.value) in ("sys.stdout", "sys.stderr"))
            for keyword in call.keywords)

    def _targets(self, call: ast.Call, *, known_writes_only: bool = False, operands: bool = True) -> list[ast.AST]:
        """What `call` writes (see the module's docstring): what it writes itself, and what a function handed
        to it may write when the call runs it."""
        return [*self._own_targets(call, known_writes_only=known_writes_only, operands=operands), *self._run_on(call)]

    def _own_targets(self, call: ast.Call, *, known_writes_only: bool, operands: bool = True) -> list[ast.AST]:
        """What `call` writes itself; with `known_writes_only`, nothing for a call this module does not know
        as one that writes."""
        args = [*call.args, *(k.value for k in call.keywords)]
        name = self._dotted(call.func)
        if name is None and isinstance(call.func, ast.Attribute):
            method, receiver = call.func.attr, call.func.value
            # A logger writes where its handlers were set up to, not where it is handed a word.
            if isinstance(receiver, ast.Name) and receiver.id in self._loggers and method in _LOGGER_METHODS:
                return []
            # A string's replace takes the old and the new text, a date's the parts of the date; a path's takes
            # where it goes.
            if method in _receiver_writes() and not (method == "replace"
                                                     and self._replaces_text_or_date(call, receiver)):
                return [receiver, *(call.args[:1] if method in _receiver_moves() else [])]
            if self._transfers_path(call.func):
                goes = [*call.args[:1], *(k.value for k in call.keywords if k.arg in _PATH_TARGET_KEYWORDS)]
                return [*([receiver] if method in PATH_MOVES and goes else []), *goes]
            if method == "open":
                return [receiver] if _writes(call, 0) else []
            if method in PURE_METHODS or method in GROWS or method.startswith("is_") or known_writes_only:
                return []
            return args
        if self._defined_call(call) or self._runs_reading_lambda(call):
            return []
        if name in _opens():
            return [*call.args[:1], *(k.value for k in call.keywords if k.arg == "file")] if _writes(call, 1) else []
        if name is not None and (name in self._functions or _pure(name)):
            return []
        if name == "shutil.which" and self._runs_as_spelled():     # it only looks a program up
            return []
        if name is not None and (RUNS_COMMAND.fullmatch(name) or RUNS_COMMAND_TOO.fullmatch(name)):
            first = call.args[0] if call.args else None
            words = first.elts[1:] if isinstance(first, (ast.List, ast.Tuple)) and first.elts \
                else [first] if first is not None else []
            if (not operands and not self._names_a_writer) \
                    or self._runs_reading_list(call, known_writes_only=known_writes_only):
                return []
            return [*words, *call.args[1:], *(k.value for k in call.keywords if k.arg != "env")]
        # `Path.copy(source, target)`, called off the class, writes as the path's own method does
        owner, _, method = (name or "").rpartition(".")
        if known_writes_only and name not in _local_writes() | FOLDER_MOVES \
                and not (owner in PATH_CLASSES and method in PATH_TRANSFERS):
            return []
        return args

    @functools.cached_property
    def _loggers(self) -> frozenset[str]:
        """The names one plain assignment alone gives a logger of `logging.getLogger`, where the code does nothing with
        `logging` or with a logger that could make its method write what it is handed: of `logging` it takes only such
        loggers, `basicConfig` without a handler or a stream, and the levels, and it uses each logger only by calling
        its methods (_LOGGER_METHODS). A handler or a filter of the code's own, a method put on a logger and a
        `getLogger` put in the place of the real one leave no name here."""
        given = {name: value for name, value in self._given_once.items()
                 if isinstance(value, ast.Call) and self._dotted(value.func) == "logging.getLogger"}
        if not given:
            return frozenset()
        made = {id(value) for value in given.values()}
        for name, module in self._modules.items():
            if module != "logging" and not module.startswith("logging."):
                continue
            for read in self._reads.get(name, ()):
                part: ast.AST = read
                taken = module.partition(".")[2]        # `from logging import getLogger`: the name is the part
                if not taken:
                    part = self._parents[id(read)]
                    taken = part.attr if isinstance(part, ast.Attribute) else ""
                if taken.isupper():
                    continue
                call = self._parents[id(part)]
                if not (isinstance(call, ast.Call) and call.func is part and (
                        taken == "getLogger" and id(call) in made
                        or taken == "basicConfig" and not call.args
                        and all(keyword.arg in _PLAIN_LOGGING for keyword in call.keywords))):
                    return frozenset()
        for name in given:
            for read in self._reads.get(name, ()):
                method = self._parents[id(read)]
                if not (isinstance(method, ast.Attribute) and method.attr in _LOGGER_METHODS
                        and isinstance(call := self._parents[id(method)], ast.Call) and call.func is method):
                    return frozenset()
        return frozenset(given)

    @functools.cached_property
    def _names_a_writer(self) -> bool:
        """Whether a string of the code has a word that is the name of a program that puts files in place
        (_command_writers), with or without its folder (`cp`, `/bin/cp`): however the code builds the list it runs,
        the program is spelled somewhere in it, and what that program is handed is then a write of the code
        (`cp -R build/. scripts`)."""
        writers = _command_writers()
        return any(word.rpartition("/")[2] in writers for node in self._nodes
                   if isinstance(node, ast.Constant) and isinstance(node.value, str) for word in node.value.split())

    def _runs_reading_list(self, call: ast.Call, *, known_writes_only: bool) -> bool:
        """Whether `call` runs a command handed as a list that only reads (only_reads). Where only the calls known
        to write are counted, a list written there with no `shell=` or `**` is one only_reads takes with variables
        of its own (a `git config`). Any other counts only in a plain code (_plain): one of LIST_RUNNERS handed the
        list alone, written there or by a name one statement gives it and nothing else uses, and no option but
        PLAIN_RUN_KEYWORDS."""
        first = call.args[0] if call.args else None
        if known_writes_only and _spelled_list(first) and not any(k.arg in ("shell", None) for k in call.keywords) \
                and only_reads([self._word(each) for each in first.elts], True):
            return True
        if isinstance(first, ast.Name):
            first = self._given_alone(first.id)
        return _spelled_list(first) and self._dotted(call.func) in LIST_RUNNERS and len(call.args) == 1 \
            and all(k.arg in PLAIN_RUN_KEYWORDS for k in call.keywords) \
            and only_reads([self._held_word(each) for each in first.elts], False) \
            and self._runs_as_spelled()    # last: it walks the whole code, and few lists only read

    def _runs_as_spelled(self) -> bool:
        """Whether a call of the code does what its words say: the code is plain (_plain) and what it imports of
        the standard library is what runs (standard_imports_hold, asked each time: it depends on the line)."""
        return self._plain and standard_imports_hold()

    def _given_alone(self, name: str) -> ast.expr | None:
        """What the one statement that gives `name` a value gives it, where that statement gives it to `name` alone
        (`a = b = [...]` leaves the list a second name) and `name` is read once (_used_once)."""
        if not self._used_once(name):
            return None
        return next((node.value for node in self._nodes if isinstance(node, ast.Assign) and len(node.targets) == 1
                     and isinstance(node.targets[0], ast.Name) and node.targets[0].id == name), None)

    def _held_word(self, node: ast.expr) -> str:
        """The string `node` is: written there, or given alone to a name nothing else binds; else `_`."""
        if isinstance(node, ast.Name) and self._counts.get(node.id) == 1:
            node = next((given.value for given in self._nodes if isinstance(given, ast.Assign)
                         and any(isinstance(to, ast.Name) and to.id == node.id for to in given.targets)), node)
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else "_"

    @functools.cached_property
    def _plain(self) -> bool:
        """Whether nothing in the code can make a run of a list do other than the list spells: it imports only
        PLAIN_IMPORTS and binds each imported name once, looks no name up by a string and runs none (DYNAMIC, a
        dunder, `sys.modules`), reads no frame, writes or removes no attribute, hands no module on as a value and
        leaves the environment as it found it."""
        if any(self._counts.get(name) != 1 for name in self._modules):
            return False
        # the imports first: they tell most large modules apart before the whole of the code is walked
        for node in walked_of(self._tree, ast.Import, ast.ImportFrom):
            if isinstance(node, ast.Import):
                if any(alias.name not in PLAIN_IMPORTS for alias in node.names):
                    return False
            elif node.level or node.module not in PLAIN_IMPORTS or any(
                    alias.name == "*" or _reaches_in(alias.name)
                    or node.module == "sys" and alias.name not in SYS_DATA for alias in node.names):
                return False
        roots = {id(node.value) for node in self._nodes if isinstance(node, ast.Attribute)}
        for node in self._nodes:
            if isinstance(node, ast.Name):
                if node.id in DYNAMIC or node.id.startswith("__") and node.id not in PLAIN_DUNDERS:
                    return False
                if self._modules.get(node.id) in PLAIN_IMPORTS and id(node) not in roots:
                    return False
            elif isinstance(node, ast.Attribute):
                owner, _, rest = (self._dotted(node) or "").partition(".")
                if not isinstance(node.ctx, ast.Load) or _reaches_in(node.attr) \
                        or owner == "sys" and rest.partition(".")[0] not in SYS_DATA:
                    return False
        return not self._changes_environment

    @functools.cached_property
    def _changes_environment(self) -> bool:
        """Whether the code may change the variables the commands it runs inherit: it calls or hands on `os.putenv`
        or `os.unsetenv`, or names `os.environ` in any way but one that only reads it (a write, a `del`, another
        name for it, handing it to a function), or takes every name of `os` (`from os import *`)."""
        if any(isinstance(node, ast.ImportFrom) and node.module in ("os", "posix")
               and any(alias.name == "*" for alias in node.names) for node in self._nodes):
            return True
        read: set[int] = set()              # the nodes standing where they are only read
        for node in self._nodes:
            if isinstance(node, ast.Attribute) and node.attr in ENVIRON_READS:
                read.add(id(node.value))
            elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
                read.add(id(node.value))
            elif isinstance(node, ast.Compare) and all(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                read.update(map(id, node.comparators))
            elif isinstance(node, ast.Call) and self._dotted(node.func) == "dict":
                read.update(map(id, node.args))
            elif isinstance(node, ast.Dict):
                read.update(id(value) for key, value in zip(node.keys, node.values) if key is None)
            elif isinstance(node, (ast.For, ast.comprehension)):
                read.add(id(node.iter))
        return any(named in ENVIRON_SETTERS or named in ENVIRONS and id(node) not in read
                   for node in self._nodes if isinstance(node, (ast.Name, ast.Attribute))
                   for named in [self._dotted(node)])

    def _run_on(self, call: ast.Call) -> list[ast.AST]:
        """What a writing function handed to `call` may be run on: the other arguments and a method's receiver.
        Nothing for a call of a function of the code, which binds its parameters to the arguments."""
        if self._function(call.func) is not None or self._handed_functions(call.func):
            return []
        handed = [*call.args, *(k.value for k in call.keywords)]
        rest = [each for each in handed if not self._writes_when_run(each)]
        if len(rest) == len(handed):
            return []
        method = isinstance(call.func, ast.Attribute) and self._dotted(call.func) is None
        return [*([call.func.value] if method else []), *rest]

    def _writes_when_run(self, node: ast.AST) -> bool:
        """Whether `node` is a lambda or a function of the code that writes when it is run: written where it is
        handed, by a name, picked by a condition or wrapped by `functools.cmp_to_key`. It writes when its body
        makes a call known to write (what `known_writes_only` counts, and a write method called off a path's
        class), itself or in a function of the code it calls or hands on. A call this module does not know
        makes it no writer: a key or a replacement function calls many that write nothing. The parts are read
        with a stack of this function's own, each function once."""
        pending = [node]
        met: set[int] = set()
        while pending:
            part = pending.pop()
            if isinstance(part, ast.IfExp):
                pending.extend((part.body, part.orelse))
            elif isinstance(part, ast.BoolOp):
                pending.extend(part.values)
            elif isinstance(part, ast.Call) and self._dotted(part.func) == "functools.cmp_to_key":
                pending.extend(part.args)
            elif (function := self._lambda(part) or self._function(part)) is not None and id(function) not in met:
                met.add(id(function))
                for inner in ast.walk(function):
                    if not isinstance(inner, ast.Call):
                        continue
                    owner, _, method = (self._dotted(inner.func) or "").rpartition(".")
                    if (self._own_targets(inner, known_writes_only=True)
                            or owner in PATH_CLASSES and method in _receiver_writes()):
                        return True
                    pending.extend(each for each in (inner.func, *inner.args) if self._function(each) is not None)
        return False

    def _runs_reading_lambda(self, call: ast.Call) -> bool:
        """Whether `call` runs a lambda whose body only reads, on values that are no function: the lambda
        itself (`(lambda d: d.get("a"))(x)`), the one name it is given, or APPLIERS handed either."""
        function, handed = call.func, [*call.args, *(k.value for k in call.keywords)]
        if self._dotted(function) in APPLIERS and handed:
            function, *handed = handed
        if (function := self._lambda(function)) is None:
            return False
        if any(self._lambda(each) is not None or self._function(each) is not None for each in handed):
            return False        # what the body does with a function it is handed is not in the body
        return not any(isinstance(node, ast.NamedExpr)      # a name it binds carries a value out unseen
                       or isinstance(node, ast.Call) and not self._only_reads(node)
                       for node in ast.walk(function.body))

    def _lambda(self, node: ast.AST) -> ast.Lambda | None:
        """The lambda `node` is, or the one a name stands for that is bound once and given only that."""
        if isinstance(node, ast.Name) and self._counts.get(node.id) == 1:
            given = self._values.get(node.id, [])
            node = given[0] if len(given) == 1 else node
        return node if isinstance(node, ast.Lambda) else None

    def _only_reads(self, call: ast.Call) -> bool:
        """Whether `call` is known to write no file and run nothing it is handed: a pure function, a pure
        method (`replace` only as a string's or a date's) or an `open` that reads."""
        name = self._dotted(call.func)
        if name is None:
            if not isinstance(call.func, ast.Attribute):
                return False
            method = call.func.attr
            if method == "open":
                return not _writes(call, 0)
            if method == "replace" and not self._replaces_by_arguments(call):
                return False
            if (call.args or call.keywords) and self._transfers_path(call.func):
                return False
            return method in PURE_METHODS or method in GROWS or method.startswith("is_")
        if name in _opens():
            return not _writes(call, 1)
        return name not in self._functions and _pure(name)

    def asking_lists(self) -> list[ast.List | ast.Tuple]:
        """The lists of words that call the guard's hook with `may-read` (ASKS_THE_HOOK): one handed to a call that
        runs a command, or one such a call is handed by name when nothing else uses the name (a list the code also
        reads elsewhere, `open(command[1], "w")`, keeps its words)."""
        found: list[ast.List | ast.Tuple] = []
        for call in self._calls:
            name = self._dotted(call.func)
            if name is None or not (RUNS_COMMAND.fullmatch(name) or RUNS_COMMAND_TOO.fullmatch(name)):
                continue
            first = call.args[0] if call.args else None
            if isinstance(first, ast.Name) and self._used_once(first.id):
                first = self._value(first)
            if isinstance(first, (ast.List, ast.Tuple)) and self._asks_the_hook(first) and first not in found:
                found.append(first)
        return found

    def _used_once(self, name: str) -> bool:
        """Whether `name` is bound once and read once in the code, so what it holds goes to one place."""
        reads = sum(isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load)
                    for node in self._nodes)
        return reads == 1 and self._counts.get(name) == 1

    def _asks_the_hook(self, line: ast.AST | None) -> bool:
        """Whether a command line (a list of words) runs the guard's hook with `may-read`: Python, then a word that
        is the hook as the deployment placed it (ASKS_THE_HOOK), then the word `may-read`. The words after that
        are the paths asked about. A command line that does more than ask (`child add`, no command, a hook that
        was changed by hand) is not one."""
        if not isinstance(line, (ast.List, ast.Tuple)) or len(line.elts) < 3:
            return False
        program, hook, command = line.elts[:3]
        if self._word(command) != ASKS_THE_HOOK or isinstance(hook, ast.Starred) or isinstance(program, ast.Starred):
            return False
        if self._dotted(program) != "sys.executable" and not _is_an_interpreter(self._word(program)):
            return False
        parts: list[str] = []
        self._sources(hook, set(), parts)
        return is_the_guard_hook("\n".join(parts))

    def _as_written(self, node: ast.AST, seen: set[int], names: list[str]) -> None:
        """Add to `names` each string `node` stands for as it is: a string constant, a path made of one
        string constant (`Path("a")`), such a path with strings joined on by `/`, or what a name is
        given of those.

        The parts are read with a stack of this function's own, so that how long a chain of names or
        of `/` runs does not reach the depth of the program's; each node, and each name's values
        (however often the name is written), are read once. `seen` holds the nodes read and the
        lists of values read whole."""
        stack: list[tuple[Iterator[ast.AST], list[str], str | None, list[str]]] = []
        unread: dict[int, Iterator[ast.AST]] = {}   # a name's values not yet read, shared by its places

        def enter(part: ast.AST, into: list[str]) -> tuple[Iterator[ast.AST], list[str], str | None, list[str]] | None:
            """What follows `part` as the parts to read, where they add to, the string a `/` puts on
            what they gave, and where that goes; None when `part` was read or has no parts."""
            if id(part) in seen:
                return None
            seen.add(id(part))
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                into.append(part.value)
            elif (isinstance(part, ast.Call) and len(part.args) == 1 and not part.keywords
                  and self._dotted(part.func) in PATH_MAKERS):
                return iter([part.args[0]]), into, None, into
            elif (isinstance(part, ast.BinOp) and isinstance(part.op, ast.Div)
                  and isinstance(part.right, ast.Constant) and isinstance(part.right.value, str)):
                return iter([part.left]), [], part.right.value, into
            elif isinstance(part, ast.Name) and (values := self._values_at(part, part.id)) and id(values) not in seen:
                return read_whole(values), into, None, into
            return None

        def read_whole(values: list[ast.AST]) -> Iterator[ast.AST]:
            yield from unread.setdefault(id(values), iter(values))
            seen.add(id(values))

        if (frame := enter(node, names)) is not None:
            stack.append(frame)
        while stack:
            parts, into, suffix, outer = stack[-1]
            for part in parts:
                if (inner := enter(part, into)) is not None:
                    stack.append(inner)
                    break
            else:
                stack.pop()
                if suffix is not None:
                    outer += [f"{base.rstrip('/')}/{suffix}" for base in into]

    def git_skip(self) -> str | None:
        runs = [call for call in self._calls if self._runs_command(call)]
        if not runs:
            return None
        program_wide = self._environment_settings()
        for call in runs:
            strings: list[str] = []
            self._all_strings(call, set(), strings)
            if not any(GIT_WORD.search(text) for text in strings):
                continue
            if found := next((m.group(0) for text in strings if (m := GIT_SKIP.search(text))), None):
                return found
            if program_wide:
                return program_wide
        return None

    def _runs_command(self, call: ast.Call) -> bool:
        """Whether `call` runs a command, or is made by name and may (`exec`, `getattr(...)(...)`)."""
        name = self._dotted(call.func)
        if name and (RUNS_COMMAND.fullmatch(name) or RUNS_COMMAND_TOO.fullmatch(name) or name in DYNAMIC):
            return True
        return any(isinstance(inner, ast.Call) and self._dotted(inner.func) in DYNAMIC | {"__import__"}
                   for inner in ast.walk(call.func))

    def _environment_settings(self) -> str | None:
        """A variable of GIT_SKIP the code sets for the whole program (`os.environ["GIT_CONFIG_COUNT"] = "1"`,
        `os.putenv`, `os.environ.update(...)` / `setdefault`), or None."""
        for node in self._nodes:
            keys: list[ast.AST] = []
            if isinstance(node, (ast.Assign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                keys += [t.slice for t in targets
                         if isinstance(t, ast.Subscript) and self._dotted(t.value) == "os.environ"]
            elif isinstance(node, ast.Call):
                name = self._dotted(node.func)
                if name == "os.putenv" and node.args:
                    keys.append(node.args[0])
                elif name in ("os.environ.update", "os.environ.setdefault"):
                    keys += [*node.args[:1], *(ast.Constant(k.arg) for k in node.keywords if k.arg)]
            strings: list[str] = []
            for key in keys:
                self._all_strings(key, set(), strings)
            if found := next((m.group(0) for text in strings if (m := GIT_SKIP.search(text))), None):
                return found
        return None

    def _all_strings(self, node: ast.AST, seen: set[int], strings: list[str]) -> None:
        """Every string constant `node` holds, and those of the values its names were given where a
        value is written out of strings (BUILT_OF): a name given a call, a name or anything else is not
        followed, so a large module's other constants under the same name stay out."""
        if id(node) in seen:
            return
        seen.add(id(node))
        for inner in ast.walk(node):
            if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                strings.append(inner.value)
            elif isinstance(inner, ast.Name):
                for value in self._values.get(inner.id, []):
                    if all(isinstance(part, BUILT_OF) for part in ast.walk(value)):
                        self._all_strings(value, seen, strings)

    def commands_run(self) -> list[str]:
        lines: list[str] = []
        for call in self._calls:
            name = self._dotted(call.func)
            if not name or not RUNS_COMMAND.fullmatch(name):
                continue
            words = self._command_words(name, call)
            if words is None:
                continue
            env = next((k.value for k in call.keywords if k.arg == "env"), None)
            settings = [f"{self._word(key)}={self._word(value)}" for key, value in
                        zip(env.keys, env.values) if key is not None] if isinstance(env, ast.Dict) else []
            lines.append(" ".join([*map(shlex.quote, settings), words]))
        return lines

    def _command_words(self, name: str, call: ast.Call) -> str | None:
        """The command line `call` runs, as a shell reads it, or None when it cannot be told."""
        method = name.rsplit(".", 1)[-1]
        args = list(call.args)
        given = next((k.value for k in call.keywords if k.arg == "args"), None)
        if name.startswith("subprocess."):
            line = args[0] if args else given
        elif method.startswith(("exec", "spawn", "posix_spawn")):
            skip = 2 if method.startswith("spawn") else 1
            if method.endswith(("v", "vp", "ve", "vpe")) or method.startswith("posix_spawn"):
                line = args[skip] if len(args) > skip else None
            else:
                line = ast.List(elts=args[skip:], ctx=ast.Load())
        else:
            line = args[0] if args else None
        line = self._value(line)
        if isinstance(line, (ast.List, ast.Tuple)):
            return " ".join(shlex.quote(self._word(word)) for word in line.elts)
        if isinstance(line, ast.Constant) and isinstance(line.value, str):
            return line.value
        return None

    def _value(self, node: ast.AST | None) -> ast.AST | None:
        """`node`, or the one value a name standing for it was given."""
        seen: set[str] = set()
        while isinstance(node, ast.Name) and node.id not in seen and len(self._values.get(node.id, [])) == 1:
            seen.add(node.id)
            node = self._values[node.id][0]
        return node

    def _word(self, node: ast.AST) -> str:
        """The word `node` stands for when it is a string the code holds, else `_`."""
        node = self._value(node)
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else "_"

    def _known_strings(self, node: ast.AST, seen: set[int], names: list[str]) -> None:
        """Add to `names` every string constant `node` is made of, through the values its names were
        given, containers, operators and the calls known to only turn values into others. A call this
        module does not know places what it is handed itself, so its arguments are left out. A value
        put together (`a / "b"`, `os.path.join(a, "b")`) from something the code does not hold
        (`Path(__file__).parent`) is a path under that something: its strings are pieces, not names.

        The parts are read with a stack of its own, so that how deep the code nests, or how long a
        chain of names runs, does not reach the depth of the program's; each node, each value of a name
        (however often the name is written) and each shape of a put-together value (_is_held) is read once.
        `seen` holds the nodes read and the lists of values read whole."""
        stack: list[Iterator[ast.AST]] = []
        unread: dict[int, Iterator[ast.AST]] = {}   # a name's values not yet read, shared by its places
        def enter(part: ast.AST) -> Iterator[ast.AST] | None:
            """The parts `part` is made of that are read next, or None when it has none or was read."""
            if id(part) in seen:
                return None
            seen.add(id(part))
            if isinstance(part, (ast.BinOp, ast.Call)) and not self._is_held(part):
                return None
            if (path := self._joined(part)) is not None:
                names.append(path)
                return None
            if isinstance(part, ast.Constant):
                if isinstance(part.value, str):
                    names.append(part.value)
                return None
            if isinstance(part, ast.Name):
                return given(part)
            if isinstance(part, ast.Call):
                name = self._dotted(part.func)
                if name is None and isinstance(part.func, ast.Attribute) and part.func.attr in PURE_METHODS:
                    if part.args and part.args[0] in self._tested_for:
                        return iter([part.func.value])
                    # what `with_suffix` is handed is the end of a name, never a file of its own
                    return iter([part.func.value]) if part.func.attr == "with_suffix" else handed(part, part.func.value)
                if name is None or name in self._functions or not (name in PATH_MAKERS or _pure(name)):
                    return None
                return handed(part)
            return iter(list(ast.iter_child_nodes(part)))

        def given(name: ast.Name) -> Iterator[ast.AST] | None:
            values = self._values_at(name, name.id)
            if not values or id(values) in seen:
                return None
            return read_whole(values)

        def read_whole(values: list[ast.AST]) -> Iterator[ast.AST]:
            yield from unread.setdefault(id(values), iter(values))
            seen.add(id(values))

        def handed(call: ast.Call, receiver: ast.AST | None = None) -> Iterator[ast.AST]:
            if receiver is not None:
                yield receiver
            yield from (*call.args, *(k.value for k in call.keywords))

        if (parts := enter(node)) is not None:
            stack.append(parts)
        while stack:
            for part in stack[-1]:
                if (inner := enter(part)) is not None:
                    stack.append(inner)
                    break
            else:
                stack.pop()

    def _is_held(self, node: ast.AST) -> bool:
        """_held, asked once for each node and each shape however many targets reach it."""
        if (answer := self._held_nodes.get(node)) is None:
            shape = ast.dump(node)
            if (answer := self._held_shapes.get(shape)) is None:
                answer = self._held_shapes[shape] = self._held(node, frozenset())
            self._held_nodes[node] = answer
        return answer

    @functools.cached_property
    def _tested_for(self) -> frozenset[ast.AST]:
        """The first arguments of `startswith` and `endswith` that are a string, or a tuple of strings, written out: the
        value is asked whether it begins or ends so, and no path is made of them. None where the code gives either
        name a meaning of its own: a function, a name of a class's body or an attribute put on a value."""
        put_on = (node.attr for node in walked_of(self._tree, ast.Attribute) if isinstance(node.ctx, ast.Store))
        if not _TESTS.isdisjoint(self._counts) or not _TESTS.isdisjoint(put_on):
            return frozenset()
        found: list[ast.AST] = []
        for call in self._calls:
            if isinstance(call.func, ast.Attribute) and call.func.attr in _TESTS and call.args \
                    and self._dotted(call.func) is None:
                tested = call.args[0]
                words = tested.elts if isinstance(tested, ast.Tuple) else [tested]
                if all(isinstance(word, ast.Constant) and isinstance(word.value, (str, bytes)) for word in words):
                    found.append(tested)
        return frozenset(found)

    @functools.cached_property
    def _code_without_tests(self) -> str:
        """The code with each string of _tested_for written as an empty one, padded to the length it had, so that every
        node stands where the tree says. A string over more than one line stays as it is."""
        words = [word for tested in self._tested_for
                 for word in (tested.elts if isinstance(tested, ast.Tuple) else [tested])
                 if word.lineno == word.end_lineno]
        if not words:
            return self._code
        lines = _lines_of(self._code)
        for word in words:
            line = lines[word.lineno - 1].encode()
            blank = b'""'.ljust(word.end_col_offset - word.col_offset)
            lines[word.lineno - 1] = (line[:word.col_offset] + blank + line[word.end_col_offset:]).decode()
        return "".join(lines)

    def _joined(self, node: ast.AST) -> str | None:
        """The one path `node` puts together of names and strings where the code leaves no doubt of it
        (`ROOT / "config/x"` with `ROOT = Path.home() / "platform"` is `~/platform/config/x`): each name in it is
        given once, by a plain assignment, and each call only joins or spells a path. What such a path goes through on
        the way (`ROOT`) is then nothing the code writes. None for anything else (a name given twice, a parameter, a
        loop's name, a choice between two values, a value the program takes in), and for a node that puts no name
        together."""
        if not isinstance(node, (ast.BinOp, ast.JoinedStr, ast.Call)):
            return None
        pieces = 0
        named = False

        def text(part: ast.AST) -> str | None:
            nonlocal pieces, named
            pieces += 1
            if pieces > JOINED_PIECES:
                return None
            if isinstance(part, ast.Constant):
                return part.value if isinstance(part.value, str) else None
            if isinstance(part, ast.Name):
                named = True
                given = self._given_once.get(part.id)
                return None if given is None else text(given)
            if isinstance(part, ast.BinOp) and isinstance(part.op, (ast.Add, ast.Div)):
                if (left := text(part.left)) is None or (right := text(part.right)) is None:
                    return None
                return left + right if isinstance(part.op, ast.Add) else posixpath.join(left, right)
            if isinstance(part, ast.JoinedStr):
                return together(part.values, "".join)
            if isinstance(part, ast.FormattedValue):
                return text(part.value) if part.conversion == -1 and part.format_spec is None else None
            if not isinstance(part, ast.Call) or part.keywords:
                return None
            name = self._dotted(part.func)
            if name is None:
                if not isinstance(part.func, ast.Attribute):
                    return None
                if part.func.attr == "joinpath":
                    return together([part.func.value, *part.args], lambda found: posixpath.join(*found))
                return text(part.func.value) if part.func.attr in _SAME_PATH and not part.args else None
            if name in self._functions:      # a function the code defines under the name may give anything
                return None
            if name == "pathlib.Path.home" and not part.args:
                return "~"
            if name in _SPELLING_CALLS and len(part.args) == 1:
                return text(part.args[0])
            if (name in PATH_MAKERS or name == "posixpath.join") and part.args:
                return together(part.args, lambda found: posixpath.join(*found))
            return None

        def together(parts: list[ast.expr], join: Callable[[list[str]], str]) -> str | None:
            found: list[str] = []
            for each in parts:
                if (piece := text(each)) is None:
                    return None
                found.append(piece)
            return join(found)

        path = text(node)
        return path if named else None

    def _sources(self, node: ast.AST, seen: set[int], parts: list[str], name: str | None = None, *,
                 joined: bool = False) -> None:
        """Add the source of `node`, and of every value its names were given, to `parts`. A value is
        given as `name = value`, so a reader of the parts still sees which name stands for it (`h =
        Path.home()` and `h / "a"`). A function the code defines, handed on without being called, adds
        its whole definition: what it is handed to may read its annotations and defaults or run its body
        (`typing.get_type_hints(f)`). With `joined`, for the targets of calls, a path put together that the code settles
        (_joined) is given as that one path, and what it was put together from is not followed; and a string that is
        only tested for (_tested_for) is left out of the source.

        The parts are read with a stack of its own, so that how long a chain of names runs does not
        reach the depth of the program's; each node, each value of a name (however often the name is
        written) and each returned value of a function is read once. `seen` holds the nodes read, the
        lists of values read whole, the arguments of a function whose annotations were added and the
        body of one whose returned values were read."""
        stack: list[Iterator[tuple[ast.AST, str | None]]] = []
        unread: dict[int, Iterator[tuple[ast.AST, str | None]]] = {}   # values not yet read, shared by the places
        lines: list[str] = []                                          # the code's lines, split on the first use

        def source_of(part: ast.AST) -> str | None:
            """`ast.get_source_segment` for the code split into lines once (it splits the whole code at
            each call)."""
            end_line, end_column = getattr(part, "end_lineno", None), getattr(part, "end_col_offset", None)
            if end_line is None or end_column is None:
                return None
            if not lines:
                lines.extend(_lines_of(self._code_without_tests if joined else self._code))
            first, last = part.lineno - 1, end_line - 1
            if first == last:
                return lines[first].encode()[part.col_offset:end_column].decode()
            return (lines[first].encode()[part.col_offset:].decode() + "".join(lines[first + 1:last])
                    + lines[last].encode()[:end_column].decode())

        def enter(part: ast.AST, label: str | None) -> Iterator[tuple[ast.AST, str | None]] | None:
            """The parts that follow `part`, or None when `part` was read or is a path the code settles."""
            if id(part) in seen:
                return None
            seen.add(id(part))
            path = self._joined(part) if joined else None
            if source := source_of(part) if path is None else _path_source(path):
                parts.append(f"{label} = {source}" if label else source)
            return follow(part) if path is None else None

        def follow(part: ast.AST) -> Iterator[tuple[ast.AST, str | None]]:
            for inner in ast.walk(part):
                key = self._key(inner) if isinstance(inner, (ast.Name, ast.Attribute)) else None
                if key and (values := self._values_at(inner, key)) and id(values) not in seen:
                    if id(values) not in unread:
                        unread[id(values)] = iter([(value, key) for value in values])
                    yield from unread[id(values)]
                    seen.add(id(values))
                if id(inner) not in self._called and (function := self._function(inner)) is not None:
                    yield function, None
                    if id(function.args) not in seen:
                        seen.add(id(function.args))
                        parts.extend(_string_annotations(function))
                if (isinstance(inner, ast.Call) and (function := self._function(inner.func)) is not None
                        and id(function.body) not in seen):
                    if id(function.body) not in unread:
                        unread[id(function.body)] = iter([(sub.value, None) for sub in ast.walk(function)
                                                          if isinstance(sub, ast.Return) and sub.value is not None])
                    yield from unread[id(function.body)]
                    seen.add(id(function.body))

        if (follows := enter(node, name)) is not None:
            stack.append(follows)
        while stack:
            for part, label in stack[-1]:
                if (follows := enter(part, label)) is not None:
                    stack.append(follows)
                    break
            else:
                stack.pop()


#: The keywords of `ArgumentParser(...)` that change nothing in how the words are taken.
_PARSER_KEYWORDS = frozenset({"prog", "description", "epilog", "usage", "formatter_class", "add_help",
                              "allow_abbrev"})
#: The keywords of `add_argument(...)` the reading of a parser follows (`help` and `metavar` change nothing
#: in how the words are taken; `type` is followed for `str`, which leaves a word as the text it is, and for
#: `pathlib.Path`, which makes a path of it).
_ARGUMENT_KEYWORDS = frozenset({"dest", "nargs", "action", "default", "const", "required", "choices", "type",
                                "help", "metavar"})
_ARGUMENT_ACTIONS = ("store", "store_const", "store_true", "store_false", "append", "count")
#: The methods of a list that only read it: the words stay where they are after them.
_ARGV_READS = frozenset({"index", "count", "copy"})
#: Modules and attributes that reach a value without naming it (every object the interpreter holds, a frame's
#: names, a namespace): through them the code may change `sys.argv` where the reading does not see it.
_REACHES_UNSEEN_MODULES = frozenset({"gc", "ctypes", "inspect"})
_REACHES_UNSEEN_ATTRIBUTES = frozenset({"__dict__", "__globals__", "__builtins__", "f_globals", "f_locals",
                                        "f_back", "modules"})


class _PathWord(typing.NamedTuple):
    """A word an option of `type=pathlib.Path` took out: the path `maker` (the code's own name for the type)
    makes of `word`, which is how argparse hands it to the code."""

    maker: ast.expr
    word: str


class _WordsRefused(Exception):
    """The parser the reading built would have refused the words it was given (argparse exits)."""


class _WordParser(argparse.ArgumentParser):
    """An `argparse` parser that raises instead of printing and exiting, so the words can be tried on it."""

    def error(self, message: str) -> typing.NoReturn:
        raise _WordsRefused(message)


class _Walked:
    """A tree of code read for its arguments, walked once: its nodes in the order `ast.walk` gives them, the parent
    of each (by `id`), how many bindings each name has and what each import binds."""

    def __init__(self, tree: ast.Module) -> None:
        self.nodes = list(ast.walk(tree))
        self.parents = {id(child): parent for parent in self.nodes for child in ast.iter_child_nodes(parent)}
        self.counts = _binding_counts(self.nodes)
        self.imported = _import_names(self.nodes)


class _Arguments(ast.NodeTransformer):
    """Writes the words a command hands the code out as the strings they stand for: `sys.argv[n]` and
    `sys.argv[a:b]` (also `argv` taken from `sys`), the names a tuple of names takes from them
    (`_, rec, out = sys.argv`), and the options of an `argparse` parser (`args.out`, `vars(args)["out"]`).
    `sys.argv[0]` is the script's name, which is none of the words. What the reading cannot follow
    (a name that takes the rest of the words, a parser built another way or passed on) is left as it is."""

    def __init__(self, words: list[str]) -> None:
        self._argv = ["", *words]
        self._modules: set[str] = set()
        self._names: set[str] = set()
        self._spaces: dict[str, dict[str, ast.expr]] = {}   # a name given parse_args() -> option name -> its word

    def visit_Module(self, node: ast.Module) -> ast.AST:
        walked = _Walked(node)
        for found in walked.nodes:
            if isinstance(found, ast.Import):
                self._modules.update(alias.asname or alias.name for alias in found.names if alias.name == "sys")
            elif isinstance(found, ast.ImportFrom) and found.module == "sys":
                self._names.update(alias.asname or alias.name for alias in found.names if alias.name == "argv")
        if self._words_may_change(walked):
            return node
        self._spaces = self._parsed_options(walked)
        return self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> ast.AST | list[ast.stmt]:
        """`a, b = sys.argv[1:]` as an assignment for each name, with the word at its place. A name that
        takes the rest (`_, *rest = sys.argv`) is given what the whole was given, which no word is told from."""
        target = node.targets[0] if len(node.targets) == 1 else None
        words = self._words_of(node.value)
        if not isinstance(target, (ast.Tuple, ast.List)) or words is None or not all(
                isinstance(element.value if isinstance(element, ast.Starred) else element, ast.Name)
                for element in target.elts):
            return self.generic_visit(node)
        starred = [at for at, element in enumerate(target.elts) if isinstance(element, ast.Starred)]
        before = starred[0] if starred else len(target.elts)
        after = len(target.elts) - before - 1 if starred else 0
        if len(starred) > 1 or (len(words) < before + after if starred else len(words) != before):
            return self.generic_visit(node)
        given: list[tuple[ast.expr, ast.expr]] = [
            *((element, ast.Constant(words[at])) for at, element in enumerate(target.elts[:before])),
            *(((target.elts[before].value, node.value),) if starred else ()),
            *((element, ast.Constant(words[len(words) - after + at]))
              for at, element in enumerate(target.elts[before + 1:]))]
        return [ast.copy_location(ast.Assign(targets=[ast.Name(name.id, ast.Store())], value=value), node)
                for name, value in given]

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        if (isinstance(node.ctx, ast.Load) and isinstance(node.value, ast.Name)
                and node.attr in self._spaces.get(node.value.id, {})):
            return self._spaces[node.value.id][node.attr]
        return self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        if (named := self._vars_name(node)) is not None:
            return self._spaces[named[0]][named[1]]
        if self._is_argv(node.value):
            index = node.slice
            if isinstance(index, ast.Constant) and isinstance(index.value, int):
                try:
                    return ast.Constant(self._argv[index.value])
                except IndexError:
                    return ast.Constant("")
            if (words := self._words_of(node)) is not None:
                return ast.List([ast.Constant(word) for word in words], ast.Load())
        return self.generic_visit(node)

    def _is_argv(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Name):
            return node.id in self._names
        return (isinstance(node, ast.Attribute) and node.attr == "argv"
                and isinstance(node.value, ast.Name) and node.value.id in self._modules)

    def _words_may_change(self, walked: _Walked) -> bool:
        """Whether the code may change `sys.argv` (or a name it takes from `sys`), so that no word can be told by
        its place: it binds such a name again, uses it any way but to read it (`_only_read`: an assignment to
        it or to a part of it, `del`, `+=`, a method of a list that changes it, handing it on), names `argv`
        another way (`os.sys.argv`, `setattr(sys, "argv", ...)`, `from sys import *`), hands `sys` itself on,
        or reaches values without naming them (`globals()`, `sys.modules`, `__dict__`, `gc`, `inspect`)."""
        parents, counts, imported = walked.parents, walked.counts, walked.imported
        import_counts: dict[str, int] = {}      # a name bound to `sys` or `sys.argv` -> how many imports bind it
        for node in walked.nodes:
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
                taken = [alias.asname or alias.name for alias in node.names if alias.name == "sys"]
            elif isinstance(node, ast.ImportFrom):
                if node.module == "sys" and any(alias.name == "*" for alias in node.names):
                    return True
                modules = [node.module or ""]
                taken = [alias.asname or alias.name for alias in node.names
                         if node.module == "sys" and alias.name == "argv"]
            else:
                continue
            if any(module.split(".")[0] in _REACHES_UNSEEN_MODULES for module in modules):
                return True
            for name in taken:
                import_counts[name] = import_counts.get(name, 0) + 1
        if any(counts.get(name) != import_counts.get(name) for name in self._modules | self._names):
            return True
        for node in walked.nodes:
            parent = parents.get(id(node))
            if self._is_argv(node):
                if not self._only_read(node, parents, counts):
                    return True
            elif isinstance(node, ast.Attribute) and (node.attr == "argv" or node.attr in _REACHES_UNSEEN_ATTRIBUTES):
                return True
            elif isinstance(node, ast.Name) and node.id in self._modules:
                if not (isinstance(parent, ast.Attribute) and parent.value is node and not parent.attr.startswith("_")):
                    return True
            elif isinstance(node, ast.Name) and node.id in DYNAMIC and node.id not in counts:
                handed = parent.args if isinstance(parent, ast.Call) and parent.func is node else []
                if not (node.id == "vars" and len(handed) == 1 and isinstance(handed[0], ast.Name)
                        and handed[0].id not in imported):
                    return True
            elif (isinstance(node, ast.Constant) and isinstance(node.value, str) and "argv" in node.value
                  and not isinstance(parent, ast.Expr)):
                return True
        return False

    def _only_read(self, node: ast.AST, parents: dict[int, ast.AST], counts: dict[str, int]) -> bool:
        """Whether this use of `sys.argv` (or a name taken from it) reads the words and hands on nothing that
        could change them: an index or a slice of it read, a tuple of names it is unpacked into, a loop over it,
        a test of what it holds, a text made of it, a method of a list that only reads (`index`, `count`,
        `copy`), or a builtin known to only read what it is handed (`len`, `sorted`, `print`, `" ".join`)."""
        if not isinstance(getattr(node, "ctx", None), ast.Load):
            return False
        parent = parents.get(id(node))
        if isinstance(parent, ast.Starred):
            node, parent = parent, parents.get(id(parent))
        if isinstance(parent, ast.Subscript):
            return parent.value is node and isinstance(parent.ctx, ast.Load)
        if isinstance(parent, ast.Assign):
            return parent.value is node and all(isinstance(target, (ast.Tuple, ast.List)) for target in parent.targets)
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)):
            return parent.iter is node
        if isinstance(parent, (ast.Compare, ast.FormattedValue)):
            return True
        if isinstance(parent, ast.Attribute):
            call = parents.get(id(parent))
            return parent.attr in _ARGV_READS and isinstance(call, ast.Call) and call.func is parent
        if isinstance(parent, ast.Call) and any(argument is node for argument in parent.args):
            function = parent.func
            return (isinstance(function, ast.Name) and function.id in PURE_FUNCTIONS and function.id not in counts) \
                or (isinstance(function, ast.Attribute) and function.attr == "join"
                    and isinstance(function.value, ast.Constant) and isinstance(function.value.value, str))
        return False

    def _words_of(self, node: ast.AST) -> list[str] | None:
        """The words `node` stands for when it is `sys.argv` or a slice of it with literal bounds, else None."""
        if self._is_argv(node):
            return list(self._argv)
        if isinstance(node, ast.Subscript) and self._is_argv(node.value) and isinstance(node.slice, ast.Slice) \
                and (bounds := _slice_of(node.slice)) is not None:
            return self._argv[bounds]
        return None

    def _vars_name(self, node: ast.Subscript) -> tuple[str, str] | None:
        """The name and the option of `vars(name)["option"]` when the reading knows that option's word."""
        call, key = node.value, node.slice
        if (isinstance(node.ctx, ast.Load) and isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                and call.func.id == "vars" and len(call.args) == 1 and not call.keywords
                and isinstance(call.args[0], ast.Name) and isinstance(key, ast.Constant)
                and key.value in self._spaces.get(call.args[0].id, {})):
            return call.args[0].id, key.value
        return None

    def _parsed_options(self, walked: _Walked) -> dict[str, dict[str, ast.expr]]:
        """The word each option of an `argparse` parser takes from the words, by the name of the result of its
        `parse_args()`. The parser must be built the plain way: made once, given its options by `add_argument`
        statements of literal arguments that stand in the same body as the `parse_args()` and are not
        inside a branch, a loop or a `try`, and used for nothing else; the result must be used only for its
        options (`args.out`, `vars(args)["out"]`) and never bound again. The words are tried on a parser
        built from those calls, which is what argparse takes from them (a default, a flag, an
        abbreviation). Empty when any of that is not so, or the parser would refuse the words."""
        parents, counts, imported = walked.parents, walked.counts, walked.imported

        def imports(node: ast.AST) -> str | None:
            """The dotted name of the module's thing `node` reads off an import bound once."""
            if isinstance(node, ast.Name):
                return imported.get(node.id) if counts.get(node.id) == 1 else None
            if isinstance(node, ast.Attribute) and (owner := imports(node.value)) is not None:
                return f"{owner}.{node.attr}"
            return None

        def text_type(node: ast.AST) -> bool:
            """Whether `node` is `str`, the type that leaves a word as the text it is."""
            return isinstance(node, ast.Name) and node.id == "str" and "str" not in counts

        makers = [call for call in walked.nodes
                  if isinstance(call, ast.Call) and imports(call.func) == "argparse.ArgumentParser"]
        if len(makers) != 1:
            return {}
        maker = makers[0]
        made = parents[id(maker)]
        scope = parents[id(made)]
        if not (isinstance(made, ast.Assign) and len(made.targets) == 1 and isinstance(made.targets[0], ast.Name)
                and isinstance(scope, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef))) \
                or maker.args or any(keyword.arg not in _PARSER_KEYWORDS for keyword in maker.keywords):
            return {}
        parser_name = made.targets[0].id
        abbreviations = next((k.value for k in maker.keywords if k.arg == "allow_abbrev"), ast.Constant(True))
        if counts.get(parser_name) != 1 or not (isinstance(abbreviations, ast.Constant)
                                                and isinstance(abbreviations.value, bool)):
            return {}
        additions: list[ast.Call] = []
        parses: list[ast.Call] = []
        for use in (n for n in walked.nodes if isinstance(n, ast.Name) and n.id == parser_name):
            method, call = parents[id(use)], parents.get(id(parents[id(use)]))
            if isinstance(use.ctx, ast.Store):
                if made.targets[0] is not use:
                    return {}
            elif (isinstance(method, ast.Attribute) and method.attr in ("add_argument", "parse_args")
                  and isinstance(call, ast.Call) and call.func is method):
                (additions if method.attr == "add_argument" else parses).append(call)
            else:
                return {}
        if len(parses) != 1 or not additions:
            return {}
        parse = parses[0]
        result = parents[id(parse)]
        if not (isinstance(result, ast.Assign) and len(result.targets) == 1 and isinstance(result.targets[0], ast.Name)
                and parents[id(result)] is scope and counts.get(result.targets[0].id) == 1 and not parse.keywords
                and (not parse.args or (len(parse.args) == 1 and self._words_of(parse.args[0]) == self._argv[1:]))):
            return {}
        position = [(node.lineno, node.col_offset) for node in (made, *(parents[id(add)] for add in additions), result)]
        if position != sorted(position) or any(
                not isinstance(parents[id(add)], ast.Expr) or parents[id(parents[id(add)])] is not scope
                for add in additions):
            return {}
        parser = _WordParser(add_help=False, allow_abbrev=abbreviations.value)
        for add in additions:
            names = [argument.value for argument in add.args if isinstance(argument, ast.Constant)
                     and isinstance(argument.value, str)]
            keywords: dict[str, object] = {}
            try:
                for keyword in add.keywords:
                    if keyword.arg not in _ARGUMENT_KEYWORDS:
                        return {}
                    if keyword.arg == "type":
                        if imports(keyword.value) == "pathlib.Path":
                            keywords["type"] = functools.partial(_PathWord, keyword.value)
                        elif not text_type(keyword.value):
                            return {}
                    elif keyword.arg not in ("help", "metavar"):
                        keywords[keyword.arg] = ast.literal_eval(keyword.value)
                if len(names) != len(add.args) or keywords.get("action", "store") not in _ARGUMENT_ACTIONS:
                    return {}
                parser.add_argument(*names, **keywords)
            except (LookupError, ValueError, TypeError, AttributeError, SyntaxError, RecursionError,
                    argparse.ArgumentError):
                return {}
        try:
            values = {option: _constant_of(value) for option, value in vars(parser.parse_args(self._argv[1:])).items()}
        except (_WordsRefused, SystemExit, LookupError, ValueError, TypeError, AttributeError):
            return {}
        name = result.targets[0].id
        if any(node is None for node in values.values()):
            return {}

        def only_an_option(use: ast.Name) -> bool:
            """Whether `use` of the result is the binding itself, `name.option` or `vars(name)["option"]`."""
            owner = parents[id(use)]
            if isinstance(use.ctx, ast.Store):
                return result.targets[0] is use
            if isinstance(owner, ast.Attribute):
                return isinstance(owner.ctx, ast.Load) and owner.attr in values
            keyed = parents.get(id(owner))
            return (isinstance(owner, ast.Call) and isinstance(owner.func, ast.Name) and owner.func.id == "vars"
                    and "vars" not in counts and len(owner.args) == 1 and not owner.keywords
                    and isinstance(keyed, ast.Subscript) and keyed.value is owner and isinstance(keyed.ctx, ast.Load)
                    and isinstance(keyed.slice, ast.Constant) and keyed.slice.value in values)

        if not all(only_an_option(use) for use in walked.nodes if isinstance(use, ast.Name) and use.id == name):
            return {}
        return {name: {option: node for option, node in values.items() if node is not None}}


def _slice_of(index: ast.Slice) -> slice | None:
    """The slice a slice of literal integers (or none) stands for, else None."""
    bounds = (index.lower, index.upper, index.step)
    if not all(bound is None or (isinstance(bound, ast.Constant) and isinstance(bound.value, int)) for bound in bounds):
        return None
    try:
        return slice(*(bound.value if bound is not None else None for bound in bounds))
    except ValueError:
        return None


def _constant_of(value: object) -> ast.expr | None:
    """The node that writes a value an option took out (text, a number, a flag, `None`, a path its `type` made of a
    word, a list of those), else None."""
    if isinstance(value, _PathWord):
        return ast.Call(copy.deepcopy(value.maker), [ast.Constant(value.word)], [])
    if value is None or isinstance(value, (str, int, float, bool)):
        return ast.Constant(value)
    if isinstance(value, list):
        items = [_constant_of(part) for part in value]
        return ast.List(items, ast.Load()) if None not in items else None
    return None


def _import_names(nodes: list[ast.AST]) -> dict[str, str]:
    """The dotted name each import binds its name to (`import a.b as c`: `c` is `a.b`; `from a import b`:
    `b` is `a.b`)."""
    names: dict[str, str] = {}
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                first = alias.name.split(".")[0]
                names[alias.asname or first] = alias.name if alias.asname else first
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for alias in node.names:
                names[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return names


def _outside_standard_library(module: str) -> bool:
    """Whether a module's name is none of the standard library's: a file beside the code or a package."""
    return module.split(".")[0] not in sys.stdlib_module_names


@functools.lru_cache(maxsize=None)
def _canonical(name: str) -> str:
    """The dotted name as the modules it passes through name themselves: each step that lands on a
    module starts the name again at that module's own name (`glob.os.system` is `os.system`,
    `os.path.join` is `posixpath.join`), the name PURE_FUNCTIONS is read by.
    Only LOCAL_MODULES are imported, all of the standard library; a name under none of them is kept.
    A step this Python does not have is unknown (`?.` in front), since the code's Python may have it."""
    parts = name.split(".")
    module = None
    for size in range(len(parts), 0, -1):
        prefix = ".".join(parts[:size])
        if _local_module(prefix):
            try:
                module = importlib.import_module(prefix)
                break
            except ImportError:
                continue
    if module is None:
        return name
    value: object = module
    canonical = [module.__name__]
    for part in parts[size:]:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if (not hasattr(value, part) and isinstance(value, types.ModuleType)
                    and _local_module(value.__name__)):
                try:
                    importlib.import_module(f"{value.__name__}.{part}")
                except ImportError:
                    pass
            if not hasattr(value, part):
                return f"?.{name}"
            value = getattr(value, part)
        canonical = [value.__name__] if isinstance(value, types.ModuleType) else [*canonical, part]
    return ".".join(canonical)


def _plain_text(node: ast.AST) -> bool:
    """Whether the expression is a string as written, or an f-string that calls and binds nothing."""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    return isinstance(node, ast.JoinedStr) \
        and not any(isinstance(inner, (ast.Call, ast.NamedExpr)) for inner in ast.walk(node))


def _pure(name: str) -> bool:
    """Whether the dotted name is a function or a method of a known value that writes no file."""
    owner, _, method = name.rpartition(".")
    return (name in PURE_FUNCTIONS
            or (owner in MODULE_VALUES and (method in PURE_METHODS or method in GROWS)))


def _held_by_module(name: str) -> bool:
    """Whether the dotted name of a module's thing is a value the code holds: a pure function or a module's data
    (or a part of one, `sys.version_info.major`), but not `sys.argv`, the words the command hands the code."""
    return name != "sys.argv" and (_pure(name) or name in MODULE_VALUES or _part_of_module_value(name))


#: What of `os.environ` only reads it. Its other methods (`update`, `setdefault`, `pop`, `clear`) change the
#: environment the later subprocesses run in (`GIT_CONFIG_GLOBAL`, a `GUARD_*` switch), so they stay calls the guard
#: does not know.
ENVIRON_READS = frozenset({"get", "keys", "items", "values", "copy", "__contains__"})
#: The names of the environment a program's commands inherit, and of the calls that set it past them.
ENVIRONS = frozenset({"os.environ", "os.environb", "posix.environ"})
ENVIRON_SETTERS = frozenset({"os.putenv", "os.unsetenv", "posix.putenv", "posix.unsetenv"})
#: The calls whose run of a list is taken for what the list spells, and the options that leave it so.
LIST_RUNNERS = frozenset({"subprocess.run", "subprocess.check_output", "subprocess.check_call", "subprocess.call",
                          "subprocess.Popen"})
PLAIN_RUN_KEYWORDS = frozenset({"capture_output", "text", "universal_newlines", "encoding", "errors", "check",
                                "stdout", "stderr", "stdin", "input", "timeout", "cwd"})
#: What a plain code imports (_Reader._plain): modules that hand it no frame, no loader and no memory.
PLAIN_IMPORTS = frozenset({"collections", "datetime", "fnmatch", "glob", "hashlib", "itertools", "json", "os",
                           "os.path", "pathlib", "re", "shutil", "subprocess", "sys", "textwrap", "time"})
#: What of `sys` a plain code reads: data and the streams.
SYS_DATA = frozenset({"argv", "executable", "exit", "maxsize", "platform", "prefix", "stderr", "stdin", "stdout",
                      "version", "version_info"})
#: The names a module keeps another under that reaches what a plain code may not (`os.sys`, `shutil.os`).
OTHER_MODULES = frozenset({"builtins", "ctypes", "gc", "importlib", "inspect", "modules", "os", "shutil",
                           "subprocess", "sys"})
PLAIN_DUNDERS = frozenset({"__doc__", "__file__", "__name__"})
#: What moves the code to another folder, where an import then looks.
FOLDER_CHANGERS = frozenset({"chdir", "fchdir"})
#: The attributes that lead to a frame and what it holds (`gen.gi_frame.f_back.f_locals`).
FRAME_FIELD = re.compile(r"(?:f|gi|cr|ag|tb)_\w+")


def _reaches_in(name: str) -> bool:
    """Whether an attribute or a name imported from a module leads to another module or to what a module hides."""
    return name in OTHER_MODULES | FOLDER_CHANGERS or name.startswith("_") and name not in PLAIN_DUNDERS \
        or FRAME_FIELD.fullmatch(name) is not None


def _spelled_list(node: ast.AST | None) -> bool:
    """Whether `node` is a list or tuple written out, with no `*` in it."""
    return isinstance(node, (ast.List, ast.Tuple)) and not any(isinstance(each, ast.Starred) for each in node.elts)


def _part_of_module_value(name: str) -> bool:
    """Whether the dotted name is an attribute of one of MODULE_VALUES (`sys.version_info.major`). Those values
    are data and the standard streams, and what they hold is data or one of their pure methods; of `os.environ`,
    only what reads it (ENVIRON_READS)."""
    owner, _, attribute = name.rpartition(".")
    if owner == "os.environ":
        return attribute in ENVIRON_READS
    return owner != "sys.argv" and owner in MODULE_VALUES


def _data_attribute(attribute: str) -> bool:
    """Whether the attribute of a value is data, which handed on is not a method a known call may call: one of
    VALUE_ATTRIBUTES, a field of a stat result (STAT_FIELD) or a dunder that holds text (DATA_DUNDERS)."""
    return attribute in VALUE_ATTRIBUTES or attribute in DATA_DUNDERS or STAT_FIELD.fullmatch(attribute) is not None


def _is_an_interpreter(word: str) -> bool:
    """Whether a word that names the program of a command line is an interpreter the command does not bring: a
    name with no `/` (the PATH finds it, as `python3`), a system interpreter by its whole path (SYSTEM_PYTHON), or
    one of the platform's environments, `<root>/envs/<tool>/bin/python`. A word with any other `/` (`./python`,
    `bin/python3`) is a file of the folder the command stands in, which the command may have written."""
    if "/" not in word:
        return PYTHON_PROGRAM.fullmatch(word) is not None
    if SYSTEM_PYTHON.fullmatch(word):
        return True
    try:
        import guard_places
    except ImportError:
        return False
    root = guard_places.platform_root()
    if root is None:
        return False
    prefixes = {str(root), str(root.resolve())}
    return any(re.fullmatch(re.escape(prefix) + r"/envs/(?!\.)[\w.-]+/bin/" + PYTHON_PROGRAM.pattern, word)
               for prefix in prefixes)


def _rebound_names(nodes: list[ast.AST]) -> set[str]:
    """The names something binds other than one `def` or one import: an assignment, a loop, a `with`,
    an `except`, a parameter, `global`, `del`, a pattern, a class, or a second def or import."""
    names: set[str] = set()
    defined: dict[str, int] = {}
    imported: dict[str, set[str]] = {}
    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            names.update(node.names)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            names.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            names.add(node.rest)
        elif isinstance(node, ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defined[node.name] = defined.get(node.name, 0) + 1
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.name.split(".")[0]
                imported.setdefault(alias.asname or bound, set()).add(alias.name if alias.asname else bound)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imported.setdefault(alias.asname or alias.name, set()).add(f"{node.module}.{alias.name}")
    names.update(name for name, count in defined.items() if count > 1 or name in imported)
    names.update(name for name, sources in imported.items() if len(sources) > 1)
    return names


def _string_annotations(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """The text of the function's annotations written as strings, which `typing.get_type_hints` and the
    like evaluate as code: a path quoted inside one is a path that code names, not a word of a string."""
    arguments = function.args
    annotations = [a.annotation for a in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs,
                                          *([arguments.vararg] if arguments.vararg else []),
                                          *([arguments.kwarg] if arguments.kwarg else []))]
    return [a.value for a in (*annotations, function.returns)
            if isinstance(a, ast.Constant) and isinstance(a.value, str)]


def _body_nodes(function: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[ast.AST]:
    """The nodes of a function's body that read and give names as the function does: a function, class or lambda
    inside it is given as it stands, its body left out."""
    pending: list[ast.AST] = list(function.body)
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            pending.extend(ast.iter_child_nodes(node))


def _held_alone(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """The names a function's body gives values to that nothing outside the body reaches: not a parameter (a
    caller the reading does not follow may hand one anything), not `global` or `nonlocal`, not named by a
    function, class or lambda inside it, and not bound by a comprehension."""
    given: set[str] = set()
    shared = {each.arg for each in ast.walk(function.args) if isinstance(each, ast.arg)}
    for node in _body_nodes(function):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            given.add(node.id)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            shared.update(node.names)
        elif isinstance(node, ast.comprehension):
            shared.update(each.id for each in ast.walk(node.target) if isinstance(each, ast.Name))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            for inner in ast.walk(node):
                if isinstance(inner, ast.Name):
                    shared.add(inner.id)
                elif isinstance(inner, ast.Nonlocal):
                    shared.update(inner.names)
    return given - shared


def _binding_counts(nodes: list[ast.AST]) -> dict[str, int]:
    """How many bindings each name has: an assignment, a loop, a parameter, `global` (counted twice, since
    it reaches another scope), `del`, an `except`, a pattern, a class, a def or an import."""
    bindings: dict[str, int] = {}

    def bind(name: str) -> None:
        bindings[name] = bindings.get(name, 0) + 1

    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            bind(node.id)
        elif isinstance(node, ast.arg):
            bind(node.arg)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            for name in node.names:
                bind(name)
                bind(name)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bind(node.name)
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
            bind(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            bind(node.rest)
        elif isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            bind(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bind(alias.asname or alias.name.split(".")[0])
    return bindings


def _aliases(nodes: list[ast.AST], bindings: dict[str, int]) -> dict[str, ast.expr]:
    """The names one plain assignment of a name or an attribute binds and nothing else binds
    (`esc = html.escape`): such a name stands for what it is given, wherever it is called. A name any
    other binding also touches (a second assignment, a loop, a parameter, `global`, `del`, a def, an
    import) is not one. `bindings` are the counts of `_binding_counts` of the same nodes."""
    return {node.targets[0].id: node.value for node in nodes
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, (ast.Name, ast.Attribute)) and bindings.get(node.targets[0].id) == 1}


def _given_once(nodes: list[ast.AST], bindings: dict[str, int]) -> dict[str, ast.expr]:
    """The names one plain assignment (`name = value`, annotated or not) binds and nothing else binds, with the value.
    `bindings` are the counts of `_binding_counts` of the same nodes."""
    given: dict[str, ast.expr] = {}
    for node in nodes:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if len(targets) == 1 and isinstance(targets[0], ast.Name) and bindings.get(targets[0].id) == 1 \
                and node.value is not None:
            given[targets[0].id] = node.value
    return given


def _plain_targets(target: ast.AST) -> set[str] | None:
    """The names a loop's target binds, or None when it also puts a value elsewhere (`for self.x in ...`)."""
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, ast.Starred):
        return _plain_targets(target.value)
    if not isinstance(target, (ast.Tuple, ast.List)):
        return None
    found: set[str] = set()
    for element in target.elts:
        if (names := _plain_targets(element)) is None:
            return None
        found |= names
    return found


def _self_name(method: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    """What a method calls the value it is called on, or None for one that is called on the class or on nothing."""
    first = [*method.args.posonlyargs, *method.args.args][:1]
    if not first or any(isinstance(each, ast.Name) and each.id in ("staticmethod", "classmethod")
                        for each in method.decorator_list):
        return None
    return first[0].arg


def _given_in(function: ast.AST) -> Iterator[tuple[ast.AST, ast.AST | None]]:
    """Each name, attribute and place a function gives a value, with the value; None for one that is a part of what it
    is given (a loop's name, an unpacking, a `with`)."""
    plain: set[int] = set()
    for node in ast.walk(function):
        targets = node.targets if isinstance(node, ast.Assign) else \
            [node.target] if isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None else []
        for target in targets:
            plain.add(id(target))
            yield target, node.value
        if isinstance(node, ast.AugAssign):
            plain.add(id(node.target))          # what it adds to is judged where it stands
    for node in ast.walk(function):
        if isinstance(getattr(node, "ctx", None), ast.Store) and id(node) not in plain:
            yield node, None


def _is_new(value: ast.AST | None) -> bool:
    """Whether a value is made where it stands, so nothing else of the code holds it: a constant, a list or the like
    written out or built by a comprehension, or an empty call of `list`, `dict` or `set`."""
    return isinstance(value, (ast.Constant, ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)) \
        or isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in ("list", "dict", "set") \
        and not value.args and not value.keywords


def _path_source(path: str) -> str:
    """`path` as code spells it. One under the home folder is spelled from `Path.home()`: in a string of code a `~`
    is a name like any other, and the readers of the source take no home folder from it."""
    if path == "~":
        return "Path.home()"
    return f"Path.home() / {path[2:]!r}" if path.startswith("~/") else repr(path)


def _lines_of(code: str) -> list[str]:
    """The lines of `code` with their ends, split where the tree counts a new line."""
    return re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+", code)


def _local_module(name: str) -> bool:
    return any(name == m or name.startswith(f"{m}.") for m in LOCAL_MODULES)


def _writes(call: ast.Call, position: int) -> bool:
    """Whether an `open` call opens for writing: its mode (at `position`, or `mode=`) holds w, a, x or
    +. A mode that is not a literal may be any of them."""
    mode = next((k.value for k in call.keywords if k.arg == "mode"),
                call.args[position] if len(call.args) > position else None)
    if mode is None:
        return False
    if isinstance(mode, ast.Constant) and isinstance(mode.value, str):
        return bool(WRITING_MODE.search(mode.value))
    return True
