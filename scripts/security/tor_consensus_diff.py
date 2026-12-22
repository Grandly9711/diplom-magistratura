#!/usr/bin/env python3
"""Compare the exact bytes of two local Tor v3 network-status consensuses. Supply one
uncompressed ns or microdesc document per file with its original LF line endings. A
CollecTor type line is optional. The first file is the reference and the second is
the client's view.

The signed-content digest covers network-status-version through the space after the
first directory-signature keyword. The footer digest and optional freshness
classification at --at are reported separately. An authority signature block is
checked for framing only. Establishing signer authority or peer connectivity requires
independent evidence.

Exit zero means the comparison completed for matching content or different periods.
Exit one identifies differing content with the same flavor and valid-after. Invalid
input or different flavors produce exit two.
"""
import argparse
import base64
import binascii
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys


UTC = timezone.utc
MAX_BYTES = 64 * 1024 * 1024
SIG_MARKER = b"\ndirectory-signature "
TIME_FIELDS = (b"valid-after", b"fresh-until", b"valid-until")
TYPES = {
    b"@type network-status-consensus-3 1.0": "ns",
    b"@type network-status-microdesc-consensus-3 1.0": "microdesc",
}


def utc_string(instant):
    """Express a timezone-aware instant in UTC with a trailing Z for the
    machine-readable report.
    """
    return instant.astimezone(UTC).isoformat().replace("+00:00", "Z")


def observation_time(value):
    """Parse the optional assessment instant with an explicit time zone and normalize to
    UTC.

    An absent or invalid offset is reported as a command-line argument error.
    """
    try:
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        stamp = datetime.fromisoformat(value)
        if stamp.utcoffset() is None:
            raise ValueError()
        return stamp.astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise argparse.ArgumentTypeError("укажите время с часовым поясом, например 2026-04-10T12:30:00Z") from exc


@dataclass
class Snapshot:
    """The facts parsed from one local consensus. flavor identifies ns or microdesc.
    start, fresh_until and valid_until define the document's UTC intervals.
    signed_sha3 and signature_section_hash cover different byte ranges. flags maps
    advertised relay identities to flags, and signature_blocks counts structurally
    complete footer entries.

    Relay membership and footer framing alone do not authenticate a directory authority.
    """
    flavor: str
    start: datetime
    fresh_until: datetime
    valid_until: datetime
    signed_sha3: str
    signature_section_hash: str
    flags: dict
    signature_blocks: int

    def summary(self, at):
        """Return document metadata and, when an observation time is supplied, classify
        it against the three validity boundaries.

        Exactly fresh_until enters the valid-but-stale interval and exactly valid_until
        enters the expired interval. Digest comparison is performed independently by
        compare.
        """
        info = {
            "flavor": self.flavor, "valid_after": utc_string(self.start),
            "fresh_until": utc_string(self.fresh_until), "valid_until": utc_string(self.valid_until),
            "signed_part_sha3_256": self.signed_sha3, "relays": len(self.flags),
            "signature_blocks": self.signature_blocks,
        }
        if at is not None:
            if at < self.start:
                state = "before_valid_after"
            elif at < self.fresh_until:
                state = "fresh"
            elif at < self.valid_until:
                state = "valid_but_not_fresh"
            else:
                state = "at_or_after_valid_until"
            info["window_at_observation"] = state
        return info


def check_signature_blocks(footer):
    """Check each directory-signature header, delimiters and nonempty base64 payload and
    return the number of structurally complete blocks.

    This detects truncated input. The function has no authority key list and makes no
    cryptographic verification decision.
    """
    count = 0
    lines = iter(footer.splitlines())
    for line in lines:
        if not line.strip():
            continue
        fields = line.split()
        if (len(fields) not in (3, 4) or fields[0] != b"directory-signature"
                or any(not re.fullmatch(b"[a-fA-F0-9]{40}", v) for v in fields[-2:])):
            raise ValueError("некорректный заголовок directory-signature")
        if next(lines, None) != b"-----BEGIN SIGNATURE-----":
            raise ValueError("нет начала блока подписи")
        parts = []
        for line in lines:
            if line == b"-----END SIGNATURE-----":
                break
            parts.append(line)
        else:
            raise ValueError("обрыв блока подписи")
        try:
            if not base64.b64decode(b"".join(parts), validate=True):
                raise ValueError("пустой блок подписи")
        except binascii.Error as exc:
            raise ValueError("повреждённый base64 в подписи") from exc
        count += 1
    return count


