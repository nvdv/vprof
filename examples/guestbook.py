"""Remote profiling example with Flask, Jinja2, and SQLite.

First launch vprof in remote mode:

    vprof -r

Then launch this script (requires Flask):

    uv run --with flask python examples/guestbook.py

Then profile the '/' or '/add' handlers:

    curl http://127.0.0.1:5000/profile/main
    curl --data "name=Alice&email=alice@example.com&message=Hello **world**" \\
        http://127.0.0.1:5000/profile/add

Check profiler_handler below for details.
"""

import collections
import contextlib
import datetime
import hashlib
import html
import os
import random
import re
import sqlite3
import tempfile
import urllib.parse

import flask
import jinja2
from markupsafe import Markup

from vprof import runner

DB = os.path.join(tempfile.gettempdir(), 'vprof_guestbook.db')
SEED_ENTRY_COUNT = 25_000

URL_RE = re.compile(r'https?://[^\s<>"\']+')
TAG_RE = re.compile(r'(?<!\w)#([a-zA-Z][a-zA-Z0-9_-]{1,24})')
CODE_RE = re.compile(r'`([^`]+)`')
BOLD_RE = re.compile(r'\*\*([^*]+)\*\*')
ITALIC_RE = re.compile(r'\*([^*]+)\*')
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

DB_SCHEMA = """
DROP TABLE IF EXISTS entry;
CREATE TABLE entry (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    message TEXT NOT NULL,
    tags TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_entry_created_at ON entry(created_at DESC);
"""

LAYOUT = """
<!doctype html>
<html>
  <head><title>Guestbook ({{ total_entries }} entries)</title></head>
  <body>
    <h1>Guestbook</h1>
    <form method="post" action="/add">
      Name: <input type="text" name="name"><br>
      Email: <input type="email" name="email"><br>
      Message: <textarea name="message"></textarea><br>
      <input type="submit" value="Post"><br>
    </form>
    <aside>
      <h2>Top tags</h2>
      <ul>
      {% for tag, count in top_tags %}
        <li><a href="/?tag={{ tag }}">#{{ tag }}</a> ({{ count }})</li>
      {% endfor %}
      </ul>
      <p>Active authors: {{ summary.unique_authors }} |
         Avg length: {{ summary.avg_length }} chars</p>
    </aside>
    <ul>
    {% for entry in entries %}
      <li>
        <img src="https://www.gravatar.com/avatar/{{ entry.avatar_hash }}?s=32">
        <strong>{{ entry.name }}</strong>
        <small>{{ entry.relative_time }}</small>
        <p>{{ entry.rendered_message }}</p>
        {% if entry.tags %}
          <div>
          {% for tag in entry.tags %}
            <span>#{{ tag }}</span>
          {% endfor %}
          </div>
        {% endif %}
      </li>
    {% endfor %}
    </ul>
  </body>
</html>
"""

SAMPLE_AUTHORS = (
    ('Alice', 'alice@example.com'),
    ('Bob', 'bob@example.com'),
    ('Carol', 'carol@example.com'),
    ('Dan', 'dan@example.com'),
    ('Eve', 'eve@example.com'),
    ('Frank', 'frank@example.com'),
    ('Hannah', 'hannah@example.com'),
    ('Ivan', 'ivan@example.com'),
)
SAMPLE_TOPICS = (
    'Stopped by to say **hello**! Really enjoying the clean guestbook layout '
    'at https://example.com/guestbook #hello #feedback',
    'Testing out *inline formatting* and `code snippets` in a guestbook note. '
    'Links like https://example.com/docs/formatting work nicely! #guestbook',
    'Great place to leave a quick **note** while visiting the site. '
    'Checking out the `#tags` filter and search bar today. #visit #tags',
    'Leaving a short *greeting* from our team — thanks for keeping this '
    'guestbook online at https://example.com/about #greetings #community',
    'Tried posting with `markdown` and **bold** text; everything rendered '
    'cleanly and fast. See you next time! #feedback #welcome',
)


