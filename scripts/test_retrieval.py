import os
import sys

from azure.identity import (
    DefaultAzureCredential,
    get_bearer_token_provider,
)
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from openai import OpenAI

credential = DefaultAzureCredential()

search_client = SearchClient(
    endpoint=os.environ["AZURE_SEARCH_ENDPOINT"],
    index_name=os.environ["AZURE_SEARCH_INDEX"],
    credential=credential,
)

openai_client = OpenAI(
    base_url=os.environ["AZURE_OPENAI_BASE_URL"],
    api_key=get_bearer_token_provider(
        credential,
        "https://cognitiveservices.azure.com/.default",
    ),
)

query = " ".join(sys.argv[1:]) or (
    "Can the AI execute a consolidation "
    "proposal without human approval?"
)

embedding = openai_client.embeddings.create(
    model="logistics-embeddings",
    input=query,
).data[0].embedding

vector_query = VectorizedQuery(
    vector=embedding,
    k_nearest_neighbors=3,
    fields="content_vector",
)

results = search_client.search(
    search_text=query,
    vector_queries=[vector_query],
    select=["source", "content"],
    top=3,
)

print(f"QUERY: {query}")

for i, result in enumerate(results, start=1):
    print(f"\nRESULT #{i}")
    print(f"Source: {result['source']}")
    print(f"Score: {result['@search.score']:.5f}")
    print(result["content"])
