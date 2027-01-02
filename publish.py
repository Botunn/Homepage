"""Publishes the Obsidian notes in Projects\\Hemsida to the website.

    Blogg\\*.md  blog posts     (publicera: true, datum: YYYY-MM-DD)
    Work\\*.md   projects       (publicera: true, thumbnail: image, kort, roll, studio, ordning, visa, länk)
    About.md    the About page (publicera: true)

The file name is the title. Removing `publicera: true` unpublishes.

    python publish.py             build the pages, commit and push (goes live)
    python publish.py --no-push   only build the files, to look at them first
"""
import datetime, json, re, shutil, subprocess, sys, unicodedata
from pathlib import Path

VAULT = Path(r"D:\Documents\Obsidian vaults\Projects")
NOTES = VAULT / "Hemsida" / "Blogg"
WORK = VAULT / "Hemsida" / "Work"
ABOUT = VAULT / "Hemsida" / "About.md"
REPO = Path(__file__).resolve().parent
POSTS = REPO / "_posts"
IMAGES = REPO / "assets" / "notes"
PROJECTS = REPO / "_projects"
ABOUT_PAGE = REPO / "about" / "index.md"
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


def add_image(name, images):
    if Path(name).suffix.lower() not in IMAGE_TYPES:
        sys.exit(f"'{name}' is not an image. Embedded notes cannot be published.")
    source = find_image(name)
    target = slugify(source.stem) + source.suffix.lower()
    if images.setdefault(target, source) != source:
        sys.exit(f"Two images would both be called {target}. Rename one of them.")
    return f"/assets/notes/{target}"


def convert(body, images):
    body = re.sub(r"%%.*?%%", "", body, flags=re.S)  # Obsidian comments stay private

    def embed(match):
        name, _, extra = match[1].partition("|")
        url = add_image(name, images)
        alt = "" if extra.isdigit() else extra
        return f"![{alt}]({url})"

    body = re.sub(r"!\[\[([^\]]+)\]\]", embed, body)
    # [[note]] and [[note|text]] point inside the vault, so keep only the text
    return re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", body)


def page(properties, body, images):
    lines = "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in properties.items())
    content = convert(body, images).strip()
    return f"---\n{lines}{MARKER}\n---\n{{% raw %}}\n{content}\n{{% endraw %}}\n"


def published(note):
    properties, body = read_note(note)
    return properties.get("publicera", "").lower() == "true", properties, body


def build_projects(images):
    projects = {}
    for note in sorted(WORK.glob("*.md")):
        show, properties, body = published(note)
        if not show:
            continue
        thumbnail = properties.get("thumbnail", "").strip("[]!")
        if not thumbnail:
            sys.exit(f"'{note.name}' needs  thumbnail: image-file-name")
        link = properties.get("länk", "")
        if link and not link.startswith(("https://", "http://", "/")):
            sys.exit(f"'{note.name}': länk must start with https:// or /")
        try:
            order = int(properties.get("ordning") or 100)
        except ValueError:
            sys.exit(f"'{note.name}': ordning must be a number")
        name = f"{slugify(note.stem)}.md"
        if name in projects:
            sys.exit(f"Two notes would both become {name}. Rename one of them.")
        projects[name] = page({
            "layout": "project", "title": note.stem, "order": order,
            "summary": properties.get("kort", ""), "role": properties.get("roll", ""),
            "studio": properties.get("studio", ""), "external": link,
            "popup": properties.get("visa", "").lower() != "sida",
            "thumbnail": add_image(thumbnail, images),
        }, body, images)
    return projects


def build_about(images):
    head = {"layout": "default", "title": "About"}
    body = ""
    if ABOUT.is_file():
        show, _, text = published(ABOUT)
        body = text if show else ""
    return page(head, "# About\n\n" + body, images)


def write_folder(folder, files):
    """Writes the files and removes earlier ones made by this script."""
    folder.mkdir(exist_ok=True)
    for old in folder.glob("*.md"):
        if old.name not in files and MARKER in old.read_text(encoding="utf-8"):
            old.unlink()
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")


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

    projects = build_projects(images)
    about = build_about(images)

    # Everything is checked, now write.
    write_folder(POSTS, posts)
    write_folder(PROJECTS, projects)
    ABOUT_PAGE.write_text(about, encoding="utf-8", newline="\n")
    if IMAGES.exists():
        shutil.rmtree(IMAGES)  # the folder is owned by this script
    for name, source in images.items():
        IMAGES.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, IMAGES / name)
    print(f"{len(posts)} post(s), {len(projects)} project(s), {len(images)} image(s).")


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], check=True,
                          capture_output=True, text=True).stdout


def push():
    paths = [p for p in ("_posts", "_projects", "about/index.md", "assets/notes")
             if git("ls-files", "--", p) or git("status", "--porcelain", "--", p)]
    if paths and git("status", "--porcelain", "--", *paths):
        git("add", "-A", "--", *paths)
        git("commit", "-m", "Update content from Obsidian", "--", *paths)
    git("push")
    print("Pushed. The site usually updates within a few minutes.")


if __name__ == "__main__":
    build()
    if "--no-push" not in sys.argv:
        push()
