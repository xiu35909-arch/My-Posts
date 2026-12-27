"""Run from the public checkout. The sibling queue is never staged."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def publish(now, preview):
    queue = Path("../queue")
    posts = json.loads((queue / "queue.json").read_text())
    check(len(posts) == 8, "Unexpected queue length")
    articles = Path("articles")
    published = [p for p in posts if (articles / p["folder"] / "README.md").is_file()]
    count = len(published)
    check(count and published == posts[:count], "Unexpected article order")
    if count == len(posts):
        return "complete"

    today = now.date().isoformat()
    dates = git("log", "--format=%(trailers:key=Published-CST,valueonly)", "--", "articles").split()
    check(len(dates) == count and sorted(set(dates), reverse=True) == dates, "Check publication history")
    if not preview and (today <= dates[0] or now.hour < 20):
        return "skipped"

    post = posts[count]
    folder = post["folder"]
    check(re.fullmatch(r"[0-9]{2}-[a-z0-9-]+", folder), "Invalid folder")
    dest = articles / folder
    files = post["files"]
    check("README.md" in files and len(files) > 1, "Missing content")
    for name, digest in files.items():
        check(re.fullmatch(r"README\.md|images/[0-9]{2}\.png", name), "Invalid filename")
        src = queue / folder / name
        check(hashlib.sha256(src.read_bytes()).hexdigest() == digest, "File checksum mismatch")

    index = Path("README.md")
    text = index.read_text()
    previous = f"(articles/{published[-1]['folder']}/README.md)"
    check(text.count(previous) == 1 and str(dest) not in text, "Review the index")
    offset = text.rfind("\n", 0, text.index(previous)) + 1
    row = f"| {post['date']} | {post['topic']} | [{post['title']}]({dest}/README.md) | [原文]({post['url']}) |\n"

    (dest / "images").mkdir(parents=True)
    for name in files:
        shutil.copyfile(queue / folder / name, dest / name)
    index.write_text(text[:offset] + row + text[offset:])
    git("add", "--", str(index), str(dest))
    expected = {str(index)} | {str(dest / f) for f in files}
    check(set(git("diff", "--cached", "--name-only").splitlines()) == expected, "Unexpected files")
    if preview:
        git("push", "--dry-run", "origin", "HEAD:main")
        print(f"Verified next article {count+1}/8, {len(files)-1} images. No upload.")
        return "preview"

    git("commit", "-m", post["title"], "-m", "Published-CST: " + today)
    git("push", "origin", "HEAD:main")
    check(git("ls-remote", "origin", "refs/heads/main").split()[0] == git("rev-parse", "HEAD"),
          "Remote verification failed")
    return "complete" if count + 1 == len(posts) else "published"


if __name__ == "__main__":
    status = publish(datetime.now(ZoneInfo("Asia/Shanghai")), os.environ["GITHUB_EVENT_NAME"] != "schedule")
    print(status)
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print("status=" + status, file=output)