def connect_to_db():
    """Establishes connection to SQLite."""
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def extract_tags(message):
    """Extracts sorted unique hashtags from a guestbook message."""
    return sorted({m.group(1).lower() for m in TAG_RE.finditer(message)})


def seed_sample_entries(db, count=SEED_ENTRY_COUNT):
    """Populates the database with deterministic sample guestbook entries."""
    rng = random.Random(42)
    base_time = datetime.datetime(
        2026, 11, 30, 12, 0, tzinfo=datetime.timezone.utc
    )
    rows = []
    for i in range(count):
        name, email = SAMPLE_AUTHORS[i % len(SAMPLE_AUTHORS)]
        body = SAMPLE_TOPICS[i % len(SAMPLE_TOPICS)]
        message = f'{body} (entry #{i + 1})'
        tags = ','.join(extract_tags(message))
        delta = datetime.timedelta(minutes=rng.randint(1, 60 * 24 * 14))
        created_at = (base_time - delta).isoformat()
        rows.append((name, email, message, tags, created_at))
    db.executemany(
        'INSERT INTO entry (name, email, message, tags, created_at) '
        'VALUES (?, ?, ?, ?, ?)',
        rows,
    )


def init_db(seed_count=SEED_ENTRY_COUNT):
    """Initializes SQLite schema and seeds sample entries."""
    with contextlib.closing(connect_to_db()) as db:
        db.cursor().executescript(DB_SCHEMA)
        if seed_count > 0:
            seed_sample_entries(db, seed_count)
        db.commit()


def validate_entry(name, email, message):
    """Validates and normalizes submitted guestbook form fields."""
    clean_name = name.strip()
    clean_email = email.strip().lower()
    clean_msg = message.strip()
    if not clean_name or len(clean_name) > 80:
        raise ValueError('Name must be between 1 and 80 characters')
    if clean_email and not EMAIL_RE.match(clean_email):
        raise ValueError('Invalid email address')
    if not clean_msg or len(clean_msg) > 2000:
        raise ValueError('Message must be between 1 and 2000 characters')
    return clean_name, clean_email or 'anonymous@example.com', clean_msg


def linkify_urls(escaped_text):
    """Converts http/https URLs in HTML-escaped text into safe anchor tags."""
    def _replace(match):
        raw_url = match.group(0)
        parts = urllib.parse.urlsplit(raw_url)
        if parts.scheme not in ('http', 'https') or not parts.netloc:
            return raw_url
        label = parts.netloc + parts.path
        if len(label) > 48:
            label = label[:45] + '...'
        return f'<a href="{raw_url}" rel="noopener">{label}</a>'

    return URL_RE.sub(_replace, escaped_text)


def render_inline_markup(escaped_text):
    """Renders lightweight `code`, **bold**, and *italic* markup."""
    text = CODE_RE.sub(r'<code>\1</code>', escaped_text)
    text = BOLD_RE.sub(r'<strong>\1</strong>', text)
    return ITALIC_RE.sub(r'<em>\1</em>', text)


def format_message(raw_message):
    """Escapes raw text and renders inline markup and clickable URLs."""
    escaped = html.escape(raw_message)
    with_links = linkify_urls(escaped)
    return Markup(render_inline_markup(with_links))


def build_avatar_hash(email):
    """Computes a normalized Gravatar-style SHA256 digest for an email."""
    normalized = email.strip().lower().encode('utf-8')
    return hashlib.sha256(normalized).hexdigest()


def format_relative_time(iso_timestamp, now):
    """Formats an ISO-8601 timestamp as a compact relative age string."""
    created = datetime.datetime.fromisoformat(iso_timestamp)
    seconds = max(0, int((now - created).total_seconds()))
    if seconds < 60:
        return f'{seconds}s ago'
    if seconds < 3600:
        return f'{seconds // 60}m ago'
    if seconds < 86400:
        return f'{seconds // 3600}h ago'
    return f'{seconds // 86400}d ago'


