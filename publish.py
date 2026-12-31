"""Publishes blog posts from the Obsidian folder to the website.

A note is published when its properties contain `publicera: true` and `datum: YYYY-MM-DD`.
The file name is the title. Removing `publicera: true` unpublishes the post.

    python publish.py             build the posts, commit and push (goes live)
    python publish.py --no-push   only build the files, to look at them first
"""
import datetime, json, re, shutil, subprocess, sys, unicodedata
from pathlib import Path

VAULT = Path(r"D:\Documents\Obsidian vaults\Projects")
NOTES = VAULT / "Hemsida" / "Blogg"
REPO = Path(__file__).resolve().parent
POSTS = REPO / "_posts"
IMAGES = REPO / "assets" / "blog"
MARKER = "source: obsidian"
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "post"


def read_note(path):
    text = path.read_text(encoding="utf-8-sig")
    match = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if not match:
        return {}, text
    properties = {}
    for line in match[1].splitlines():
        key, colon, value = line.partition(":")
        if colon and not key.startswith((" ", "-")):
            properties[key.strip().lower()] = value.strip().strip("\"'")
    return properties, match[2]


def find_image(name):
    hits = [p for p in VAULT.rglob(Path(name).name) if p.is_file()]
    if len(hits) != 1:
        sys.exit(f"Image '{name}': found {len(hits)} files in the vault, need exactly one.")
    return hits[0]


def convert(body, images):
    body = re.sub(r"%%.*?%%", "", body, flags=re.S)  # Obsidian comments stay private

    def embed(match):
        name, _, extra = match[1].partition("|")
        if Path(name).suffix.lower() not in IMAGE_TYPES:
            sys.exit(f"'![[{name}]]' is not an image. Embedded notes cannot be published.")
        source = find_image(name)
        target = slugify(source.stem) + source.suffix.lower()
        if images.setdefault(target, source) != source:
            sys.exit(f"Two images would both be called {target}. Rename one of them.")
        alt = "" if extra.isdigit() else extra
        return f"![{alt}](/assets/blog/{target})"

    body = re.sub(r"!\[\[([^\]]+)\]\]", embed, body)
    # [[note]] and [[note|text]] point inside the vault, so keep only the text
    return re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", body)


def build():
    if not NOTES.is_dir():
        sys.exit(f"Cannot find the blog folder: {NOTES}")
    posts, images = {}, {}
    for note in sorted(NOTES.glob("*.md")):
        properties, body = read_note(note)
        if properties.get("publicera", "").lower() != "true":
            continue
        try:
            date = datetime.date.fromisoformat(properties.get("datum", ""))
        except ValueError:
            sys.exit(f"'{note.name}' needs a date, for example  datum: {datetime.date.today()}")
        name = f"{date}-{slugify(note.stem)}.md"
        if name in posts:
            sys.exit(f"Two notes would both become {name}. Rename one of them.")
        posts[name] = (
            f"---\nlayout: post\ntitle: {json.dumps(note.stem, ensure_ascii=False)}\n{MARKER}\n---\n"
            f"{{% raw %}}\n{convert(body, images).strip()}\n{{% endraw %}}\n"
        )
        if date > datetime.date.today():
            print(f"Note: '{note.stem}' is dated {date}. Run the script again on that day to show it.")

    # Everything is checked, now write. Only posts made by this script are removed.
    POSTS.mkdir(exist_ok=True)
    for old in POSTS.glob("*.md"):
        if old.name not in posts and MARKER in old.read_text(encoding="utf-8"):
            old.unlink()
    for name, text in posts.items():
        (POSTS / name).write_text(text, encoding="utf-8", newline="\n")
    if IMAGES.exists():
        shutil.rmtree(IMAGES)  # the folder is owned by this script
    for name, source in images.items():
        IMAGES.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, IMAGES / name)
    print(f"{len(posts)} post(s), {len(images)} image(s).")


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True,
                          capture_output=True, text=True).stdout


def push():
    paths = [p for p in ("_posts", "assets/blog")
             if git("ls-files", "--", p) or git("status", "--porcelain", "--", p)]
    if paths and git("status", "--porcelain", "--", *paths):
        git("add", "-A", "--", *paths)
        git("commit", "-m", "Update blog posts", "--", *paths)
    git("push")
    print("Pushed. The site usually updates within a few minutes.")


if __name__ == "__main__":
    build()
    if "--no-push" not in sys.argv:
        push()
