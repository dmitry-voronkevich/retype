"""Discover and fingerprint the configured local EPUB shelf off the UI thread."""
import hashlib
import os
from threading import Event

from qt import QThread, pyqtSignal


class DrillShelfScan(QThread):
    result = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, paths):
        super().__init__()
        self.paths = tuple(paths)
        self.cancelled = Event()

    def cancel(self):
        self.cancelled.set()
        self.wait()

    def run(self):
        try:
            found = []
            seen = set()
            for path in self.paths:
                if not os.path.isdir(path):
                    raise OSError('Configured library folder is unavailable')
                def fail(error):
                    raise error
                for root, dirs, files in os.walk(path, onerror=fail):
                    dirs.sort()
                    for name in sorted(files):
                        if self.cancelled.is_set():
                            return
                        if not name.lower().endswith('.epub'):
                            continue
                        filename = os.path.join(root, name)
                        digest = hashlib.md5()
                        with open(filename, 'rb') as source:
                            while True:
                                if self.cancelled.is_set():
                                    return
                                chunk = source.read(1024 * 1024)
                                if not chunk:
                                    break
                                digest.update(chunk)
                        checksum = digest.hexdigest()
                        if checksum not in seen:
                            seen.add(checksum)
                            found.append((filename, checksum))
            if not self.cancelled.is_set():
                self.result.emit(found)
        except OSError as error:
            self.failed.emit(str(error))
