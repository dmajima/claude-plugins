"""Check whether environment.yaml parses, without printing any of its contents."""

import sys

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


def main(path):
    try:
        import yaml
    except ImportError:
        print("PyYAML unavailable", file=sys.stderr)
        return 1

    try:
        with open(path, encoding="utf-8") as source:
            yaml.safe_load(source)
    except OSError:
        print("Cannot read environment.yaml", file=sys.stderr)
        return 1
    except (yaml.YAMLError, ValueError, OverflowError, RecursionError):
        print("Cannot parse environment.yaml", file=sys.stderr)
        return 2
    print("environment.yaml parse OK")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Expected a path to environment.yaml")
    sys.exit(main(sys.argv[1]))
