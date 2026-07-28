class SourceResolver:

    SOURCES = {

        "diretta": {
            "base_url": "https://www.diretta.it"
        },

        "official": {
            "napoli": "https://sscnapoli.it"
        }

    }


    def get_source(self, source, team=None):

        if source == "official":
            return self.SOURCES[source].get(team.lower())

        return self.SOURCES[source]["base_url"]