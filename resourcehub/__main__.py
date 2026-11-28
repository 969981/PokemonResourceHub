import argparse
import json
from resourcehub.catalog import load_catalog, validate_catalog
from resourcehub.database import init_db

def main():
    parser = argparse.ArgumentParser(prog="resourcehub")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate-catalog")
    init = sub.add_parser("init-db")
    init.add_argument("--out", required=True)
    pkhex = sub.add_parser("import-pkhex")
    pkhex.add_argument("--source", required=True)
    pkhex.add_argument("--out", required=True)
    pkhex.add_argument("--strict", action="store_true")
    home = sub.add_parser("import-home")
    home.add_argument("--source", required=True)
    home.add_argument("--out", required=True)
    from resourcehub.resolver.cli import configure, run
    configure(sub)
    args = parser.parse_args()
    if args.command == "validate-catalog":
        print(f"Validated {validate_catalog(load_catalog())} game/source families")
    elif args.command == "import-pkhex":
        from resourcehub.importers.pkhex import export
        print(json.dumps(export(args.source, args.out, strict=args.strict), indent=2))
    elif args.command == "import-home":
        from resourcehub.importers.home import export
        print(json.dumps(export(args.source, args.out), indent=2))
    elif args.command in ("build-unified","resolve","resolve-pokemon"):
        print(json.dumps(run(args), ensure_ascii=False, indent=2))
    elif args.command == "init-db":
        print(init_db(args.out))

if __name__ == "__main__":
    main()
