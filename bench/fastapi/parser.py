"""Time the parser alone, without HTTP: PYTHONPATH=python python bench/fastapi/parser.py

Every parser gets the same callbacks and the same chunks. Prints median
milliseconds over alternating rounds.
"""
import argparse
import time
from statistics import median

from blood_multipart import MultipartParser as Blood
from python_multipart.multipart import MultipartParser as Python

from run import BOUNDARY, KIB, MIB, binary, csv, folder, multipart

BODIES = {
    "one 8 MiB": lambda: [("video.mp4", binary(8 * MIB))],
    "one 8 MiB csv": lambda: [("rows.csv", csv(8 * MIB))],
    "900 small files": lambda: folder(900),
    "900 tiny files": lambda: [(f"icon-{i}.png", binary(KIB, i)) for i in range(900)],
}
# A slow connection delivers one packet at a time, a fast one fills the buffer.
READS = (1448, 4 * KIB, 64 * KIB, 256 * KIB)


def drive(parser_class, chunks):
    got = []

    def keep(data, start, end):
        got.append(data[start:end])

    def ignore():
        pass

    parser = parser_class(BOUNDARY, {
        "on_part_begin": ignore, "on_header_field": keep, "on_header_value": keep, "on_header_end": ignore,
        "on_headers_finished": ignore, "on_part_data": keep, "on_part_end": ignore, "on_end": ignore})
    start = time.perf_counter()
    for chunk in chunks:
        parser.write(chunk)
        got.clear()
    parser.finalize()
    return (time.perf_counter() - start) * 1000


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--rounds", type=int, default=15)
    rounds = options.parse_args().rounds
    print("| Body | Read size | python-multipart ms | Blood ms | Ratio |\n|---|---:|---:|---:|---:|")
    for name, files in BODIES.items():
        body, _ = multipart(files())
        for size in READS:
            chunks = [body[i:i + size] for i in range(0, len(body), size)]
            times = {Python: [], Blood: []}
            for turn in range(rounds):
                for parser in (Python, Blood) if turn % 2 else (Blood, Python):
                    times[parser].append(drive(parser, chunks))
            a, b = median(times[Python]), median(times[Blood])
            print(f"| {name} | {size:,} | {a:.2f} | {b:.2f} | {a / b:.2f}x |")


if __name__ == "__main__":
    main()
