"""Read-only deployment smoke check; never creates production fixtures."""

import argparse
import json
import urllib.error
import urllib.request


def check(base_url: str) -> None:
    for path in (
        "/health",
        "/api/v1/catalog/varieties",
        "/api/v1/catalog/bouquets",
        "/api/v1/catalog/materials",
    ):
        with urllib.request.urlopen(
            base_url.rstrip("/") + path, timeout=15
        ) as response:
            result = json.load(response)
            if path == "/health":
                assert result.get("status") == "ok", result
            else:
                assert isinstance(result, list), (path, result)
            print(f"OK {path}: HTTP {response.status}")
    for path in (
        "/api/v1/auth/me",
        "/api/v1/orders",
        "/api/v1/admin/dashboard",
        "/api/v1/admin/reports",
    ):
        try:
            urllib.request.urlopen(base_url.rstrip("/") + path, timeout=15)
        except urllib.error.HTTPError as error:
            assert error.code in (401, 403), (path, error.code)
            print(f"OK {path}: access denied ({error.code})")
        else:
            raise AssertionError(f"Unauthenticated resource exposed: {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://localhost:8000")
    check(parser.parse_args().url)
