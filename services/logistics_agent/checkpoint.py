import os

from contextlib import asynccontextmanager
from azure.cosmos.aio import CosmosClient
from azure.identity.aio import DefaultAzureCredential
from langchain_azure_cosmosdb import CosmosDBSaver


@asynccontextmanager
async def get_checkpointer():

    async with DefaultAzureCredential() as credential:

        async with CosmosClient(
            url=os.environ["COSMOS_ENDPOINT"],
            credential=credential,
        ) as client:

            database = client.get_database_client(
                os.environ["COSMOS_DATABASE"]
            )

            container = database.get_container_client(
                os.environ["COSMOS_CONTAINER"]
            )

            yield CosmosDBSaver(container)
