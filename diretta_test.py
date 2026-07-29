from app.collectors.diretta.collector import DirettaCollector


collector = DirettaCollector()


result = collector.collect(
    "Napoli"
)


print(result)
print(result["players"][0])