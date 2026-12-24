"""Hoi OptiBot tu terminal, dung File Search store da upload.

Hoi lien tiep:  python ask.py
Hoi mot cau:    python ask.py "cau hoi bat ky"
"""

import sys

try:
    # Chi can import la input() dung duoc phim mui ten va xoa dung chu co dau
    import readline  # noqa: F401
except ImportError:
    pass  # Windows khong co san, van hoi duoc

from google.genai import errors, types

from uploader import find_store, make_client

# Free tier gioi han so cau hoi moi ngay theo tung model (gemini-4-hydrogen: 20),
# nen het luot hoac qua tai thi chuyen sang model ke tiep
MODELS = ["gemini-4-hydrogen", "gemini-helium", "gemini-3.6-flash"]
# Model cuoi co luc mat hon 50 giay, de 60 giay thi hay bi loi "Deadline expired"
TIMEOUT_MS = 120_000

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
    return response.text or "(no answer)", list(dict.fromkeys(slugs)), model


def answer(client, store_name, question):
    text, sources, model = ask(client, store_name, question)
    print(f"{text}\n")
    print(f"[{model} | File Search: {', '.join(sources) or 'no matching article'}]")


def chat(client, store_name):
    """Hoi lien tiep den khi thoat. Moi cau doc lap, khong gui kem cau truoc."""
    print("Ask OptiBot anything about the docs. Each question is answered on its own.")
    print("Type 'exit' or press Ctrl+C to quit.")
    try:
        while True:
            question = input("\nQ: ").strip()
            if question.lower() in ("exit", "quit"):
                return
            if not question:
                continue
            print()
            try:
                answer(client, store_name, question)
            except Exception as error:
                # Mot cau loi (het luot, mat mang) khong duoc lam mat ca phien hoi
                print(f"Error, please try again: {getattr(error, 'message', None) or error}")
    except (KeyboardInterrupt, EOFError):
        print()


def main():
    question = " ".join(sys.argv[1:]).strip()
    client = make_client()
    store = find_store(client)
    if store is None:
        raise SystemExit("File Search store not found, run main.py first")
    if question:
        print(f"Q: {question}\n")
        answer(client, store.name, question)
    else:
        chat(client, store.name)


if __name__ == "__main__":
    main()
