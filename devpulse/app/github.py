"""Thin, well-behaved client for the GitHub REST API (public data only)."""
import requests

API_ROOT = "https://api.github.com"
PAGE_SIZE = 100


class GitHubError(Exception):
    """An error we can show to the user. `status` is the HTTP status to return."""

    def __init__(self, message, status=502, reset_at=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.reset_at = reset_at  # unix time when the rate limit resets, if known


class GitHubClient:
    def __init__(self, token=None, session=None, timeout=10):
        self.session = session or requests.Session()
        self.session.headers.update({
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "DevPulse-profile-analyzer",
        })
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"
        self.timeout = timeout

    def _get(self, path, params=None):
        try:
            response = self.session.get(f"{API_ROOT}{path}", params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise GitHubError("Could not reach GitHub. Check your connection and try again.") from exc

        if response.status_code == 404:
            raise GitHubError("GitHub user not found.", 404)
        if response.status_code in (403, 429):
            if response.status_code == 429 or response.headers.get("X-RateLimit-Remaining") == "0":
                reset = response.headers.get("X-RateLimit-Reset", "")
                raise GitHubError(
                    "GitHub API rate limit reached. Please try again later.",
                    429, int(reset) if reset.isdigit() else None)
            raise GitHubError("GitHub refused the request.")
        if not response.ok:
            raise GitHubError(f"GitHub returned an unexpected error ({response.status_code}).")
        return response.json()

    def _paged(self, path, max_pages, params=None):
        items = []
        for page in range(1, max_pages + 1):
            chunk = self._get(path, {**(params or {}), "per_page": PAGE_SIZE, "page": page})
            items.extend(chunk)
            if len(chunk) < PAGE_SIZE:
                break
        return items

    def get_user(self, username):
        return self._get(f"/users/{username}")

    def get_repos(self, username, max_pages=3):
        return self._paged(f"/users/{username}/repos", max_pages, {"type": "owner", "sort": "pushed"})

    def get_events(self, username, max_pages=2):
        try:
            return self._paged(f"/users/{username}/events/public", max_pages)
        except GitHubError as exc:
            if exc.status == 404:  # activity is a bonus; don't fail the whole analysis
                return []
            raise
