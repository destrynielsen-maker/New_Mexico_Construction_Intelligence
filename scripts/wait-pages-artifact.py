"""Wait for the exact archive to appear in the public Actions run listing."""
import json
import os
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def wait_for_artifact(repo, run_id, expected_name, expected_id, *, attempts=12, request=urlopen, pause=time.sleep):
    query = urlencode({"name": expected_name})
    endpoint = f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/artifacts?{query}"
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "new-mexico-permit-pages-acceptance",
        "Cache-Control": "no-cache",
    }
    for attempt in range(attempts):
        with request(Request(endpoint, headers=headers), timeout=8) as response:
            artifacts = json.load(response)["artifacts"]
        if artifacts:
            if len(artifacts) == 1:
                artifact = artifacts[0]
                if artifact["id"] == expected_id and artifact["name"] == expected_name and not artifact["expired"]:
                    return
            raise RuntimeError("The public run listing does not uniquely identify the verified archive")
        if attempt + 1 < attempts:
            pause(5)
    raise RuntimeError("The verified archive did not appear in the public run listing")


if __name__ == "__main__":
    wait_for_artifact(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"],
                      os.environ["ARTIFACT_NAME"], int(os.environ["ARTIFACT_ID"]))
    print("Verified Pages artifact is visible to the Actions REST listing")
