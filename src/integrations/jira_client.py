import requests
from requests.auth import HTTPBasicAuth

from src.config import require_env

CAMPOS = ["summary", "description", "issuetype", "parent", "labels"]


class JiraClient:
    def __init__(self, base_url=None, email=None, token=None, session=None):
        if not (base_url and email and token):
            base_url, email, token = require_env(
                "JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"
            )
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()
        self.session.auth = HTTPBasicAuth(email, token)
        self.session.headers.update(
            {"Accept": "application/json", "Content-Type": "application/json"}
        )

    def _check(self, response, contexto):
        if response.status_code >= 400:
            raise RuntimeError(
                f"Jira: erro {response.status_code} ao {contexto}: "
                f"{response.text[:300]}"
            )
        try:
            return response.json()
        except ValueError:
            raise RuntimeError(
                f"Jira respondeu algo que não é JSON (status {response.status_code}, "
                f"{response.url}). Confira o JIRA_URL no .env: deve ser apenas "
                f"https://suaempresa.atlassian.net, sem /jira, sem barra final e sem aspas. "
                f"Início da resposta: {response.text[:120]!r}"
            )

    def buscar_issue(self, issue_key):
        response = self.session.get(
            f"{self.base_url}/rest/api/3/issue/{issue_key}",
            params={"fields": ",".join(CAMPOS)},
            timeout=30,
        )
        return self._check(response, f"buscar {issue_key}")
