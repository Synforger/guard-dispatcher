"""The name of a new temporary folder as the guard writes it before the folder exists, and the test of
a path that leaves such a folder by a `..`. Nothing here touches a file. Used by area-guard (the folder
`mktemp` makes) and path_values (the folder `tempfile` makes)."""

#: The random characters of a new folder's name, which are not known when the code or command is read.
FRESH_FOLDER_RANDOM_PART = "XXXXXXXX"
#: The name given to a folder `mktemp` makes.
FRESH_FOLDER_NAME = "mktemp." + FRESH_FOLDER_RANDOM_PART


def leaves_fresh_folder(path: str) -> bool:
    """Whether a path goes by a `..` after the name of a new folder. The folder is not there when it is
    read and the place it will lie in is a guess, so what the `..` reaches is not told."""
    if FRESH_FOLDER_RANDOM_PART not in path:
        return False
    names = path.split("/")
    at = next((at for at, name in enumerate(names) if FRESH_FOLDER_RANDOM_PART in name), len(names))
    return ".." in names[at + 1:]
