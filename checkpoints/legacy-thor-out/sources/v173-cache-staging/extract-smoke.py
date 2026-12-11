from pathlib import Path
from sys import argv

publisher = Path(argv[1]).read_text()
cache = Path(argv[2]).read_text()
prefix = "    if(thor) {\n        unsigned parallel_cache=0;\n"
assert publisher.count(prefix) == 1
start = publisher.index(prefix)
end = publisher.index("    if(prewarm && thor)", start)
gate = publisher[start:end]
start = cache.index("namespace {\nstruct ParallelCacheWork")
end = cache.index("/* A user BO's pages", start)
Path(argv[3]).write_text(cache[start:end] + "\nstatic void publish_for_test(bool thor)\n{\n" + gate + "}\n")
