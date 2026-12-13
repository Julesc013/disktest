"""Shared product fixtures. Test cases own the expected outcomes."""
from support.publication import FakeCurrentGitHub


class ProductGitHub(FakeCurrentGitHub):
    def api(self, endpoint, missing_ok=False):
        if "/git/ref/heads/release/" in endpoint:
            self.events.append(("api", endpoint))
            branch = endpoint.split("/git/ref/heads/", 1)[1]
            return {"ref": "refs/heads/" + branch, "object": {"type": "commit", "sha": self.main}}
        return super().api(endpoint, missing_ok)

    def seed(self, draft, names=()):
        super().seed(draft, names)
        self.release["prerelease"] = self.local.get("prerelease", False)

    def command(self, arguments, missing_ok=False):
        if list(arguments[:2]) == ["release", "edit"]:
            self.events.append(("command", list(arguments)))
            if not self.release["draft"] or len(self.release["assets"]) != len(self.local["files"]):
                raise AssertionError("Only complete verified drafts publish")
            self.release["draft"] = False
            if "--latest=true" in arguments:
                self.latest = {"id": self.release["id"], "tag_name": self.release["tag_name"]}
            return b"synthetic publish"
        return super().command(arguments, missing_ok)
