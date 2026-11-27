#!/usr/bin/env python3
"""Verify a single Retain OCI layout. Optionally stream its verified bytes to the local Docker engine."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile


def sha(stream):
    return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


def blob(layout, desc):
    digest = desc["digest"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("invalid OCI digest")
    path = layout / "blobs" / "sha256" / digest[7:]
    with path.open("rb") as stream:
        if sha(stream) != digest or path.stat().st_size != desc["size"]:
            raise ValueError("OCI blob differs from descriptor")
    return path


def verify(layout):
    index = json.loads((layout / "index.json").read_bytes())
    image, = index["manifests"]
    manifest = json.loads(blob(layout, image).read_bytes())
    config = json.loads(blob(layout, manifest["config"]).read_bytes())
    layer, = manifest["layers"]
    compressed = blob(layout, layer)
    with gzip.open(compressed, "rb") as stream:
        if config["rootfs"] != {"type": "layers", "diff_ids": [sha(stream)]}:
            raise ValueError("uncompressed layer differs")
    runtime = config["config"]
    if (config["os"], config["architecture"], runtime["User"], runtime["Entrypoint"]) != (
            "linux", "amd64", "65532:65532", ["/retain"]):
        raise ValueError("unexpected runtime configuration")
    with tarfile.open(compressed, "r:gz") as archive:
        member, = archive.getmembers()
        if (member.name, member.mode, member.uid, member.gid, member.mtime) != ("retain", 0o555, 0, 0, 0) or not member.isfile():
            raise ValueError("unexpected executable or metadata in the runtime layer")
        with archive.extractfile(member) as stream:
            executable = sha(stream)
    return index, manifest, {"manifest": image["digest"], "config": manifest["config"]["digest"], "executable": executable}


def docker_archive(layout, tag, index, manifest):
    """Docker's archive index points at the same OCI blobs. No image files are written on the host."""
    image, = index["manifests"]
    image.setdefault("annotations", {})["org.opencontainers.image.ref.name"] = tag
    def name(desc):
        return "blobs/" + desc["digest"].replace(":", "/", 1)
    compat = [{"Config": name(manifest["config"]), "RepoTags": [tag], "Layers": [name(item) for item in manifest["layers"]]}]
    with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as archive:
        for desc in (image, manifest["config"], *manifest["layers"]):
            archive.add(layout / name(desc), arcname=name(desc), recursive=False)
        archive.add(layout / "oci-layout", arcname="oci-layout", recursive=False)
        for filename, value in (("index.json", index), ("manifest.json", compat)):
            data = json.dumps(value).encode()
            header = tarfile.TarInfo(filename)
            header.size = len(data)
            archive.addfile(header, io.BytesIO(data))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("layout", type=Path)
    p.add_argument("--docker-tag")
    args = p.parse_args()
    idx, manifest, report = verify(args.layout)
    if args.docker_tag:
        docker_archive(args.layout, args.docker_tag, idx, manifest)
    else:
        print(json.dumps(report, indent=2))
