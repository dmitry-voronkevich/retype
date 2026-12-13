"""An in-memory Book protocol adapter for attributed drill sentences."""
from html import escape


class DrillBook:
    def __init__(self, sentences):
        self.path = ''
        self.title = 'Daily Drill'
        self.progress = 0.0
        self.dirty = False
        self.chapter_lookup = {}
        self.sentences = tuple(sentences)
        self.chapters = [
            {'html': '<p style="white-space: pre-wrap">{}</p>'.format(
                escape(sentence.text)),
             'plain': sentence.text, 'len': len(sentence.text),
             'links': [], 'images': []}
            for sentence in self.sentences
        ]

    def updateProgress(self, progress):
        self.progress = progress
