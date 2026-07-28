class DirettaParser:

    def parse(self, html, title, url):

        return {
            "source": "diretta.it",
            "title": title,
            "url": url,
            "html_size": len(html),
            "status": "parsed"
        }