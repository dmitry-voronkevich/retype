"""Discover, fingerprint and open local EPUBs off the UI thread."""
import hashlib
import os
from tempfile import TemporaryFile
from threading import Event

from ebooklib import epub

from qt import QThread, pyqtSignal


class DrillShelfScan(QThread):
    result = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, paths, cached_checksums=None):
        super().__init__()
        self.paths = tuple(paths)
        self.cancelled = Event()
        self.errors = []
        self.cached_checksums = cached_checksums
        self.books = {}

    def cancel(self):
        self.cancelled.set()

    def run(self):
        try:
            found = []
            seen = set()
            for path in self.paths:
                if not os.path.isdir(path):
                    self.errors.append('Configured library folder is unavailable')
                    continue
                def fail(error):
                    self.errors.append(str(error))
                for root, dirs, files in os.walk(path, onerror=fail):
                    dirs.sort()
                    for name in sorted(files):
                        if self.cancelled.is_set():
                            return
                        if not name.lower().endswith('.epub'):
                            continue
                        filename = os.path.join(root, name)
                        digest = hashlib.md5()
                        try:
                            with open(filename, 'rb') as source, TemporaryFile() as snapshot:
                                while True:
                                    if self.cancelled.is_set():
                                        return
                                    chunk = source.read(1024 * 1024)
                                    if not chunk:
                                        break
                                    digest.update(chunk)
                                    snapshot.write(chunk)
                                checksum = digest.hexdigest()
                                if checksum not in seen:
                                    if self.cached_checksums is not None and checksum not in self.cached_checksums:
                                        snapshot.seek(0)
                                        self.books[checksum] = epub.read_epub(
                                            snapshot, options={'ignore_ncx': True})
                                    seen.add(checksum)
                                    found.append((filename, checksum))
                        except Exception as error:
                            self.errors.append(str(error))
                            continue
            if not self.cancelled.is_set():
                self.result.emit(found)
        except OSError as error:
            self.failed.emit(str(error))
