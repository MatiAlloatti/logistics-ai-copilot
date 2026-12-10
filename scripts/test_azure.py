import os

from azure.identity import (
    DefaultAzureCredential,
    get_bearer_token_provider,
)
from openai import OpenAI


credential = DefaultAzureCredential()

token_provider = get_bearer_token_provider(
    credential,
    "https://cognitiveservices.azure.com/.default",
)

client = OpenAI(
    base_url=os.environ["AZURE_OPENAI_BASE_URL"],
    api_key=token_provider,
)

# Test 1: LLM
response = client.chat.completions.create(
    model="logistics-chat",
    messages=[
        {
            "role": "system",
            "content": "You are a logistics expert.",
        },
        {
            "role": "user",
            "content": "Explain shipment consolidation in 3 sentences.",
        },
    ],
)

print("LLM RESPONSE:")
print(response.choices[0].message.content)
print("Usage:", response.usage)

# Test 2: Embeddings
embedding = client.embeddings.create(
    model="logistics-embeddings",
    input="Shipment consolidation reduces transportation costs.",
)

vector = embedding.data[0].embedding

print("\nEMBEDDING RESPONSE:")
print("Dimensions:", len(vector))
print("First 5 values:", vector[:5])
