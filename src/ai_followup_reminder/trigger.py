"""Manual trigger entry point for processing the configured mock lead file."""

import json

from .automation import default_service


def main() -> None:
    results = default_service().process_all_mock_leads()
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()