def relay_id(encoded):
    """Decode a directory relay identity to its 20-byte representation, accepting
    omitted base64 padding.

    Invalid encodings and unexpected lengths are rejected before relay membership is
    compared.
    """
    try:
        decoded = base64.b64decode(encoded + b"=" * (-len(encoded) % 4), validate=True)
    except binascii.Error as exc:
        raise ValueError("неверное кодирование идентификатора ретранслятора") from exc
    if len(decoded) != 20:
        raise ValueError("неверная длина идентификатора ретранслятора")
    return decoded


def parse(data):
    """Extract the named flavor, validity intervals, advertised relay identities and
    flags from an LF-delimited consensus.

    Hash the exact signed part and footer separately and reject malformed structure
    before creating a Snapshot. No network access is involved.
    """
    if b"\r" in data or b"\0" in data:
        raise ValueError("нужен исходный текстовый консенсус с переводами строк LF")
    annotation = None
    if data.startswith(b"@"):
        first, _, data = data.partition(b"\n")
        if first not in TYPES:
            raise ValueError("неизвестный тип документа CollecTor")
        annotation = TYPES[first]
    first = data.partition(b"\n")[0].split()
    if first[:2] != [b"network-status-version", b"3"] or len(first) not in (2, 3):
        raise ValueError("требуется один консенсус версии 3")
    flavor = (first[2] if len(first) == 3 else b"ns").decode("ascii")
    if flavor not in ("ns", "microdesc") or (annotation and annotation != flavor):
        raise ValueError("тип консенсуса неизвестен или не совпадает с @type")
    split = data.find(SIG_MARKER)
    if split < 0:
        raise ValueError("отсутствует directory-signature")
    # SHA3-256 covers the original bytes, including the first signature keyword
    # and its trailing space. Authority identities and signature blobs follow it.
    digest = hashlib.sha3_256(memoryview(data)[:split + len(SIG_MARKER)]).hexdigest()
    footer = data[split + 1:]
    signatures = check_signature_blocks(footer)
    signature_section_hash = hashlib.sha256(footer).hexdigest()
    times, relays = {}, {}
    pending = None
    vote_status = None
    known_flags = None
    for line in data[:split].split(b"\n")[1:]:
        fields = line.split()
        if not fields:
            continue
        key = fields[0]
        if key == b"network-status-version" or key.startswith(b"@"):
            raise ValueError("в файле должен находиться один консенсус")
        if key == b"vote-status":
            if vote_status is not None or fields[1:] != [b"consensus"]:
                raise ValueError("ожидался vote-status consensus")
            vote_status = "consensus"
        elif key in TIME_FIELDS:
            if key in times or len(fields) != 3:
                raise ValueError("повтор или ошибка в поле времени")
            value = b" ".join(fields[1:]).decode("ascii")
            times[key] = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
        elif key == b"known-flags":
            if known_flags is not None or len(fields) < 2:
                raise ValueError("повтор или пустой список known-flags")
            known_flags = frozenset(fields[1:])
        elif key == b"r":
            if pending is not None or len(fields) < (8 if flavor == "microdesc" else 9):
                raise ValueError("неполная запись ретранслятора")
            pending = relay_id(fields[2])
            if pending in relays:
                raise ValueError("повтор идентификатора ретранслятора")
        elif key == b"s":
            if pending is None:
                raise ValueError("строка флагов без соответствующего ретранслятора")
            flags = frozenset(fields[1:])
            if known_flags is None or not flags.issubset(known_flags):
                raise ValueError("флаги ретранслятора отсутствуют в known-flags")
            relays[pending] = flags
            pending = None
    if pending is not None or known_flags is None or vote_status is None or set(times) != set(TIME_FIELDS):
        raise ValueError("отсутствуют обязательные поля времени, статуса или флагов")
    start, fresh_until, valid_until = (times[key] for key in TIME_FIELDS)
    if not start < fresh_until < valid_until:
        raise ValueError("неверный порядок временных границ")
    return Snapshot(flavor, start, fresh_until, valid_until, digest, signature_section_hash, relays, signatures)


def read_snapshot(path):
    """Bound the size of the local input before parsing its unmodified bytes.

    Associate a parse error with the source path so the caller can identify which side
    of a comparison is incomplete.
    """
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"файл превышает лимит {MAX_BYTES // 1048576} МиБ")
    try:
        return parse(raw)
    except ValueError as exc:
        raise ValueError(f"{path.name}: {exc}") from exc


