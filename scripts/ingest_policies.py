import hashlib
import os

from azure.identity import (
    DefaultAzureCredential,
    get_bearer_token_provider,
)
from azure.storage.blob import BlobServiceClient
from azure.search.documents import SearchClient
from openai import OpenAI

credential = DefaultAzureCredential()

blob_service = BlobServiceClient(
    account_url=os.environ["AZURE_STORAGE_ENDPOINT"],
    credential=credential,
)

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

container = blob_service.get_container_client("policies")

documents = []

for blob in container.list_blobs():

    if not blob.name.endswith(".md"):
        continue

    content = (
        container.get_blob_client(blob.name)
        .download_blob()
        .readall()
        .decode("utf-8")
    )

    response = openai_client.embeddings.create(
        model="logistics-embeddings",
        input=content,
    )

    vector = response.data[0].embedding

    documents.append({
        "id": hashlib.sha256(
            blob.name.encode()
        ).hexdigest(),
        "source": blob.name,
        "content": content,
        "content_vector": vector,
    })

    print(f"PROCESSED: {blob.name}")
    print(f"  Characters: {len(content)}")
    print(f"  Vector dimensions: {len(vector)}")

results = search_client.upload_documents(
    documents=documents,
)

for result in results:
    print(
        f"INDEXED: {result.key[:12]} "
        f"Success: {result.succeeded}"
    )

if not all(result.succeeded for result in results):
    raise RuntimeError("Some documents failed to index")

print(f"\nTotal indexed: {len(documents)}")
