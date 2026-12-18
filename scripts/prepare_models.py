"""Download/cache NLP models and verify real CPU inference before serving.

Run with HF_HOME set to the persistent cache directory. To verify a prepared
cache without contacting Hugging Face, set HF_HUB_OFFLINE=1 as well.
"""

from esg_lens.nlp.registry import model_registry


def main():
    model_registry.warm()
    samples = (
        ("ESG", model_registry.classifier,
         "The company reduced carbon emissions by investing in renewable energy."),
        ("Sentiment", model_registry.sentiment,
         "The company reported strong profits and revenue growth."),
    )
    for name, model, text in samples:
        result = model(text)[0]
        if not result.get("label") or not 0 <= result["score"] <= 1:
            raise RuntimeError(f"Invalid {name} inference result: {result}")
        print(f"{name}: {result}")
    print("NLP models ready (real CPU inference passed).")


if __name__ == "__main__":
    main()
