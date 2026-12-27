"""Inventory shared by distribution and read-only consumer discovery."""

from hashlib import sha256
from pathlib import PureWindowsPath
from posixpath import dirname, join, normpath
import re
import stat
from urllib.parse import unquote, urlsplit


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def linked(info):
    return (stat.S_ISLNK(info.st_mode)
            or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1))


def inventory(root):
    files, conflicts, directories, names = {}, [], set(), set()

    def visit(path):
        relative = path.relative_to(root).as_posix()
        info = path.lstat()
        name = path.name
        if path != root and (name.startswith(".") or name == "__pycache__"
                             or name.endswith((" ", ".")) or PureWindowsPath(name).is_reserved()
                             or re.search(r'[<>:"\\|?*\x00-\x1f]', name)):
            conflicts.append(("non-portable path", relative))
        elif relative.casefold() in names:
            conflicts.append(("duplicate path", relative))
        elif linked(info):
            conflicts.append(("link", relative))
        elif stat.S_ISREG(info.st_mode) and path != root:
            files[relative] = digest(path)
        elif stat.S_ISDIR(info.st_mode):
            directories.add(relative)
            for child in path.iterdir():
                visit(child)
        else:
            conflicts.append(("invalid file type", relative))

        names.add(relative.casefold())

    try:
        root.lstat()
    except FileNotFoundError:
        pass
    else:
        visit(root)
    return files, conflicts, directories


def packaged_links(root, documents, files):
    """Check inline Markdown file links against the same inventory used to copy."""
    for document in sorted(documents):
        text = (root / document).read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
            url = urlsplit(target.strip())
            if url.scheme in {"http", "https", "mailto"} or not url.path and not url.netloc:
                continue
            path = unquote(url.path)
            local = normpath(join(dirname(document), path))
            if url.scheme or url.netloc or "\\" in path or local not in files:
                yield f"{document}: broken or unpackaged relative link {target}"
