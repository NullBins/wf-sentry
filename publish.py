"""Check the release manifest, then optionally publish to a NEW personal repository."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
NAME = "wf-sentry"
TAG = "v0.1.0"


def execute(*args, cwd=ROOT):
    return subprocess.run(args, check=True, cwd=cwd, stdout=subprocess.PIPE,
                          text=True).stdout.strip()


def copy_verified(target):
    for row in (ROOT / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
        digest, name = row.split("  ", 1)
        path = ROOT / name
        if (".." in Path(name).parts or Path(name).is_absolute() or
                ".git" in Path(name).parts or path.is_symlink() or
                not path.resolve().is_relative_to(ROOT)):
            raise ValueError("Unexpected file path")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Changed release file: " + name)
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
    shutil.copyfile(ROOT / "MANIFEST.sha256", target / "MANIFEST.sha256")


def verify_tree(stage, tree):
    """Compare file trees using the remote repository's Git object format."""
    local = execute("git", "write-tree", cwd=stage)
    if len(local) != len(tree):
        algorithm = {40: "sha1", 64: "sha256"}.get(len(tree))
        if not algorithm:
            raise ValueError("Unknown Git object format")
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp)
            copy_verified(other)
            execute("git", "init", "-q", "-b", "main", "--object-format=" + algorithm, cwd=other)
            execute("git", "-c", "core.autocrlf=false", "add", "-f", ".", cwd=other)
            local = execute("git", "write-tree", cwd=other)
    if tree != local:
        raise ValueError("Remote tree differs. Review manually.")


def release(repo, sha):
    print("Checking Tests for", sha, flush=True)
    for _ in range(60):
        run = execute("gh", "run", "list", "-R", repo, "--commit", sha, "--event", "push",
                      "--json", "databaseId,name", "--jq",
                      '[.[] | select(.name=="Tests")][0].databaseId // empty')
        if run:
            break
        time.sleep(3)
    else:
        raise ValueError("Tests not found. Check Actions, then retry --release-only.")
    execute("gh", "run", "watch", run, "-R", repo, "--exit-status")
    if execute("gh", "run", "view", run, "-R", repo, "--json", "conclusion",
               "--jq", ".conclusion") != "success":
        raise ValueError("Tests did not succeed")
    print(execute("gh", "release", "create", TAG, "-R", repo, "--target", sha,
                  "--title", "Webflow Sentry " + TAG, "-F", "docs/RELEASE.md"))
    print(execute("gh", "release", "view", TAG, "-R", repo, "--json", "url", "--jq", ".url"))


def main():
    os.environ["GH_HOST"] = "github.com"
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", metavar="LOGIN", help="Create a NEW public repo and release")
    mode.add_argument("--release-only", metavar="LOGIN", help="Retry release of a matching main")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        copy_verified(stage)
        execute(sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v", cwd=stage)
        execute("git", "init", "-q", "-b", "main", cwd=stage)
        execute("git", "-c", "core.autocrlf=false", "add", "-f", ".", cwd=stage)
        execute("git", "diff", "--cached", "--check", cwd=stage)
        print(execute("git", "ls-files", cwd=stage), flush=True)
        login = args.publish or args.release_only
        if not login:
            print("Dry run OK. No remote changes.")
            return
        if not re.fullmatch("[a-zA-Z0-9-]+", login) or execute(
                "gh", "api", "user", "--hostname", "github.com", "--jq", ".login") != login:
            raise ValueError("Check your exact GitHub login")
        repo = "github.com/" + login + "/" + NAME
        if args.publish:
            uid = execute("gh", "api", "user", "--hostname", "github.com", "--jq", ".id")
            execute("git", "-c", "user.name=" + login, "-c",
                    f"user.email={uid}+{login}@users.noreply.github.com",
                    "commit", "-qm", "Release Webflow Sentry " + TAG, cwd=stage)
            sha = execute("git", "rev-parse", "HEAD", cwd=stage)
            print(execute("gh", "repo", "create", login + "/" + NAME, "--public",
                          "--description", "Offline Nginx and AWS VPC flow log analysis"))
            execute("git", "-c", "credential.helper=", "-c",
                    "credential.helper=!gh auth git-credential", "push",
                    "https://" + repo + ".git", "HEAD:refs/heads/main", cwd=stage)
        else:
            sha = execute("gh", "api", "repos/" + login + "/" + NAME + "/commits/main",
                          "--hostname", "github.com", "--jq", ".sha")
        tree = execute("gh", "api", "repos/" + login + "/" + NAME + "/git/commits/" + sha,
                       "--hostname", "github.com", "--jq", ".tree.sha")
        verify_tree(stage, tree)
        release(repo, sha)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
