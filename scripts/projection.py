"""Inventory shared by distribution and read-only consumer discovery."""

from hashlib import sha256
import stat


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def linked(info):
    return (stat.S_ISLNK(info.st_mode)
            or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1))


def inventory(root):
    files, conflicts, directories = {}, [], set()

    def visit(path):
        relative = path.relative_to(root).as_posix()
        info = path.lstat()
        if linked(info):
            conflicts.append(("link", relative))
        elif stat.S_ISREG(info.st_mode) and path != root:
            files[relative] = digest(path)
        elif stat.S_ISDIR(info.st_mode):
            directories.add(relative)
            for child in path.iterdir():
                visit(child)
        else:
            conflicts.append(("invalid file type", relative))

    try:
        root.lstat()
    except FileNotFoundError:
        pass
    else:
        visit(root)
    return files, conflicts, directories
