def retrieval_metrics(
    retrieved: list[str],
    relevant: list[str],
    k: int = 3,
) -> dict:

    top_k = retrieved[:k]
    relevant_set = set(relevant)

    hits = len(
        set(top_k) & relevant_set
    )

    precision = hits / k

    recall = (
        hits / len(relevant_set)
        if relevant_set else None
    )

    reciprocal_rank = 0.0

    for rank, source in enumerate(top_k, start=1):
        if source in relevant_set:
            reciprocal_rank = 1 / rank
            break

    return {
        "precision_at_k": round(precision, 4),
        "recall_at_k": (
            round(recall, 4)
            if recall is not None else None
        ),
        "reciprocal_rank": round(reciprocal_rank, 4),
    }