def fetch_entries(db, tag_filter='', search_query=''):
    """Queries guestbook entries from SQLite with optional tag/text filters."""
    clauses = []
    params = []
    if tag_filter:
        clauses.append("',' || tags || ',' LIKE ?")
        params.append(f'%,{tag_filter.lower()},%')
    if search_query:
        clauses.append('(name LIKE ? OR message LIKE ?)')
        like_term = f'%{search_query}%'
        params.extend([like_term, like_term])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ''
    sql = (
        'SELECT id, name, email, message, tags, created_at '
        f'FROM entry {where} ORDER BY id DESC'
    )
    return db.execute(sql, params).fetchall()


def prepare_entry_view(row, now):
    """Transforms a raw SQLite row into a template-ready entry dict."""
    tags = [t for t in row['tags'].split(',') if t]
    return {
        'id': row['id'],
        'name': row['name'],
        'avatar_hash': build_avatar_hash(row['email']),
        'rendered_message': format_message(row['message']),
        'raw_length': len(row['message']),
        'tags': tags,
        'relative_time': format_relative_time(row['created_at'], now),
    }


def compute_tag_stats(entries, top_n=8):
    """Returns the top N hashtags across prepared guestbook entries."""
    counts = collections.Counter()
    for entry in entries:
        counts.update(entry['tags'])
    return counts.most_common(top_n)


def compute_activity_summary(entries):
    """Computes author diversity and average message length metrics."""
    if not entries:
        return {'unique_authors': 0, 'avg_length': 0}
    authors = {entry['name'] for entry in entries}
    avg_len = round(
        sum(entry['raw_length'] for entry in entries) / len(entries), 1
    )
    return {'unique_authors': len(authors), 'avg_length': avg_len}


def build_guestbook_view(rows):
    """Builds the full view model for the guestbook landing page."""
    now = datetime.datetime.now(datetime.timezone.utc)
    entries = [prepare_entry_view(row, now) for row in rows]
    return {
        'entries': entries,
        'total_entries': len(entries),
        'top_tags': compute_tag_stats(entries),
        'summary': compute_activity_summary(entries),
    }


def render_guestbook_page(view_model):
    """Compiles and renders the guestbook Jinja2 template."""
    env = jinja2.Environment(autoescape=True)
    template = env.from_string(LAYOUT)
    return template.render(**view_model)


app = flask.Flask('guestbook')


@app.before_request
def before_request():
    """Establishes SQLite connection before request."""
    flask.g.db = connect_to_db()


@app.teardown_request
def teardown_request(_exception):
    """Closes SQLite connection after request is processed."""
    db = getattr(flask.g, 'db', None)
    if db is not None:
        db.close()


@app.route('/')
def show_guestbook():
    """Returns all existing guestbook records."""
    tag_filter = flask.request.args.get('tag', '').strip()
    search_query = flask.request.args.get('q', '').strip()
    rows = fetch_entries(flask.g.db, tag_filter, search_query)
    view_model = build_guestbook_view(rows)
    return render_guestbook_page(view_model)


@app.route('/add', methods=['POST'])
def add_entry():
    """Validates and inserts a single guestbook record."""
    name, email, message = validate_entry(
        flask.request.form.get('name', ''),
        flask.request.form.get('email', ''),
        flask.request.form.get('message', ''),
    )
    tags = ','.join(extract_tags(message))
    created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    flask.g.db.execute(
        'INSERT INTO entry (name, email, message, tags, created_at) '
        'VALUES (?, ?, ?, ?, ?)',
        (name, email, message, tags, created_at),
    )
    flask.g.db.commit()
    return flask.redirect('/')


@app.route('/profile/<uri>', methods=['GET', 'POST'])
def profiler_handler(uri):
    """Profiles a guestbook handler and sends results to a remote vprof."""
    # HTTP method should be GET.
    if uri == 'main':
        runner.run(show_guestbook, 'cmhp')
    # HTTP method should be POST since add_entry reads request.form.
    elif uri == 'add':
        runner.run(add_entry, 'cmhp')
    return flask.redirect('/')


if __name__ == '__main__':
    init_db()
    app.run()