def compare(reference, client, at):
    """Compare flavor, period start and signed-content digest.

    For matching flavors report the relay membership and flag differences and equality
    of the raw signature sections. Report each document's freshness separately when at
    is supplied. Return the structured report and its comparison exit code.
    """
    report = {
        "authority_signatures_verified": False,
        "reference": reference.summary(at), "client": client.summary(at),
    }
    if at is not None:
        report["observed_at"] = utc_string(at)
    if reference.flavor != client.flavor:
        report["relation"] = "different_flavors"
        return report, 2
    delta = int((client.start - reference.start).total_seconds())
    common = reference.flags.keys() & client.flags.keys()
    report["client_valid_after_minus_reference_seconds"] = delta
    report["same_signature_section_bytes"] = reference.signature_section_hash == client.signature_section_hash
    report["relay_comparison"] = {
        "common": len(common), "reference_only": len(reference.flags) - len(common),
        "client_only": len(client.flags) - len(common),
        "common_with_changed_flags": sum(reference.flags[k] != client.flags[k] for k in common),
    }
    if delta:
        report["relation"] = "different_periods"
    elif reference.signed_sha3 == client.signed_sha3:
        report["relation"] = "same_signed_content"
    else:
        report["relation"] = "different_content_same_start"
        return report, 1
    return report, 0


def demo_snapshot(start):
    # Documentation-only relay address, invented identity and signature bytes.
    """Construct a synthetic microdescriptor consensus around the supplied start time
    using documentation-only addressing and invented signature bytes.

    The example goes through the same parser as a local file.
    """
    times = [(start + timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S") for h in (0, 1, 3)]
    identity = base64.b64encode(b"\x01" * 20).rstrip(b"=").decode()
    micro_digest = base64.b64encode(hashlib.sha256(b"demo microdescriptor").digest()).rstrip(b"=").decode()
    text = (
        f"network-status-version 3 microdesc\nvote-status consensus\nconsensus-method 30\n"
        f"valid-after {times[0]}\nfresh-until {times[1]}\nvalid-until {times[2]}\n"
        f"voting-delay 300 300\nknown-flags Guard Running Valid\n"
        f"r Demo {identity} 2025-01-01 00:00:00 192.0.2.1 9001 0\n"
        f"m {micro_digest}\ns Guard Running Valid\ndirectory-footer\n"
        f"directory-signature sha256 {'A' * 40} {'B' * 40}\n"
        "-----BEGIN SIGNATURE-----\nREVNTw==\n-----END SIGNATURE-----\n"
    )
    return parse(text.encode("ascii"))


# Preserve the localized command-line help independently of the developer documentation.
_CLI_DESCRIPTION = """Сравнить два локальных консенсуса Tor v3. Python 3.9+, внешних зависимостей нет.

Вход — по одному распакованному документу ns или microdesc на файл. Допустима
строка @type из CollecTor. Ожидаются исходные байты с переводами строк LF.
Первая копия — контрольная, вторая — с исследуемого узла. --at задаёт момент
наблюдения с часовым поясом. Без него оценка свежести опускается.

Сверяется SHA3-256 от network-status-version до пробела после первого
directory-signature включительно, как в спецификации Tor для consensus diff.
Проверка подписей и полномочий каталогов остаётся за Tor. На вход передают
копии, принятые своими маршрутизаторами, или материалы известного архива.
По результату сравнения нельзя установить, кто контролирует маршруты.

Коды выхода: 0 — сравнение выполнено (включая разные периоды), 1 — одинаковые
flavor и valid-after, но разное содержимое, 2 — ошибка ввода или разные flavor.
"""


def main():
    """Choose two files or the deterministic demo, compute one comparison and print a
    JSON report.

    The command returns the comparison status so a caller can distinguish differing
    content in the same period from invalid input.
    """
    parser = argparse.ArgumentParser(description=_CLI_DESCRIPTION, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", nargs="?", type=Path, help="контрольная копия")
    parser.add_argument("client", nargs="?", type=Path, help="копия исследуемого узла")
    parser.add_argument("--at", type=observation_time, help="момент наблюдения в формате ISO 8601")
    parser.add_argument("--demo", action="store_true", help="пример на встроенных синтетических данных")
    args = parser.parse_args()
    if args.demo:
        if args.reference or args.client:
            parser.error("для --demo файлы не требуются")
        hour = datetime(2025, 1, 1, 12, tzinfo=UTC)
        report, code = compare(demo_snapshot(hour), demo_snapshot(hour - timedelta(hours=1)),
                               args.at or hour + timedelta(minutes=15))
        report["source"] = "synthetic_demo"
    else:
        if not (args.reference and args.client):
            parser.error("укажите два файла или --demo")
        try:
            report, code = compare(read_snapshot(args.reference), read_snapshot(args.client), args.at)
        except (ValueError, OSError) as exc:
            parser.exit(2, f"Ошибка входных данных: {exc}\n")
        report["source"] = "local_files"
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main())
