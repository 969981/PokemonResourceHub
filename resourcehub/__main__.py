import argparse
from resourcehub.catalog import load_catalog, validate_catalog
from resourcehub.database import init_db

def main():
    parser = argparse.ArgumentParser(prog="resourcehub")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate-catalog")
    init = sub.add_parser("init-db")
    init.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.command == "validate-catalog":
        print(f"Validated {validate_catalog(load_catalog())} game/source families")
    elif args.command == "init-db":
        print(init_db(args.out))

if __name__ == "__main__":
    main()
