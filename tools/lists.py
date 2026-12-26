"""Read and change the three lists of the demo over the SharePoint REST API, as the signed-in builder."""
from __future__ import annotations

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from tools import envfile, signin

CHANGE, REMOVE = ({"X-HTTP-Method": method, "IF-MATCH": "*"} for method in ("MERGE", "DELETE"))


def patient_session() -> requests.Session:
    """Reading is repeated when the connection breaks or the service is busy; a change is never sent twice."""
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=Retry(total=5, backoff_factor=1, status_forcelist=(429, 502, 503, 504), allowed_methods=("GET",), raise_on_status=False)))
    return session


class Lists:
    def __init__(self):
        self.settings = envfile.read()
        self.http = patient_session()
        self.http.headers.update({"Authorization": "Bearer " + signin.token("sharepoint"), "Accept": "application/json;odata=nometadata", "Content-Type": "application/json;odata=nometadata"})

    def _call(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> dict:
        reply = self.http.request(method, f"{self.settings['SITE_URL']}/_api/web/lists/getbytitle('{path}", json=body, headers=headers, timeout=60)
        if not reply.ok:
            raise RuntimeError(f"{method} {path.split('?')[0]} -> {reply.status_code}: {reply.text[:300]}")
        return reply.json() if reply.content else {}

    def rows(self, name: str) -> list[dict]:
        return self._call("GET", f"{name}')/items?$top=2000&$orderby=Id")["value"]

    def change(self, name: str, item: int, **values) -> None:
        self._call("POST", f"{name}')/items({item})", values, CHANGE)

    def remove(self, name: str, item: int) -> None:
        self._call("POST", f"{name}')/items({item})", None, REMOVE)

    def versions(self, name: str, item: int) -> int:
        return len(self._call("GET", f"{name}')/items({item})/versions?$select=VersionLabel")["value"])
