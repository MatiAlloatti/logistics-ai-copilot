import os

from azure.identity import (
    DefaultAzureCredential,
    get_bearer_token_provider,
)
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from openai import OpenAI


credential = DefaultAzureCredential()

token_provider = get_bearer_token_provider(
    credential,
    "https://cognitiveservices.azure.com/.default",
)

openai_client = OpenAI(
    base_url=os.environ["AZURE_OPENAI_BASE_URL"],
    api_key=token_provider,
)

search_client = SearchClient(
    endpoint=os.environ["AZURE_SEARCH_ENDPOINT"],
    index_name=os.environ["AZURE_SEARCH_INDEX"],
    credential=credential,
)


def retrieve_policies(query: str) -> list[dict]:

    embedding = openai_client.embeddings.create(
        model="logistics-embeddings",
        input=query,
    ).data[0].embedding

    results = search_client.search(
        search_text=query,
        vector_queries=[
            VectorizedQuery(
                vector=embedding,
                k_nearest_neighbors=3,
                fields="content_vector",
            )
        ],
        select=["source", "content"],
        top=3,
    )

    return [
        {
            "source": result["source"],
            "content": result["content"],
            "score": result["@search.score"],
        }
        for result in results
    ]
