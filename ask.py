"""Hoi OptiBot tu terminal, dung File Search store da upload.

Chay: python ask.py "How do I add a YouTube video?"
"""

import sys

from google.genai import errors, types

from uploader import find_store, make_client

# Free tier gioi han so cau hoi moi ngay theo tung model (gemini-4-hydrogen: 20),
# nen het luot hoac qua tai thi chuyen sang model ke tiep
MODELS = ["gemini-4-hydrogen", "gemini-helium", "gemini-3.6-flash"]
TIMEOUT_MS = 60_000

# Giu nguyen van theo de bai
SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""


def ask(client, store_name, question):
    """Tra ve (cau tra loi, slug cac bai da truy xuat, model da dung)."""
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=[types.Tool(file_search=types.FileSearch(file_search_store_names=[store_name]))],
        # Khong cho SDK thu lai: het luot trong ngay thi cho bao lau cung vo ich
        http_options=types.HttpOptions(
            timeout=TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )
    for model in MODELS:
        try:
            response = client.models.generate_content(
                model=model, contents=question, config=config
            )
            break
        except Exception as error:
            # Loi 4xx khac 429 la do minh goi sai, doi model cung khong het.
            # Con lai (het luot, qua tai, timeout) thi thu model ke tiep.
            our_fault = isinstance(error, errors.ClientError) and error.code != 429
            if our_fault or model == MODELS[-1]:
                raise
    metadata = response.candidates[0].grounding_metadata if response.candidates else None
    chunks = (metadata.grounding_chunks if metadata else None) or []
    slugs = [c.retrieved_context.title for c in chunks if c.retrieved_context]
    return response.text or "(khong co cau tra loi)", list(dict.fromkeys(slugs)), model


def main():
    question = " ".join(sys.argv[1:]) or "How do I add a YouTube video?"
    client = make_client()
    store = find_store(client)
    if store is None:
        raise SystemExit("Chua co store, hay chay uploader.py truoc")
    answer, sources, model = ask(client, store.name, question)
    print(f"Q: {question}\n\n{answer}\n")
    print(f"[{model} | File Search: {', '.join(sources) or 'khong tim thay bai nao'}]")


if __name__ == "__main__":
    main()
