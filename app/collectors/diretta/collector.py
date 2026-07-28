from app.collectors.base.base_collector import BaseCollector
from app.core.browser import BrowserManager
from app.core.source_resolver import SourceResolver
from app.collectors.diretta.parser import DirettaParser

class DirettaCollector:

    def __init__(self):

        self.browser = BrowserManager(
            headless=True
        )

        self.resolver = SourceResolver()

        self.parser = DirettaParser()


    def collect(self, team):

        url = self.resolver.get_source(
            "diretta"
        )

        self.browser.start()

        self.browser.goto(url)

        html = self.browser.html()

        title = self.browser.title()

        result = self.parser.parse(
            html,
            title,
            url
        )

        self.browser.close()

        return result