from app.core.source_resolver import SourceResolver


resolver = SourceResolver()


print(
    resolver.get_source(
        "official",
        "Napoli"
    )
)


print(
    resolver.get_source(
        "diretta"
    )
)