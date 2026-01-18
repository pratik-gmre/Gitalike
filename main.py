from __future__ import annotations
import argparse
from pathlib import Path
import sys
import json
import hashlib
import zlib
from typing import Dict


class GitObject:
    def __init__(self, obj_type: str, content: bytes):
        self.type = obj_type
        self.content = content

    def hash(self) -> str:
        # <type><size>\0<content>
        header = f"{self.type} {len(self.content)}\0".encode()
        return hashlib.sha1(header + self.content).hexdigest()

    def serialize(self) -> bytes:
        header = f"{self.type} {len(self.content)}\0".encode()
        return zlib.compress(header + self.content)

    @classmethod
    def deserialize(cls, data: bytes) -> GitObject:
        decompressed = zlib.decompress(data)
        null_idx = decompressed.find(b"\0")
        header = decompressed[:null_idx].decode()
        content = decompressed[null_idx + 1 :]
        obj_type, size = header.split(" ")

        return cls(obj_type, content)


# storing file content(Binary large object ->Blob)
class Blob(GitObject):
    def __init__(self, content: bytes):
        super().__init__("blob", content)  # initialize parent __init__

    def get_content(self) -> bytes:
        return self.content


class Repository:
    def __init__(self, path="."):
        self.path = Path(path).resolve()  # git init
        self.git_dir = self.path / ".pygit"
        self.object_dir = self.git_dir / "objects"
        self.ref_dir = self.git_dir / "refs"
        self.heads_dir = self.ref_dir / "heads"
        self.head_file = self.git_dir / "HEAD"

        self.index_file = self.git_dir / "index"

    def init(self) -> bool:
        if self.git_dir.exists():
            return False
        self.git_dir.mkdir()
        self.object_dir.mkdir()
        self.ref_dir.mkdir()
        self.heads_dir.mkdir()

        # create initial HEAD pointing to branch
        self.head_file.write_text("ref:refs/heads/master\n")
        self.save_index({})

        print(f"Initialized empty Git repo in {self.git_dir}")

        return True

    def store_object(self, obj: GitObject) -> str:
        obj_hash = obj.hash()
        obj_dir = self.object_dir / obj_hash[:2]
        obj_file = obj_dir / obj_hash[2:]

        if not obj_file.exists():
            obj_dir.mkdir(exist_ok=True)
            obj_file.write_bytes(obj.serialize())

        return obj_hash

    def load_index(self) -> Dict[str, str]:
        if not self.index_file.exists():
            return {}

        try:
            return json.loads(self.index_file.read_text())
        except:
            return {}

    def save_index(self, index: Dict[str, str]):
        self.index_file.write_text(json.dumps(index, indent=2))

    def add_file(self, path: str):

        full_path = self.path / path
        if not full_path.exists():
            raise FileNotFoundError(f"Path {path} not found")
        # read the file content
        content = full_path.read_bytes()
        # create a BLOB object from content
        blob = Blob(content=content)
        # store the blob obj in database(.git/objects)
        blob_hash = self.store_object(blob)
        # update index to include the file
        index = self.load_index()
        index[path] = blob_hash
        self.save_index(index)
        print(f"Added {path}")

    def add_directory(self, path: str):
        full_path = self.path / path
        if not full_path.exists():
            raise FileNotFoundError(f"Directory {path} not found")
        if not full_path.is_dir():
            raise ValueError(f"{path} is not directory")

        index = self.load_index()
        added_count = 0

        # recursively traverse the file
        for file_path in full_path.rglob("*"):

            if file_path.is_file():
                if ".pygit" in file_path.parts:
                    continue

                # create blob object for all files
                content = file_path.read_bytes()
                blob = Blob(content=content)
                blob_hash = self.store_object(blob)
                # updates the index to include all files
                rel_path = str(file_path.relative_to(self.path))
                index[rel_path] = blob_hash
                added_count += 1
        # store all blobs in object database
        self.save_index(index)
        if added_count > 0:
            print(f"Added {added_count} files from directory {path}")
        else:
            print(f"Directory {path} already upto date")

    def add_path(self, path: str) -> None:
        full_path = self.path / path
        if not full_path.exists():
            raise FileNotFoundError(f"Path {path} not found")
        if full_path.is_file():
            self.add_file(path)
        elif full_path.is_dir():
            self.add_directory(path)
        else:
            raise ValueError(f"{path} is neither a file nor a directory")


def main():
    parser = argparse.ArgumentParser(
        description="Gitalike is simple git clone!"
    )  # created parser for python3 main.py

    subparser = parser.add_subparsers(
        dest="command", help="Available commands"
    )  # lets you create a subparser like init , add , commit infront of python3 main.py and store that value in command variable

    # init cmd
    init_parser = subparser.add_parser(
        "init", help="Initialize a new repo"
    )  # create parser for python3 main.py init
    # add cmd
    add_parser = subparser.add_parser(
        "add", help="Add files and directories to staging area"
    )  # create parser for python3 main.py add
    add_parser.add_argument("paths", nargs="+", help="Files and direc to add")
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    repo = Repository()
    try:
        if args.command == "init":
            if not repo.init():
                print("Repository already exist")
                return
        elif args.command == "add":
            if not repo.git_dir.exists():
                print("Not a git repo.Do git init")
                return
            for path in args.paths:
                repo.add_path(path)
    except Exception as e:
        print(f"Error:{e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
