"""An in-memory Book protocol adapter for attributed drill sentences."""
from html import escape


class DrillBook:
    def __init__(self, sentences):
        self.path = ''
        self.title = 'Daily Drill'
        self.progress = 0.0
        self.dirty = False
        self.chapter_lookup = {}
        self.sentences = []
        self.chapters = []
        for sentence in sentences:
            self.append(sentence)

    def append(self, sentence):
        self.sentences.append(sentence)
        self.chapters.append({
            'html': '<p style="white-space: pre-wrap">{}</p>'.format(escape(sentence.text)),
            'plain': sentence.text, 'len': len(sentence.text),
            'links': [], 'images': []})

    def updateProgress(self, progress):
        self.progress = progress
