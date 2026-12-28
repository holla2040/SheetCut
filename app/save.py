"""Save a text file whole or not at all."""
import time


def save(f, text, patience=5):
    """Dropbox and virus checkers hold a file for a moment just after it's written, and Windows then refuses to replace it. So keep trying."""
    tmp, until = f.with_suffix(".tmp"), time.monotonic() + patience
    while True:
        try:
            tmp.write_text(text, encoding="utf8")
            tmp.replace(f)
            return
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(0.05)
