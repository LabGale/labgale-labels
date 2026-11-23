import argparse

from .services.demo import create_demo_pdf


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("create-demo")
    demo.add_argument("--output", default="demo-label.pdf")
    args = parser.parse_args()
    if args.command == "create-demo":
        print(create_demo_pdf(args.output))


if __name__ == "__main__":
    main()
