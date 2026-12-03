"""Exercise the first-frame console gate from the bootstrapped kernel on the host."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "osfmk/console/video_console.c").read_text()
first = source.index("static bool vc_boot_text_handoff;")
end = source.index("void\nvcputc(char c)", first)
with tempfile.TemporaryDirectory() as directory:
    segment = Path(directory) / "handoff.inc"
    segment.write_text(source[first:end])
    program = Path(directory) / "console-test"
    subprocess.run(["xcrun", "clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=address,undefined", "-I", directory,
                    str(Path(__file__).with_name("handoff.cpp")), "-o", program], check=True)
    subprocess.run([program], check=True, timeout=10)

    witness = (Path(sys.argv[1]) / "osfmk/kern/thor_witness_v235.h").read_text()
    start = witness.index("static void\nthor_witness_panic_pages(")
    end = witness.index("/* Called from panic_spin_forever()", start)
    (Path(directory) / "pages.inc").write_text(witness[start:end])
    pages = Path(directory) / "pages-test"
    subprocess.run(["xcrun", "clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=address,undefined", "-I", directory,
                    str(Path(__file__).with_name("pages.cpp")), "-o", pages], check=True)
    subprocess.run([pages], check=True, timeout=10)
