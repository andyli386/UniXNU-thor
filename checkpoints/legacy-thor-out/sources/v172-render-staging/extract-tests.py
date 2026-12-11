from pathlib import Path

stage = Path(__file__).resolve().parent
root = stage.parent / "v171-freeze-diagnostics/build-tree/.cache/xnu-work"
def function_body(text, signature):
    start = text.index(signature)
    opened = text.index("{", start)
    depth = 1
    for end in range(opened + 1, len(text)):
        if text[end] == "{":
            depth += 1
        elif text[end] == "}":
            depth -= 1
        if depth == 0:
            return text[start:end+1]
    raise ValueError("Unclosed function")

for label, tree in (("before", root), ("after", stage / "expected")):
    fb = (tree / "iokit/Kernel/MiniIOMobileFramebuffer.cpp").read_text()
    io = (tree / "iokit/Kernel/MiniIOSurface.cpp").read_text()
    surface = [
        "static void\nsurfaceHold(",
        "static MiniIOSurface *\nsurfaceDropHolder(",
        "static void\nsurfaceUnhold(",
        "MiniIOSurface *\nMiniIOSurfaceCopy(",
        "void\nMiniIOSurfaceDrop(",
    ]
    chunks = [function_body(fb, "IOReturn IOMobileFramebuffer::waitSwap(")]
    chunks.extend(function_body(io, sig) for sig in surface if sig in io)
    (stage / f"test-{label}.inc").write_text("\n\n".join(chunks) + "\n")
